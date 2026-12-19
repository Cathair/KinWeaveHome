# KinWeave HAOS 集成包

本目录是可直接分发的 HAOS × OpenWrt 交付包，包含两个可独立安装/发布的产物：

| 目录                | 产物                                                   | README                                              |
| ------------------- | ------------------------------------------------------ | --------------------------------------------------- |
| `haos-addon/`     | Home Assistant Add-on 仓库：机器 API + Ingress 面板    | [haos-addon/README.md](haos-addon/README.md)         |
| `openwrt-bridge/` | OpenWrt 桥接器源码、procd 脚本、安装脚本和预编译二进制 | [openwrt-bridge/README.md](openwrt-bridge/README.md) |

面板预览：

![桌面主面板（测试假数据渲染）](haos-addon/docs/panel-preview.png)

![房间面板（测试假数据渲染）](haos-addon/docs/panel-room.png)

<img src="haos-addon/docs/panel-mobile.png" alt="手机版主面板（测试假数据渲染）" width="360">

## 整体链路

```text
KinWeave App（后续）
   ↓  PFNet
OpenWrt: kinweave-agent TLS :6443 / 标准 service registry
   ↓  service /haos 的 backend 127.0.0.1:8097
OpenWrt: kinweave-haos-bridge（只监听回环）
   ↓  LAN，由桥注入插件的 Bearer Token
HAOS: KinWeave Home Assistant Bridge 机器 API :8098
   ↓  Supervisor proxy（homeassistant_api）
Home Assistant Core REST + WebSocket（states / services / registries）

浏览器 / 手机 / 平板
   ↓  HA 登录态 + Ingress
HAOS: 插件自带响应式面板 :8099
```

端口/地址约定：

| 组件              | 监听/地址                               | 是否对外                         |
| ----------------- | --------------------------------------- | -------------------------------- |
| HAOS 插件机器 API | `0.0.0.0:8098`（映射到 HA 宿主 8098） | LAN 可达，Bearer Token 保护      |
| HAOS 插件面板     | 容器 `:8099`，由 HA Ingress 代理      | 不映射宿主端口；经 HA 登录态访问 |
| OpenWrt 桥接器    | `127.0.0.1:8097`                      | 仅路由器本机回环                 |
| PFNet 服务入口    | kinweave-agent 的 `:6443`             | 沿用项目现有单入口               |

OpenWrt 侧没有新增 PFNet 监听端口。桥只是正常 service 的本地 backend，App 看到的仍是标准地址：

```text
https://<router-name>:6443/haos/api/v1/...
```

## 发布包

