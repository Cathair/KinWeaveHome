# kinweave-haos-bridge — OpenWrt 桥接器

把 HAOS 插件（[../haos-addon/README.md](../haos-addon/README.md)）的机器 API 接到现有 KinWeave 暴露体系的 OpenWrt 组件：一个只监听回环的 Go 反向代理，加一个 procd 启动脚本和单文件安装脚本。

本目录是**可独立部署/重新构建**的完整目录：源码、测试、安装脚本、procd 脚本、配置样例和预编译二进制都在这里。

> 本文档中的 `../haos-addon/`、`../setup/` 相对链接需要完整集成包目录。若你只收到单独的桥接器压缩包，HAOS 插件和 PC 引导脚本请从完整仓库获取：[Gitee KinWeave Home](https://gitee.com/Trhe05/kin-weave-home) / [GitHub KinWeaveHome](https://github.com/Cathair/KinWeaveHome)。

## 角色与链路

```text
PFNet 中的 KinWeave App / 管理客户端
        │  https://<router-name>:6443/haos/api/v1/...
        ▼
kinweave-agent（已有）  ── 单入口 TLS :6443 / service registry
        │  service "HAOS" 的 backend 127.0.0.1:8097
        ▼
kinweave-haos-bridge    ── 默认只读；只转发 /api/v1 与 /health
        │  LAN + 注入 HAOS 插件 Bearer Token
        ▼
HAOS 插件机器 API :8098  ── Supervisor → Home Assistant Core
```

设计要点：

- **不新增 PFNet 对外监听端口**：沿用项目既定的单远程入口 `:6443` + service registry；App 地址仍是标准的 `https://<router-name>:6443/<service>/...`；
- **桥只监听 `127.0.0.1:8097`**（默认），不直接暴露在 LAN/PFNet；
- **Token 不离开路由器/HAOS**：桥剥掉客户端带来的 `Authorization`、`Cookie`、`X-KinWeave-*` 头，再注入 HAOS 插件 Token；
- **默认只读**：拒绝 `POST /api/v1/services/...`，确认远端服务鉴权完成后才用 `--allow-control` 或修改 env 开启；
- **不修改 `kinweave-agent`**：只作为它的一个普通 service backend。

## 目录

```text
openwrt-bridge/
├── README.md
├── Makefile / go.mod                   独立 Go 模块（仅标准库）
├── cmd/kinweave-haos-bridge/
│   ├── main.go
│   └── main_test.go
├── bin/
│   ├── kinweave-haos-bridge-arm64-stripped
│   └── kinweave-haos-bridge-amd64-stripped
├── install-haos-bridge.sh               单文件安装/更新脚本
└── files/etc/
    ├── init.d/kinweave-haos-bridge      procd 脚本
    └── kinweave/haos.env.example        配置样例
```

## 前置条件

1. HAOS 插件已安装并运行；
2. 路由器能访问 HAOS 的 LAN IP 和插件机器 API 宿主端口（默认 `8098`）；
3. 已从插件面板 **设置** 复制机器 API Token；
4. OpenWrt 已按项目原流程加入 PFNet，`kinweave-agent` 已完成 admission 并处于 serve 模式；
5. 有一个能执行 `kinweavectl phone ...` 的管理端 profile 和 `router-id`。

在路由器上先确认 admission 状态：

```sh
/usr/bin/kinweave-agent bootstrap-state inspect \
  --state /var/lib/kinweave/bootstrap-state.json --field status
```

必须为 `BOOTSTRAP_COMPLETE`。如果是 `ADMISSION_PENDING`，`:6443` 服务入口尚未启动，桥仍可以安装并完成本地验证（`/health`、`/api/v1/model`），但 service add 无法生效；先由管理员在 App/CLI 完成 admission。实测管理端手机节点离线时，批准不会同步到路由器；确认管理端在线并等同步，不要把重启 `kinweave-agent` 当作常规修复手段。

## 构建（可选）

预编译二进制已在 `bin/`。需要自行编译时：

```sh
cd openwrt-bridge
make build
# 或只构建一个架构：
CGO_ENABLED=0 GOOS=linux GOARCH=arm64 go build -trimpath -ldflags "-s -w" \
  -o bin/kinweave-haos-bridge-arm64-stripped ./cmd/kinweave-haos-bridge
```

`make build` 同时产出 `amd64` 和 `arm64` 的 `-stripped` 二进制。要求 Go 1.26.1（见 `go.mod`）。测试：

```sh
make test
make vet
```

## 部署步骤

> PC 端可以使用 [../setup/README.md](../setup/README.md) 的 `kinweave_haos_setup.cmd` / `kinweave_haos_setup.py` 一次完成上传、安装和状态检查；当前路由器的 admission 或 `/haos` service 尚未完成时，它会停在该步骤等待提示。

### 第 1 步：准备 Token 文件

把从 HAOS 插件面板复制的机器 API Token 保存成一个只有一行的文本文件，例如 PC 上的 `haos.token`。推荐用 `scp` 上传文件，不要把 Token 留在路由器 shell 历史里。

确认 HAOS 在 LAN 上的地址（示例中用 `192.168.1.50`，请替换为实际值）：

```sh
ping <haos-lan-ip>
```

### 第 2 步：确认路由器架构

在路由器上执行：

```sh
uname -m
```

- `aarch64` → 使用 `bin/kinweave-haos-bridge-arm64-stripped`
- `x86_64` → 使用 `bin/kinweave-haos-bridge-amd64-stripped`

### 第 3 步：上传并安装

在 PC 上（示例：路由器 `192.168.1.1`，arm64 架构）：

```sh
scp -O install-haos-bridge.sh root@192.168.1.1:/tmp/
scp -O bin/kinweave-haos-bridge-arm64-stripped root@192.168.1.1:/tmp/kinweave-haos-bridge
scp -O haos.token root@192.168.1.1:/tmp/haos.token
```

> OpenWrt 25.12.2 的 Dropbear 默认没有 SFTP 子系统；OpenSSH 9+ 的 `scp` 默认走 SFTP，会报 subsystem/SFTP 错误。请用 `scp -O`（旧 SCP 协议）或 PuTTY `pscp`。安装脚本本身不需要额外安装软件包。

在路由器上执行（默认只读）：

```sh
ssh root@192.168.1.1 'sh /tmp/install-haos-bridge.sh \
  --upstream http://<haos-lan-ip>:8098 \
  --token-file /tmp/haos.token \
  --binary /tmp/kinweave-haos-bridge'
```

也可以在整包解压后的目录内直接运行（完整集成包中是 `openwrt-bridge/`；单独解压桥接器压缩包时是 `kinweave-haos-bridge-openwrt-0.1.0/`），安装脚本会按架构自动在 `bin/` 找二进制：

```sh
sh install-haos-bridge.sh --upstream http://<haos-lan-ip>:8098 --token-file /tmp/haos.token
```

安装脚本会：

- 安装 `/usr/bin/kinweave-haos-bridge`（0755）；
- 写入 `/etc/kinweave/haos.env`（0600）和 `/etc/kinweave/haos.token`（0600）；
- 安装并 enable `/etc/init.d/kinweave-haos-bridge`，启动服务；
- 检查本机 `/healthz`，再经桥检查插件 `/health` 和带 Token 的 `/api/v1/model`（后两项只告警，帮助发现 Token/上游配置错误）；
- **不会**注册 service，**不会**修改 `kinweave-agent`。

需要桥接层允许控制时用 `--allow-control`；否则保持默认只读。

### 第 4 步：本地验证

在路由器上：

```sh
wget -qO- http://127.0.0.1:8097/healthz
wget -qO- http://127.0.0.1:8097/health
wget -qO- http://127.0.0.1:8097/api/v1/model
logread -e kinweave-haos-bridge
```

`/api/v1/model` 通过桥时由桥注入 Token，不需要客户端携带。若这里 401，通常是 `/etc/kinweave/haos.token` 与插件 Token 不一致；若 `/health` 失败，检查 `--upstream`、HAOS 插件是否运行和端口是否映射正确。

### 第 5 步：注册 service 到现有 entry

在管理端执行一次标准 service add：

```sh
kinweavectl phone service add \
  --profile <profile> \
  --router-id <router-id> \
  --name "HAOS" \
  --backend-host 127.0.0.1 \
  --backend-port 8097 \
  --path-mode strip_prefix \
  --access-profile admin-only \
  --wait
```

说明：

- `--backend-host 127.0.0.1` 是**路由器自身看到**的桥地址，不是 App 侧地址；
- `--path-mode strip_prefix` 让 `/haos/api/v1/...` 在转发到桥时变成 `/api/v1/...`；
- `--name "HAOS"` 的 slug 为 `haos`，所以服务入口地址是 `https://<router-name>:6443/haos/api/v1/...`；
- 当前 `kinweave-agent` 对 `access-profile` 的成员级强制执行仍有项目安全模型记录的缺口，这里的 `admin-only` 只是建议值；不要在缺口关闭前认为它已经实现成员级隔离；
- 如果改了桥的 `--listen` 端口，这里的 `--backend-port` 要同步改。

### 第 6 步：经 PFNet 验证

沿用项目现有的 Router 证书/服务验证方式（`phone trust verify-router`、导出的 C4 证书 bundle 等，不建议长期 `curl -k`）：

```text
https://<router-name>:6443/haos/api/v1/model
```

示例：

```sh
curl --cacert <router-cert> https://<router-name>:6443/haos/api/v1/model
```

具体地址解析和证书获取以项目现有 `kinweavectl phone trust` / `phone router` 流程为准。

### 第 7 步：需要时开启控制

1. 确认插件侧 `allow_control: true`，且 `allowed_domains` 范围合适；
2. 将 `/etc/kinweave/haos.env` 中 `KINWEAVE_HAOS_READONLY` 改为 `'0'`（或安装时使用 `--allow-control`）；
3. 重启：

```sh
/etc/init.d/kinweave-haos-bridge restart
```

4. 用 `POST /api/v1/services/{domain}/{service}` 验证控制（接口见 [API.md](../haos-addon/API.md)）。

## 配置

`/etc/kinweave/haos.env`：

```sh
KINWEAVE_HAOS_UPSTREAM='http://192.168.1.50:8098'
KINWEAVE_HAOS_TOKEN_FILE='/etc/kinweave/haos.token'
KINWEAVE_HAOS_BRIDGE_LISTEN='127.0.0.1:8097'
KINWEAVE_HAOS_READONLY='1'
KINWEAVE_HAOS_ALLOW_NONLOOPBACK='0'
```

修改后执行：

```sh
/etc/init.d/kinweave-haos-bridge restart
```

| 配置 | 说明 |
|---|---|
| `KINWEAVE_HAOS_UPSTREAM` | HAOS 插件机器 API 地址，如 `http://192.168.1.50:8098` |
| `KINWEAVE_HAOS_TOKEN_FILE` | 插件 Token 文件，建议保持 `0600` |
| `KINWEAVE_HAOS_BRIDGE_LISTEN` | 桥监听地址，默认回环 `127.0.0.1:8097` |
| `KINWEAVE_HAOS_READONLY` | `1` = 只读；`0` = 允许 POST |
| `KINWEAVE_HAOS_ALLOW_NONLOOPBACK` | 非回环监听开关，默认 `0`；仅在明确需要时设为 `1`，不推荐 |

## 更新与卸载

更新二进制/脚本（保留已有配置和 Token）：

```sh
sh install-haos-bridge.sh --binary /tmp/kinweave-haos-bridge --keep-config
```

卸载：

```sh
kinweavectl phone service remove --profile <profile> --router-id <router-id> --name HAOS
/etc/init.d/kinweave-haos-bridge stop
/etc/init.d/kinweave-haos-bridge disable
rm -f /etc/init.d/kinweave-haos-bridge /usr/bin/kinweave-haos-bridge
rm -f /etc/kinweave/haos.env /etc/kinweave/haos.token
```

## 安全边界

- 只转发 `/api/v1/*` 和 `/health`；`/` 与 `/healthz` 是桥本身的存活端点；插件的 `/ui-api` / Ingress 面板不会经过桥；
- 拒绝 `..`、`%2e`、`%2f`、`%5c` 等路径穿越形式；
- 只允许 `GET`、`HEAD`、`POST`、`OPTIONS`；只读模式只允许 `GET`、`HEAD`、`OPTIONS`；
- 客户端自带的 `Authorization`、`Cookie`、`X-KinWeave-C9-Token`、`X-KinWeave-Subject`、`X-KinWeave-Scope`、`X-KinWeave-Member` 会被剥掉；
- 上游错误统一返回 502 `upstream_unreachable`，不泄露上游地址和 Token；
- 非回环监听必须显式 `--allow-nonloopback`，默认拒绝；
- **重要**：`kinweave-agent` 当前仍存在 service 成员级访问控制缺口。桥接器默认只读，插件侧还有 `allowed_domains` / `allow_control` 两层限制；在远端服务鉴权（C9/member auth）完成前，不要把控制面开放到不可信网络。

## 常见问题

- **`scp` 报 subsystem/SFTP 错误**：OpenWrt 25.12.2 的 Dropbear 默认没有 SFTP 服务端；使用 `scp -O` 或 PuTTY `pscp`，或者自己通过 SSH 把文件 `cat` 到 `/tmp`。
- **安装后 `/health` 或 `/api/v1/model` 报错、但 `/healthz` 正常**：桥自身在运行，HAOS 插件尚未安装/启动，或 `--upstream` 地址/端口错误；先确认从路由器执行 `curl http://<haos-lan-ip>:8098/health`。
- **`GET /api/v1/model` 返回 401**：`/etc/kinweave/haos.token` 与插件机器 API Token 不一致。从插件面板 **设置** 重新复制 Token，覆盖该文件并重启桥服务。
- **安装脚本提示 `ADMISSION_PENDING`**：路由器仍在 bootstrap；桥已装好，但 `kinweave-agent` 的 `:6443` 入口和 service registry 尚未启动。先确认管理端节点在线（路由器上 `tailscale status`；本机实测 `kw-app-dev...` 离线时不推进），再在管理 App/CLI 完成 admission 并等待 bootstrap 轮询同步，然后再做 service add。
- **路由器找不到 `opkg`**：本机 OpenWrt 25.12.2 使用 `apk`，且本桥不依赖任何包管理器；所需 BusyBox 工具（`sh`、`wget`、`sed`、`tr`、`logger` 等）已包含在固件中。

## 本地验证已完成但要等 admission

桥的安装和本地链路验证不依赖 admission：`/healthz`、`/health`（经桥访问 HAOS 插件）和 `/api/v1/model` 在 `ADMISSION_PENDING` 期间就可以先验证；只有把 `/haos` 注册进 `kinweave-agent` 的单入口时才需要 `BOOTSTRAP_COMPLETE` 和管理端 profile。

排查时如执行过 `/etc/init.d/kinweave-agent restart`，在 bootstrap 阶段原启动脚本的子进程可能变成 PPid=1 的孤儿进程；这不是桥的行为。确认只有 procd 管理的新实例即可，必要时结束旧的孤儿 `kinweave-agent bootstrap` 进程。

## 测试

```sh
cd openwrt-bridge
make test
make vet
```

测试覆盖：Token 文件读取、上游地址校验、默认回环/参数校验、客户端凭据与身份头清除、Token 注入、路径穿越拒绝、只读模式、路径与方法白名单、上游错误脱敏。真实跨进程联调时，可参考 [../haos-addon/tests/dev_ui_server.py](../haos-addon/tests/dev_ui_server.py) 启动假 HAOS 插件（默认 API 端口 `18098`），再让桥指向该端口。

## 许可证

MIT License，详见 [LICENSE](LICENSE)；再分发时请保留版权声明和许可证文本。
