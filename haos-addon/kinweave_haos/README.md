# KinWeave Home Assistant Bridge

为 Home Assistant 提供稳定的 KinWeave 机器 API，同时附带一个响应式控制面板。

## 开始使用

1. 安装并启动本插件；
2. 在插件页面点 **Open Web UI**（如需侧栏入口，在插件页打开 **Show in sidebar**），点右上角滑杆图标进入**管理面板 → 设置**，复制 **机器 API Token**；
3. 在 HAOS 所在 LAN 上验证：

```bash
curl http://<haos-lan-ip>:8098/health
curl -H "Authorization: Bearer <token>" http://<haos-lan-ip>:8098/api/v1/model
```

默认机器 API 端口 `8098` 映射到 HA 宿主机同端口；面板经 HA Ingress 提供，**不**映射到 LAN。

## 配置

| 选项 | 默认 | 说明 |
|---|---|---|
| `title` | `KinWeave Home` | 面板标题 |
| `allow_control` | `true` | 关闭后机器 API 与面板都只读 |
| `allowed_domains` | 空 | 逗号分隔 domain 白名单；空、`*` 或 `all` 表示全部 |
| `refresh_seconds` | `30` | 区域/设备/实体注册表刷新间隔 |
| `event_buffer_size` | `200` | 最近状态事件保留条数 |
| `api_token` | 未设置 | 可选；留空自动生成并持久化 |

Token 留空时生成并保存在插件私有目录 `/data/api_token`。侧栏入口可在插件页打开 **Show in sidebar**（`ingress_panel` 默认为 false）；`panel_admin: true` 表示入口默认仅管理员可用。

## 能力

- 自动读取 HA 区域、楼层、设备、实体注册表及实时状态；
- 自动根据 domain、attributes、`supported_features` 推导通用控件能力，新增 HA 设备无需改代码；
- 支持任意 HA 服务调用（`/api/v1/services` 目录 + `POST /api/v1/services/{domain}/{service}`）；
- 提供状态事件轮询 API；
- 主面板使用真实 HA 区域/设备/状态：电脑/平板为 3D 住宅 + 房间/设备标注，手机为房间卡片 + 底部抽屉；可切换电脑版/手机版；
- 管理面板（全部实体、原始服务、设置与 Token）通过主面板右上角设置图标进入；
- 只读开关、domain 白名单、真实场景实体、功率/温度/湿度传感器动态读取；没有真实数据时明确显示缺省状态。

完整 API、字段和能力语义见 [`API.md`](../API.md)。

## 与 OpenWrt / KinWeave 的关系

本插件只负责 HAOS 内部的能力接口与面板。OpenWrt 侧使用独立的 `kinweave-haos-bridge` 进程从 LAN 拉取本插件 API，并作为普通 service 注册到 kinweave-agent 的单入口 `:6443`；App 不直接持有插件 Token。桥接器说明见集成包中的 [openwrt-bridge/README.md](../../openwrt-bridge/README.md)。

## 安全提示

本插件通过 `homeassistant_api: true` 以 HA 管理员身份访问 Core。请只从可信来源安装/更新，并妥善保护机器 API Token。对不可信网络开放前，请先确认 kinweave 服务鉴权（成员级访问控制）已经在你的部署中生效。