GitHub 仓库：[Cathair/KinWeaveHome](https://github.com/Cathair/KinWeaveHome)
Gitee（当前 HAOS 网络实测可用）：[Trhe05/kin-weave-home](https://gitee.com/Trhe05/kin-weave-home.git)

`dist/` 中提供两个组件压缩包（SHA256 见 `dist/SHA256SUMS`）：

- [kinweave-haos-addon-0.2.1.zip](dist/kinweave-haos-addon-0.2.1.zip)：独立的 HAOS Add-on 仓库快照（解压后可作为 Git 仓库托管，或把其中的 `kinweave_haos/` 复制到 HAOS `/addons`；含新主面板 / 手机版 / 管理面板）；
- [kinweave-haos-bridge-openwrt-0.1.0.zip](dist/kinweave-haos-bridge-openwrt-0.1.0.zip)：OpenWrt 桥接器源码、procd 脚本、安装脚本和 arm64/amd64 二进制。

### 如何分发给其他人

- **推荐**：直接把 Git 仓库地址给对方，例如 Gitee `https://gitee.com/Trhe05/kin-weave-home.git`；HAOS 添加这个仓库 URL 后会自动发现 Add-on，后续也能继续拉取更新。
- **离线/聊天发送**：发送**整个项目目录的干净导出包**，保留 `README.md`、`haos-addon/`、`openwrt-bridge/`、`setup/`、`simulators/` 等目录结构，对方按本 README 操作即可。不要直接压缩当前工作目录：里面可能有 `simulators/config.json`（含 MQTT 密码）和 `.git`；可执行 `git archive --format=zip --prefix=KinWeaveHome/ -o ../KinWeaveHome-0.2.1.zip HEAD` 生成只含受控文件的包。
- **不要只把 `dist/` 里的 HAOS Add-on zip 当作“HA 商店上传安装包”**：HA 的“添加仓库”只接受 Git URL，不支持上传 zip 文件；如果只发这个组件包，对方需要先解压，再托管成 Git 仓库把 URL 添加进去，或把里面的 `kinweave_haos/` 复制到 HAOS 的 `/addons/kinweave_haos/` 后从“本地插件”安装。
- **OpenWrt 桥接 zip** 解压后按 `openwrt-bridge/README.md` 上传二进制/脚本并执行安装；它不包含 HAOS 插件、PC 引导脚本和模拟器。
- 组件 zip 中的相对文档链接（`../setup/`、`../openwrt-bridge/` 等）需要完整项目目录；单独转发某个组件 zip 时，配套文档请同时给完整仓库或 Gitee 地址。

## 部署步骤（完整链路）

### 前置条件

1. HAOS 盒子在 OpenWrt LAN 中有固定可访问地址（例如 `192.168.1.x`）；
2. OpenWrt 已按项目原有流程加入 PFNet，`kinweave-agent` 已完成 admission 并处于 serve 模式；
3. 已有一个可用于 `kinweavectl phone ...` 的管理端 profile 和目标 `router-id`；
4. 能登录 HA 管理员账号（或持有管理员长期访问令牌），用于安装插件；
5. 准备一个 HAOS 机器 API Token（部署插件后从面板 **设置** 复制）。

在路由器上确认 admission 已完成：

```sh
/usr/bin/kinweave-agent bootstrap-state inspect \
  --state /var/lib/kinweave/bootstrap-state.json --field status
```

必须输出 `BOOTSTRAP_COMPLETE`。如果输出 `ADMISSION_PENDING`，说明 `kinweave-agent bootstrap` 仍在等待管理员确认，`:6443` 服务入口尚未启动，此时安装桥可以成功，但 `kinweavectl phone service add` 不会生效；先在管理 App/CLI 中完成 admission。

### 第 1 步：部署 HAOS 插件

两种安装方式任选其一，详见 [haos-addon/README.md](haos-addon/README.md)：

- **仓库 URL（Gitee，本机 HAOS 实测可用）**：在 HA 的 **设置 → 插件 → 安装插件 → 仓库** 中添加 `https://gitee.com/Trhe05/kin-weave-home.git`。仓库根目录已有 `repository.yaml`，HA 会递归扫描到 `haos-addon/kinweave_haos` 这个插件；
- **仓库 URL（GitHub 备用）**：HAOS 能访问 GitHub 时可在同一位置添加 `https://github.com/Cathair/KinWeaveHome`；
- **本地目录**（备用）：把 `haos-addon/kinweave_haos/` 整个复制到 HAOS 的 `/addons/kinweave_haos/`，重新加载 Local add-ons 后安装。实测可以通过已安装的 **Samba share** 插件的 `addons` 共享复制，步骤见 [haos-addon/README.md](haos-addon/README.md) 的“方式 B”。

> 本次实测 HAOS 2026.11.2 无法 clone GitHub（`Connection reset by peer`），但 Gitee URL 已成功安装插件。首次安装需要拉取基础镜像并构建，等待几分钟是正常的。安装后的 Gitee 实例 slug 是 `3116bec8_kinweave_haos`。

安装并启动后：

1. 在插件页面点 **Open Web UI**；如果需要侧栏入口，在插件页打开 **Show in sidebar**（插件信息里的 `ingress_panel` 默认为 false，本次实测环境已开启）；
2. 打开主面板右上角的滑杆图标进入**管理面板 → 设置**，复制 **机器 API Token**；
3. 在除 HAOS 外的电脑/路由器上验证：

```bash
curl http://<haos-lan-ip>:8098/health
curl -H "Authorization: Bearer <token>" \
  http://<haos-lan-ip>:8098/api/v1/model
```

若把插件 Network 页的宿主端口从 8098 改了，后续 `--upstream` 要使用新的宿主端口。

> 插件选项 `allow_control`（默认 `true`）控制 HAOS 侧是否允许服务调用；想先只读可以在插件配置里关闭。

### 第 2 步：部署 OpenWrt 桥接器

在 PC 上进入 `openwrt-bridge/`。预编译二进制位于 `bin/`（arm64 路由器用 `kinweave-haos-bridge-arm64-stripped`，x86_64 用 `kinweave-haos-bridge-amd64-stripped`）。

把 Token 保存为本地文件（例如当前目录的 `haos.token`，只有一行 token），然后上传安装脚本、二进制和 Token：

```bash
scp -O openwrt-bridge/install-haos-bridge.sh root@192.168.1.1:/tmp/
scp -O openwrt-bridge/bin/kinweave-haos-bridge-arm64-stripped root@192.168.1.1:/tmp/kinweave-haos-bridge
scp -O haos.token root@192.168.1.1:/tmp/haos.token
```

> OpenWrt 25.12.2 的 Dropbear 默认没有 SFTP 子系统；OpenSSH 9+ 的 `scp` 默认走 SFTP，会失败。这里使用 `scp -O`（旧 SCP 协议），也可用 PuTTY `pscp`。

> PC 端也可以直接使用 [setup/README.md](setup/README.md) 的引导脚本完成上传/安装，并让它检查 admission 和 `/haos` service 状态。

在路由器上安装（默认只读）：

```sh
ssh root@192.168.1.1 'sh /tmp/install-haos-bridge.sh \
  --upstream http://<haos-lan-ip>:8098 \
  --token-file /tmp/haos.token \
  --binary /tmp/kinweave-haos-bridge'
```

安装脚本会安装二进制、`/etc/init.d/kinweave-haos-bridge`、`/etc/kinweave/haos.env` 和 `/etc/kinweave/haos.token`，并自动检查桥接器、插件 `/health` 和带 Token 的 `/api/v1/model`。它**不会**修改 `kinweave-agent`，也不会自动注册 service。

如果需要在桥接层立刻允许控制，加 `--allow-control`；否则后续改 `/etc/kinweave/haos.env` 为 `KINWEAVE_HAOS_READONLY='0'` 并重启服务。

路由器本地验证：

```sh
wget -qO- http://127.0.0.1:8097/healthz
wget -qO- http://127.0.0.1:8097/health
wget -qO- http://127.0.0.1:8097/api/v1/model
```

### 第 3 步：注册到现有 PFNet 暴露体系

在已 admission 的管理端执行一次标准 `kinweavectl` 服务注册：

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

注册完成后（`--wait` 收敛到 active）：

```text
https://<router-name>:6443/haos/api/v1/model
```

使用项目现有的验证方式（`phone trust verify-router` / 证书 bundle）验证，不建议长期使用 `curl -k`。如果修改过桥的 `--listen` 端口，`--backend-port` 要同步修改。

当前 bridge 默认只读；如需第 4 步控制能力，先确认下面的安全边界。

### 第 4 步：开启控制（可选，需确认安全边界）

1. 确认插件 `allow_control` 为 `true`，并确认 `allowed_domains` 范围；
2. 将路由器 `/etc/kinweave/haos.env` 中 `KINWEAVE_HAOS_READONLY` 改为 `0`（或安装时用 `--allow-control`）；
3. `sed -i` 修改或用编辑器保存后执行 `/etc/init.d/kinweave-haos-bridge restart`；
4. 用 `POST /api/v1/services/{domain}/{service}` 验证控制（详见 [API.md](haos-addon/API.md)）。

> **安全提示**：`kinweave-agent` 当前对 service `access-profile` 的成员级强制执行仍存在项目安全模型记录的缺口。桥接器默认只读、插件 `allowed_domains`/`allow_control` 可收窄；在远端服务鉴权（C9/member auth）完成前，不要把控制面开放给不可信网络。

## 实机常见问题

- **添加 HA 仓库时报 `git clone ... Connection reset by peer`**：HAOS 到 GitHub 的网络不通，不是仓库内容问题；改用 Gitee URL（实测可用），或本地方案（复制到 `/addons/kinweave_haos/`，重新加载插件商店后从 Local add-ons 安装）。详见 [haos-addon/README.md](haos-addon/README.md)。
- **用管理员长期访问令牌访问 `/api/hassio/...` 返回 401**：HA 2026.11.2 实测如此；长期令牌对 `/api/` 可用，但 Supervisor 管理接口应通过 HA 前端或 HA WebSocket 的 `supervisor/api` 命令访问。
- **插件侧栏入口没有自动出现**：在插件的 **Show in sidebar** 打开；`ingress_panel` 默认是 false。插件页面本身的 **Open Web UI** 仍可用。
- **`scp` 报 SFTP/subsystem 错误**：OpenWrt 的 Dropbear 默认没有 SFTP 服务端；用 `scp -O` 或 PuTTY `pscp`。本包安装脚本自身只依赖路由器上已有的 `sh`、`wget`、`sed`、`tr` 等 BusyBox 工具，不依赖 `opkg`/`apk`。
- **安装脚本提示 `ADMISSION_PENDING`**：路由器仍在 bootstrap 状态，bridge 已安装但无法注册/暴露；先在管理 App 或 CLI 里批准 admission，使 `kinweave-agent` 进入 serve 并从 `:6443` 提供服务。本机实测若管理端节点（`tailscale status` 中的 `kw-app-dev...`）离线，即使点了批准状态也不会推进；确认管理端在线并等同步，必要时只重启一次 `kinweave-agent`。
- **`GET /api/v1/model` 返回 401**：桥的 `/etc/kinweave/haos.token` 与 HAOS 插件的机器 API Token 不一致；到插件面板 **设置** 重新复制并更新 Token 文件，再重启桥服务。
- **桥的 `/health` 或 `/api/v1/model` 502**：HAOS 插件还没安装/没启动，或 OpenWrt 到 HAOS 的 `8098` 端口不通；先确认 `curl http://<haos-ip>:8098/health`。

## 目录结构

```text
KinWeaveHome/
├── README.md                        本文档
├── haos-addon/                      Home Assistant Add-on 仓库
│   ├── repository.yaml
│   ├── README.md                    插件安装/配置/部署说明
│   ├── API.md                       机器 API 契约
│   ├── docs/panel-preview.png       桌面主面板截图（测试数据）
│   ├── docs/panel-room.png          房间控制面板截图（测试数据）
│   ├── docs/panel-mobile.png        手机主面板截图（测试数据）
│   ├── kinweave_haos/               插件实现、Dockerfile、run.sh、Web UI（桌面/手机/管理）
│   └── tests/                       假 Supervisor + 单元测试
├── openwrt-bridge/                  OpenWrt 桥接产物
│   ├── README.md                    桥接器构建/安装/暴露/安全说明
│   ├── Makefile / go.mod            独立 Go 模块，仅依赖标准库
│   ├── cmd/kinweave-haos-bridge/     Go 源码与测试
│   ├── bin/                          arm64 / amd64 预编译 stripped 二进制
│   ├── install-haos-bridge.sh        单文件安装/更新脚本
│   └── files/etc/                    procd 脚本与 env 样例
├── setup/                           PC 一键安装/检查脚本
│   ├── README.md                    使用说明
│   ├── kinweave_haos_setup.cmd      Windows 双击启动器
│   ├── kinweave_haos_setup.py       交互式引导安装器
│   └── requirements.txt
└── simulators/                      PC 设备模拟器与实测报告
    ├── README.md                    使用说明
    ├── kinweave_device_simulator.py MQTT Discovery 设备模拟器
    ├── home_layout.json             默认客厅/卧室/厨房设备分布
    ├── setup_tv_template.py         创建电视 Template media_player helper
    ├── TEST-REPORT.md               当前适配能力实测结果
    ├── requirements.txt
    └── config.example.json
```

## 设备模拟器

`simulators/` 提供一套独立于 KinWeave 代码的 HA 测试设备模拟器，覆盖开关、人体感应、空调、电视、温湿度、灯、门磁、窗帘、插座、风扇、门锁等设备。默认 `home_layout.json` 会把 23 个 MQTT 模拟设备（50 个 MQTT 实体）和 1 个电视 `media_player` 辅助实体分配到客厅、卧室、厨房；它只走 HA 标准 MQTT Discovery / Template helper，不修改适配层。

- 使用说明：[simulators/README.md](simulators/README.md)
- 当前实测结果与适配边界：[simulators/TEST-REPORT.md](simulators/TEST-REPORT.md)

## 一键安装/检查脚本

`setup/` 提供一个 PC 端引导安装器。双击 `kinweave_haos_setup.cmd` 后输入：

- OpenWrt 地址；
- KinWeave Home 机器 API Token；
- OpenWrt SSH 密码（默认 root / 22；HAOS 地址会自动检测）。

脚本会依次检查/安装桥接器、等待路由器 admission、等待管理员注册 `/haos` service。某一步未完成时会停在该步骤并提示；默认轮询等待，也可以用 `--no-wait` 立即退出。它不会代替管理员完成 admission 或 service add，也不会修改适配层。

- 使用说明：[setup/README.md](setup/README.md)

## 当前验证状态

真机部署验证（2026-12-19）：

- **HAOS**：Home Assistant 2026.11.2 / Supervisor 2026.12.2 / aarch64；通过 **Gitee 仓库 URL** 安装的 `3116bec8_kinweave_haos` 当前已升级到 **0.2.1** 并启动，`GET /health` 与带 Token 的 `GET /api/v1/model` 返回 200；`ingress_panel` 已开启。0.2.1 新版真实 Ingress 面板已用无头 Chrome 打开：当前实际模型为 **3 个区域 / 44 台设备 / 161 个实体**，桌面版显示 **客厅 / 卧室 / 厨房** 三个区域和 3D 标注，手机尺寸自动进入 `/mobile?view=mobile`，无控制台错误。真实模拟设备场景下，房间面板设备卡片保持 10px 间距、无堆叠；主界面、房间面板和手机抽屉都提供全屏按钮，其中房间面板按钮已在真实 Ingress 页面验证可进入/退出原生全屏。
- **HA 仓库缓存**：本次实测中，Supervisor 仓库索引缓存了旧的 0.1.0 元数据；通过 HA WebSocket 的 `supervisor/api` 调用 `POST /store/reload` 后，商店立即显示 0.2.1。仓库列表“网址”列来自 `repository.yaml` 的 `url` 字段（项目主页），不是 git 拉取源；当前来源确认是 Gitee。商店里另有一个来源为 Local apps 的旧 `local_kinweave_haos` 条目（0.1.0），是之前本地目录方式遗留，不是 Gitee 仓库；升级/安装时请认准 KinWeave Home（Gitee）下的 0.2.1 条目。
- **OpenWrt**：25.12.2 / aarch64；桥接器 0.1.0 已安装、只读运行；路由器本机 `/healthz`、经桥访问插件 `/health` 返回 200，插件侧为 0.2.1。
- **PFNet 暴露**：路由器 `kinweave-agent` 仍为 `ADMISSION_PENDING`（管理端手机节点离线），`kinweavectl phone service add` 尚未完成；桥和插件本身已就绪。
- **平台约束**：HAOS 无法 clone GitHub，但 Gitee 仓库 URL 实测可安装；本地方案仍作为备用。HA 管理员长期访问令牌不能直接调用 `/api/hassio/...`（401），Supervisor 操作通过 HA WebSocket `supervisor/api` 完成。
- **适配实测**：23 个 MQTT 模拟设备 + 1 个 `media_player` 按 `home_layout.json` 分布到客厅（9 台）、卧室（8 台）、厨房（6 台）；真实的 `KW Simulation` 区域已从 HA 删除。空调、电视、窗帘、风扇、门锁、灯具、温湿度、人体感应、插座、开关和门磁的通用能力推导及 UI 映射已验证，详见 [simulators/TEST-REPORT.md](simulators/TEST-REPORT.md)（该报告记录的是房间分布调整前的集中测试基线）。
- **引导脚本**：在 PC 上实测可完成 SSH/Token/桥接器检查，并在当前路由器正确停在第 4 步（`ADMISSION_PENDING`）并给出管理员批准提示；使用 `--no-wait` 时退出码为 2。

本地已验证（使用假 Supervisor、假 HA 状态数据和本机运行的真实桥接进程）：

- Python 单元测试覆盖注册表拉取、自动模型、能力推导、服务调用、历史、事件、鉴权、端口隔离、只读模式；
- 无头 Chrome 实际渲染新版桌面 / 手机主面板与管理面板；验证真实房间/设备/传感器映射、3D 房间/设备标注、设备控制与场景/全屋关闭服务请求、手机抽屉、电脑/手机切换、只读模式和加载错误提示；
- 新版主面板使用实际 HA 模型快照（模型为房间分布调整前的 4 个区域、32 台设备、134 个实体）和假 HA 服务验证，所有房间/设备内容来自模型而非预览占位数据；
- Go 桥接单元测试、`go vet`、`gofmt` 通过，Linux arm64/amd64 交叉编译通过；
- ShellCheck 通过安装脚本、procd 脚本和 `run.sh`；YAML 配置解析通过；
- 桥接进程 → 假插件的跨进程验证：模型读取 200、`/ui-api` 隔离 404、只读 POST 405、开启控制后服务调用 200。

## 许可证

本项目采用 MIT License，详见 [LICENSE](LICENSE)。版权所有者为 KinWeave Home contributors；分发给他人时请保留 LICENSE 文件和版权声明。
