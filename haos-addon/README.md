# KinWeave Home Assistant Bridge

一个可直接安装的 Home Assistant Add-on 仓库，包含：

> 本文档中的 `../openwrt-bridge/`、`../setup/`、`../simulators/` 相对链接需要完整集成包目录。若你只收到单独的 Add-on 压缩包，配套的 OpenWrt 桥、引导脚本和模拟器请从完整仓库获取：[Gitee KinWeave Home](https://gitee.com/Trhe05/kin-weave-home) / [GitHub KinWeaveHome](https://github.com/Cathair/KinWeaveHome)。

- **机器 API**：把 Home Assistant 的房间、设备、实体、状态和服务调用统一成稳定的 KinWeave API；
- **Ingress 面板**：随插件提供的响应式 Web 面板，电脑/手机/平板都能用；
- **自动适配**：设备、实体、区域全部从 HA 注册表和状态动态生成，新增普通 HA 设备不需要改插件代码；任何已注册的 HA 服务都能通过通用服务调用接口执行；
- **OpenWrt 配套桥接**：由 [install-haos-bridge.sh](../openwrt-bridge/install-haos-bridge.sh) 安装的新 procd 脚本/小二进制，把本插件 API 接到现有 kinweave-agent 的单入口 `:6443` 暴露体系。

![桌面主面板（使用测试假数据渲染）](docs/panel-preview.png)

![房间面板（使用测试假数据渲染）](docs/panel-room.png)

<img src="docs/panel-mobile.png" alt="手机版主面板（使用测试假数据渲染）" width="360">

### Web 面板（0.2.1）

主面板现在直接使用 Home Assistant 的真实区域、设备、实体和状态：

- **电脑 / 平板**：3D 住宅示意图 + 房间/设备标注；点击房间打开侧卡，底部房间标签、温湿度、功率和场景状态随 HA 状态刷新；
- **手机**：房间卡片 + 底部设备抽屉，不加载 3D 房屋；手机尺寸自动进入手机版，也可在右上角手动切换电脑版；
- **房间映射**：8 个视觉槽位只用于 3D 示意图，按 HA 区域名称/别名匹配；未匹配区域按顺序落位，超过 8 个仍可在房间标签/卡片中选择；未分配设备显示为“未分配”分组；
- **真实控制**：灯、开关、空调、风扇、窗帘/阀门、门锁、媒体播放、扫地机等常用设备使用 HA 原生服务调用；其余全部实体、原始服务和设置仍在右上角滑杆图标打开的**管理面板**（`advanced.html`）中；
- **快捷场景（手机版）**：只列 HA 中真实的 `scene` / `script` 实体；没有场景时不伪造“回家模式”。“全屋全关”只作用于已分配区域的可用关闭控制，未分配设备不会被误触及；电脑/平板版的房间“全关”和原始服务入口仍可使用；
- **能耗 / 传感器**：功率、电量、温度、湿度取 HA 中可用的传感器；有可用功率传感器时从 HA 历史接口取 24 小时趋势画折线；没有可用功率传感器时显示 `—` 和“暂无功率数据”，不显示假数值；
- **全屏**：顶部操作栏和房间面板/手机抽屉都带全屏按钮；浏览器允许时直接进入原生全屏，HA 内嵌 iframe 不允许时可自动打开仅包含 KinWeave 面板的独立页面，在新页面再点一次可进入浏览器全屏；
- **只读**：`allow_control: false` 或被收窄的 domain 会禁用相应控制，并在界面显示只读标记。

完整数据链路：

```text
KinWeave App（后续）
   ↓  PFNet
OpenWrt: kinweave-agent TLS :6443 / service proxy
   ↓  loopback（服务名默认 /haos）
OpenWrt: kinweave-haos-bridge 127.0.0.1:8097
   ↓  LAN，Bearer 由桥注入
HAOS: 本插件机器 API :8098
   ↓  Supervisor proxy（homeassistant_api）
Home Assistant Core REST + WebSocket（states / services / registries）

浏览器（同一家庭网络或经 HA 对外入口）
   ↓  HA Ingress 登录态
HAOS: 本插件面板 :8099（不映射到 LAN 主机端口）
```

为什么 OpenWrt 侧不再开一个 PFNet 监听端口：现有架构的安全边界是 **单远程入口 `:6443` + service registry**。新脚本只做本地 `127.0.0.1:8097` 的后端桥接和 Token 注入，不复制一套 TLS/入口；服务注册仍走 `kinweavectl phone service add`，所以 App 看到的地址仍是标准的 `https://<router>:6443/<service>/...`。具体见 [OpenWrt 桥接器 README](../openwrt-bridge/README.md)。

## 部署步骤

本目录（`haos-addon/`）就是一个 Home Assistant Add-on Repository 根目录，根下有 `repository.yaml`。

### 第 1 步：安装插件（下面两种方式任选其一）

#### 方式 A：作为 Add-on 仓库 URL

本插件已经放在 `KinWeaveHome` 仓库的 `haos-addon/` 下。直接在 Home Assistant 的 **设置 → 插件 → 安装插件 → 右上角 ⋮ → 仓库** 添加（Gitee 是本机 HAOS 实测可用的地址）：

```text
https://gitee.com/Trhe05/kin-weave-home.git
```

GitHub 仓库也可作为备用：`https://github.com/Cathair/KinWeaveHome`（需要 HAOS 网络能 clone GitHub）。

仓库根目录已经有 `repository.yaml`，HA 会递归扫描到 `haos-addon/kinweave_haos/config.yaml`，刷新 Add-on 商店后安装 **KinWeave Home Assistant Bridge**。

如果你只分发 `haos-addon/` 子目录，也可以把该子目录单独作为一个 Git 仓库（它的根目录也有自己的 `repository.yaml`），然后添加该仓库 URL。无论用哪种方式，**被添加为仓库的那个目录根部必须有 `repository.yaml`**；当前 monorepo 里更深层的普通子目录 URL 不能直接当作 HA 仓库使用。

> `repository.yaml` / `config.yaml` 里的 `url` 是插件主页链接，指向本仓库或单仓库地址均可，只影响展示，不影响安装逻辑。仓库列表里的“网址”列显示的就是这个字段，不是实际 clone 源；实际拉取源以添加仓库时输入的 URL 为准。

> 版本号只显示在插件详情/更新页面，仓库列表本身不显示 add-on 版本。若插件商店仍看不到新版本：HA Supervisor 会缓存仓库索引，先回到插件商店执行“检查更新”/重新加载；必要时在“仓库”列表删除 KinWeave Home 条目后重新添加 Gitee URL，再回到插件商店搜索 **KinWeave Home Assistant Bridge**。重复添加同一 URL 通常不会强制拉取新提交。
>
> 如果之前用方式 B（本地目录）装过，商店里还可能同时出现一个来源为 **Local apps** 的旧 `local_kinweave_haos` 条目；它来自 HAOS 上遗留的本地 add-on 目录，不是 Gitee 仓库。请认准 **KinWeave Home（Gitee）** 仓库下的 0.2.1 条目。

> **网络限制**：实测 HAOS 2026.11.2 无法访问 GitHub，添加 GitHub 仓库时 Supervisor 报 `git clone ... Connection reset by peer`；同一环境添加 Gitee URL 可以正常安装。如果 Gitee 仍不可达，再改用方式 B。

#### 方式 B：复制本地目录

把本目录下的 `kinweave_haos/` 整个目录复制到 HAOS 的 `/addons/kinweave_haos/`，然后在 HA 插件商店重新加载（右上角 ⋮ → 检查更新/重新加载），从 **Local add-ons** 安装 **KinWeave Home Assistant Bridge**。适合 HAOS 网络无法访问 GitHub 的环境，不需要先建 Git 仓库。

如果 HAOS 已安装 **Samba share** 插件（当前已安装但处于 stopped 也可临时启动）：

1. 在 Samba 插件配置里设置用户名/密码，确认 `enabled_shares` 包含 `addons`，然后启动；
2. 从电脑把本目录下的 `kinweave_haos/` 复制到 `\\<haos-ip>\addons\kinweave_haos`；
3. 在 HA 插件商店重新加载后安装 **Local add-ons** 中的本插件；
4. 复制完成后，建议把 Samba 的临时密码改回原值并停止 Samba。

也可以使用 HAOS 的其他文件通道（例如已配置的 SSH/Samba）完成同一步复制。本机实测安装后的本地 slug 是 `local_kinweave_haos`。

> Web UI 安装需要 HA 管理员登录。若要通过 HA 自动化安装，未认证访问 `/api/` 会返回 401；需要管理员用户的长期访问令牌。另实测：HA 2026.11.2 上管理员长期令牌对 `/api/` 可用，但直接调用 `/api/hassio/...` 仍返回 401，Supervisor 操作应通过 HA 前端或 HA WebSocket 的 `supervisor/api` 命令完成。

### 第 2 步：首次启动与获取 Token

安装并启动插件后：

1. 在插件页面点 **Open Web UI**；如果需要侧栏入口，在插件页打开 **Show in sidebar**（`ingress_panel` 默认为 false；本次实测环境已开启）。`panel_admin: true` 表示默认仅管理员可见；
2. 打开主面板右上角的滑杆图标进入**管理面板 → 设置**，复制 **机器 API Token**：
   - 不配置时插件会自动生成并保存到 `/data/api_token`；
   - 也可以在插件的 **配置** 里填 `api_token` 固定下来；
3. 确认 HAOS 盒子在路由器 LAN 上的 IP。

### 第 3 步：验证机器 API

在路由器或同一 LAN 的电脑上执行：

```bash
curl http://<haos-lan-ip>:8098/health

curl -H "Authorization: Bearer <token>" \
  http://<haos-lan-ip>:8098/api/v1/model
```

默认端口映射是容器内 `8098/tcp` → 宿主 `8098`。若在插件 Network 页面改了宿主端口，OpenWrt 桥的 `--upstream` 要改成新宿主机端口。`8099`（Ingress 面板）不映射到 LAN 宿主端口，由 HA Supervisor 代理访问。

首次安装/升级会拉取基础镜像并构建插件；实测可能等待数分钟，安装界面短时间内没有进度是正常的。`/api/v1/model` 返回 401 时检查桥的 Token 与插件选项 `api_token` 是否一致。

### 第 4 步：接入 OpenWrt 桥接器

HAOS 侧完成后，按 [../openwrt-bridge/README.md](../openwrt-bridge/README.md) 安装桥接器，并在管理端注册一次 service：

```sh
kinweavectl phone service add --profile <profile> --router-id <router-id> \
  --name "HAOS" --backend-host 127.0.0.1 --backend-port 8097 \
  --path-mode strip_prefix --access-profile admin-only --wait
```

注册后经 PFNet 访问地址为 `https://<router-name>:6443/haos/api/v1/...`。桥接器默认只读；确认安全边界后再开启控制。

PC 端也可以使用 [../setup/README.md](../setup/README.md) 的引导脚本：它会在 HAOS 侧检查 Token，在 OpenWrt 侧安装桥接器，并在 admission / `/haos` service 注册未完成时停在那一步等待和提示。

## 配置

### 常用配置项

| 选项 | 默认 | 说明 |
|---|---|---|
| `title` | `KinWeave Home` | 面板标题 |
| `allow_control` | `true` | 是否允许面板和机器 API 调用 HA 服务；关闭后只读 |
| `allowed_domains` | 空（全部） | 逗号分隔的 HA domain 白名单，例如 `light,switch,climate,sensor`；空、`*` 或 `all` 表示全部 |
| `refresh_seconds` | `30` | 注册表（区域/设备/实体）刷新间隔，5–300 秒 |
| `event_buffer_size` | `200` | 内存事件环大小，20–1000 条 |
| `api_token` | 未设置 | 可选。留空自动生成并持久化；设置后以它为准 |

`allow_control` 和桥接器的 `KINWEAVE_HAOS_READONLY` 是两层独立开关：即使桥接允许 POST，插件侧还可以是只读；反之亦然。

## 对外能力

- `GET /api/v1/model`：一次性拿到房间、楼层、设备、实体、状态、属性和能力提示；
- `GET /api/v1/entities` + 过滤：按 domain / area / device / device_class / platform / 搜索词筛选；
- `GET /api/v1/entities/{entity_id}`；
- `GET /api/v1/entities/{entity_id}/history?hours=24`；
- `GET /api/v1/services`：HA 服务目录（已按 `allowed_domains` 过滤）；
- `POST /api/v1/services/{domain}/{service}`：调用任意 HA 服务（支持 `?return_response=1`）；
- `GET /api/v1/events?since=<seq>`：轮询最近的 `state_changed` 事件；
- `GET /health`：健康检查（不需要 Token）。

完整契约、字段说明和示例见 [API.md](API.md)。

### 新设备怎么自动出现

插件只依赖 Home Assistant 的标准模型：

1. 用 WebSocket 读取区域、楼层、设备、实体注册表；
2. 用 REST 读取实时 states 和服务目录；
3. 按 entity registry 的 `device_id` / `area_id` 归组；实体的区域缺失时回退到设备区域；
4. 根据 domain、attributes 和 `supported_features` 位掩码推导 `capabilities`（如 `set_brightness`、`set_position`、`set_temperature`），不写死任何设备/集成名称；
5. 遇到未知 domain 也照样返回实体和属性，并可通过通用服务调用接口操作——管理面板里每个实体的 **服务** 按钮就是这个通用入口。

因此，只要新设备在 HA 中正常注册，它就会自动出现在模型、API 和面板中；主面板按真实区域/实体动态渲染，管理面板还提供全部实体、原始服务和设置入口。是否需要新增某种“好看控件”只影响面板展示，不影响数据链路。

## 开发与测试

```sh
cd haos-addon
python -m unittest discover -s tests -v
node --check kinweave_haos/app/web/app.js
node --check kinweave_haos/app/web/mobile.js
node --check kinweave_haos/app/web/home-core.js
node --check kinweave_haos/app/web/advanced.js
```

测试使用 `tests/fake_ha.py` 里的假 Supervisor（REST + WebSocket），覆盖：注册表拉取、自动适配模型、按 domain 过滤、服务调用、历史查询、事件订阅、API Token 鉴权、UI/机器 API 的端口隔离、只读模式。

本地调试面板（使用假数据，不需要 HAOS）：

```sh
cd haos-addon
python tests/dev_ui_server.py
# 浏览器打开 http://127.0.0.1:18099/
```

## 安全边界

- 插件通过 Supervisor 的 `homeassistant_api` 以 HA 管理员身份访问 HA；这是 Home Assistant Add-on 的标准做法，但意味着插件本身属于受信任代码。
- 机器 API 使用独立的 Bearer Token；Token 不来自 HA 用户密码，机器接口不直接暴露 HA 的长期访问令牌。
- Ingress 面板沿用 HA 登录态；面板端口不映射到 LAN。
- OpenWrt 桥剥掉客户端自带的 `Authorization`、`Cookie` 和 `X-KinWeave-*` 身份头后再注入插件 Token；App 永远拿不到插件 Token。
- 当前 kinweave-agent 的 service proxy 对 `access-profile` 的成员级强制执行仍是项目已知缺口（见项目安全模型文档）。因此 OpenWrt 桥默认只读，`allowed_domains` 与 `allow_control` 可进一步收窄；在远端服务鉴权（C9/member auth）完成前，不要把控制面开放给不可信网络。

## 目录

```text
haos-addon/
  repository.yaml
  README.md
  API.md
  kinweave_haos/
    config.yaml
    Dockerfile
    run.sh
    README.md
    translations/
    app/
      config.py         选项、Token
      ha_client.py      Supervisor REST + WebSocket
      home_model.py     注册表 + 状态 -> 归一化模型
      capabilities.py   通用能力推导（无逐设备硬编码）
      events.py         状态事件缓冲
      server.py         API + Ingress 双监听
      web/              响应式面板（原生 JS/CSS）
  tests/
    fake_ha.py
    test_bridge.py
    test_capabilities.py
```

## 关联产物

- OpenWrt 桥接器与安装/暴露流程：[../openwrt-bridge/README.md](../openwrt-bridge/README.md)
- 桥接器源码：[main.go](../openwrt-bridge/cmd/kinweave-haos-bridge/main.go)
- 设备模拟器与适配实测：[../simulators/README.md](../simulators/README.md)、[../simulators/TEST-REPORT.md](../simulators/TEST-REPORT.md)

## 许可证

MIT License，详见 [LICENSE](LICENSE)；再分发时请保留版权声明和许可证文本。
