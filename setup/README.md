# KinWeave HAOS 一键安装/检查脚本

本目录提供一个 PC 端引导安装器：输入 OpenWrt 地址和 HAOS KinWeave Home 的机器 API Token 后，它会自动检查并安装 OpenWrt 桥接器，然后逐步确认后续步骤；遇到需要管理员操作的步骤就停在那里提示。

它**不会**：

- 修改 KinWeave 适配层、面板或桥接器源码；
- 代替管理员完成路由器 admission；
- 代替管理员注册 PFNet `/haos` service；
- 记录或打印 Token / SSH 密码。

## 运行

需要 PC 上有 Python 3.9+；Windows 启动器会在缺少 `paramiko` 时自动安装。OpenWrt 需要 `wget`（安装脚本使用）和 `curl`（第 5 步查询本地 PFNet 服务列表使用）。

Windows 双击：

```text
kinweave_haos_setup.cmd
```

或手动运行：

```sh
python -m pip install -r requirements.txt
python kinweave_haos_setup.py
```

脚本会提示：

1. OpenWrt 地址；
2. KinWeave Home 机器 API Token；
3. OpenWrt SSH 密码。

OpenWrt SSH 默认使用 `root` 和端口 `22`，可用 `--router-user`、`--router-port` 覆盖。HAOS 地址默认从以下来源自动检测，检测不到才询问：

- 路由器上已有的 `/etc/kinweave/haos.env` 的 `KINWEAVE_HAOS_UPSTREAM`；
- OpenWrt DHCP 租约中类似 `homeassistant` 的主机；
- 本机可解析的 `homeassistant.local` / `haos.local`。

也可以用 `--haos 192.168.1.214` 直接指定。

## 它检查的步骤

| 步骤 | 内容 | 未完成时 |
|---|---|---|
| 1 | 连接 OpenWrt，确认 root、架构、`kinweave-agent` | 报错退出（需要用户处理） |
| 2 | 检查 HAOS `/health` 和带 Token 的 `/api/v1/model` | 报错退出（检查插件/地址/Token） |
| 3 | 检查桥接器或上传安装脚本+二进制+Token 并执行 `install-haos-bridge.sh` | 报错退出；安装失败时显示安装脚本输出 |
| 4 | 检查路由器 `kinweave-agent` 的 admission 状态和 `:6443` 监听 | 停在 `ADMISSION_PENDING`，提示管理员在 App 中批准；默认轮询等待 |
| 5 | 通过路由器本地管理接口检查 PFNet `/haos` service 状态 | 停在 service add 步骤，打印管理员命令；默认轮询等待 |

第 3 步如果发现桥接器已安装、正在运行、upstream 与目标一致、`/api/v1/model` 返回 200，会跳过安装；使用 `--force-reinstall` 可强制重新安装/更新。

## 常用参数

```text
--router <ip>             OpenWrt 地址
--router-port 22          SSH 端口
--router-user root        SSH 用户
--router-password <pw>    自动化用；交互模式隐藏输入
--haos <ip-or-host[:port]> HAOS 地址（默认 8098 端口）
--token <token>          机器 API Token
--token-file <file>      从文件读取 Token
--allow-control          在桥接层启用控制（默认只读）
--no-wait                遇到 admission/service 未完成立即退出（退出码 2/3）
--wait-interval 5        轮询间隔（秒）
--force-reinstall        强制重新安装桥接器
--binary <path>          指定桥接器二进制
--installer <path>       指定 install-haos-bridge.sh
--bundle-dir <dir>       包含 openwrt-bridge/ 的完整 KinWeaveHome 目录
```

## admission / service 为什么需要管理员

- admission 是管理端把路由器正式加入 KinWeave 家庭网络的批准动作；
- `/haos` service add 需要 PFNet 管理员 profile 和路由器 admin 侧的操作；
- 所以该脚本在这两步只做状态检查和等待，不会伪造批准，也不会用路由器本地的 break-glass token 绕过管理员流程。

在当前没有 admission 的路由器上，默认模式会停在第 4 步并反复检查；如果只是做无人值守检查，可用 `--no-wait`：

```sh
python kinweave_haos_setup.py \
  --router 192.168.1.1 \
  --haos 192.168.1.214 \
  --token-file haos.token \
  --no-wait
```

## 运行位置

脚本默认从 `setup/` 的上一级目录读取：

```text
../openwrt-bridge/install-haos-bridge.sh
../openwrt-bridge/bin/kinweave-haos-bridge-<arch>-stripped
```

因此请保留 `KinWeaveHome` 的完整目录结构；也可以显式传 `--bundle-dir`、`--installer`、`--binary`。

## 安全提示

- 不要提交带真实 Token 的文件；
- Windows 上脚本只把 Token 用于本机 API 校验和上传到路由器临时文件，安装后临时目录会删除；
- 脚本使用 Paramiko 的 `AutoAddPolicy`，适用于可信家庭内网；如果需要严格的主机指纹校验，建议通过 `ssh-keyscan`/known_hosts 预先确认路由器主机密钥；
- 当前桥接器默认只读。仅在确认 PFNet 远端 service 鉴权边界后使用 `--allow-control`。
