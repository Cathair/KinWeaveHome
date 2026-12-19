# KinWeave HA Bridge API

本文件描述插件对外稳定的机器 API。面板内部使用同一套实现，路径在 Ingress 模式下换成 `/ui-api/v1/...`。

## 地址与鉴权

| 入口 | 地址 | 鉴权 |
|---|---|---|
| 直连 HAOS（LAN） | `http://<haos-lan-ip>:8098/api/v1/...` | `Authorization: Bearer <token>` |
| 经 OpenWrt / PFNet | `https://<router-name>:6443/<service-name>/api/v1/...` | 由 kinweave-agent 入口处理；OpenWrt 桥再注入插件 Bearer |
| Ingress 面板 | HA 插件页 **Open Web UI**（可开启 **Show in sidebar**；Supervisor 代理到 `:8099`） | HA 登录态；不映射 LAN 端口 |

默认服务名 `HAOS` 的 base path 是 `/haos`，所以经路由器访问的机器 API 默认是：

```text
https://<router-name>:6443/haos/api/v1/...
```

机器 API 除 `GET /health` 外都要求：

```http
Authorization: Bearer <machine-api-token>
```

Token 可以在插件的 Add-on 配置里设置；留空时自动生成并保存到 `/data/api_token`，在面板 **设置** 中可见。机器 API 不接受 HA 用户密码、长期访问令牌或 Cookie。

返回体统一为 JSON。失败时：

```json
{
  "status": "error",
  "error": {
    "code": "invalid_request",
    "status": 400,
    "message": "optional detail"
  }
}
```

## 常见入口

### `GET /health`

不需要 Token。返回插件版本与 UTC 时间，供 OpenWrt / Supervisor watchdog 使用：

```json
{"status":"ok","name":"KinWeave Home Assistant Bridge","version":"0.2.0","utc":"2026-12-18T12:00:00.000Z"}
```

### `GET /api/v1/info`

返回插件名、版本、当前是否允许控制、允许的 domain、API 形状以及事件监控状态。

### `GET /api/v1/model`

返回整个家的归一化模型。支持 `?refresh=1` 强制刷新（跳过插件内部短缓存）。

顶层字段：

| 字段 | 说明 |
|---|---|
| `status` | `"ok"` |
| `addon_version` | 插件版本 |
| `generated_at` | 生成时间（UTC Z） |
| `elapsed_ms` | 本次构建耗时 |
| `cached` | 是否来自插件短缓存 |
| `control_enabled` | 插件 `allow_control` 的值 |
| `home_assistant` | HA 版本、站点名、时区、单位制、语言 |
| `counts` | `areas` / `floors` / `devices` / `entities` / `states` / `domains` / `by_domain` |
| `warnings` | 例如 `registry_unavailable`；此时仍会返回 states 构建的只读模型 |
| `floors` / `areas` / `devices` / `entities` | 归一化数组，见下 |

`/model` **包含** hidden/disabled/无状态实体（带标记），方便 App 自行决定是否展示；`/entities` 默认隐藏它们。

#### 实体字段

| 字段 | 类型 | 说明 |
|---|---|---|
| `entity_id` | string | HA 实体 ID，如 `light.living_room` |
| `name` | string | 友好名称（friendly_name → registry name → original_name → entity_id） |
| `original_name` | string? | registry 原始名称 |
| `domain` | string | `light` / `sensor` / `climate` / … |
| `device_id` / `device_name` | string? | 所属设备 |
| `area_id` / `area_name` | string? | 所属区域；实体 registry 没有时回退到设备区域 |
| `floor_id` / `floor_name` | string? | 由区域继承 |
| `platform` | string? | HA 集成来源 |
| `entity_category` | string? | `diagnostic` / `config` / null |
| `state` | string? | HA 当前状态值 |
| `state_exists` | bool | 是否有 state 对象 |
| `available` | bool | 有 state 且状态不是 `unavailable` |
| `unit` | string? | 单位 |
| `device_class` / `state_class` | string? | HA device/state class |
| `icon` | string? | HA icon 名 |
| `supported_features` | number? | HA 位掩码原值 |
| `capabilities` | string[] | 通用语义能力提示 |
| `attributes` | object | HA 原始 attributes |
| `hidden` / `disabled` | bool | registry 标记 |
| `last_changed` / `last_updated` | string? | HA 时间戳 |

#### 能力提示 `capabilities`

能力是从 domain、attributes 与 `supported_features` 推导出的**展示提示**，不是强制权限。常见值：

- 开关类：`turn_on`、`turn_off`、`toggle`
- 灯：`set_brightness`、`set_color_temp`、`set_color`、`set_effect`
- 窗帘/阀：`open`、`close`、`stop`、`set_position`、`set_tilt_position`、`open_tilt`、`close_tilt`、`stop_tilt`
- 风向/风速：`set_percentage`、`oscillate`、`set_direction`、`set_preset_mode`
- 温控：`set_temperature`、`set_hvac_mode`、`set_fan_mode`、`set_preset_mode`、`set_swing_mode`、`set_humidity`
- 媒体：`play_pause`、`play`、`stop`、`set_volume`、`mute`、`select_source`、`previous`、`next`
- 清洁设备：`start`、`pause`、`stop`、`return_home`、`set_fan_speed`、`locate`
- 其他：`press`、`activate`、`trigger`、`select_option`、`set_value`、`lock`、`unlock`、`arm_home`、`arm_away`、`disarm`

未知 domain 的 `capabilities` 可以是空数组，但实体仍然存在，仍可用通用服务接口操作。App 应根据 `capabilities` 显示控件，或直接用 `/services` 的 HA 服务定义。

#### 设备字段

`id`、`name`、`name_by_user`、`manufacturer`、`model`、`model_id`、`sw_version`、`hw_version`、`area_id`、`area_name`、`floor_id`、`floor_name`、`config_entry_id`、`parent_device_id`、`integrations`、`entity_ids`、`entity_count`。

#### 区域/楼层字段

- 区域：`id`、`name`、`floor_id`、`floor_name`、`icon`、`aliases`、`entity_count`、`device_count`
- 楼层：`id`、`name`、`level`、`icon`、`aliases`

### `GET /api/v1/entities`

返回分页实体列表。查询参数：

| 参数 | 默认 | 说明 |
|---|---|---|
| `domain` | 空 | 精确 domain |
| `area_id` / `device_id` | 空 | 精确 ID |
| `device_class` / `platform` | 空 | 精确值，大小写不敏感 |
| `q` 或 `search` | 空 | 名称/entity_id/设备/区域/状态/class/platform 搜索 |
| `include_hidden` | `false` | 包含 `hidden_by` 实体 |
| `include_disabled` | `false` | 包含 `disabled_by` 实体 |
| `limit` | `500` | 1–2000 |
| `offset` | `0` | 分页偏移 |
| `refresh` | `false` | 跳过短缓存重建模型 |

返回：`status`、`generated_at`、`cached`、`total`、`limit`、`offset`、`entities`。

### `GET /api/v1/entities/{entity_id}`

返回 `status`、`generated_at`、`cached`、`entity`。不存在返回 404。

### `GET /api/v1/entities/{entity_id}/history?hours=24`

- `hours`：1–168，默认 24
- 透传 HA `/api/history/period`（带 `filter_entity_id`、`minimal_response`、`no_attributes`）
- 返回 `status`、`entity_id`、`hours`、`history`；`history` 是 HA 原生数组（通常为按实体分组的列表）

### `GET /api/v1/services`

返回 HA 服务目录（过滤掉 `allowed_domains` 之外的 domain）。可用 `?domain=light&refresh=1` 筛选/刷新。

```json
{
  "status": "ok",
  "generated_at": "...",
  "services": [
    {
      "domain": "light",
      "services": {
        "turn_on": {"name": "Turn on", "fields": {}, "target": {}},
        "turn_off": {"name": "Turn off"}
      }
    }
  ]
}
```

### `GET /api/v1/services/{domain}`

返回该 domain 的服务定义对象（HA 的 `services` 子树）。

### `POST /api/v1/services/{domain}/{service}`

调用任意 HA 服务。请求体是标准的服务数据 JSON 对象，例如：

```json
{"entity_id":"light.living_room","brightness_pct":40}
```

- 需要 `allow_control: true`；否则返回 403 `control_disabled`
- 需要 domain 在 `allowed_domains` 内；否则返回 403 `domain_not_allowed`
- 可带 `?return_response=1`，透传 HA 的响应模式（适合 `weather.get_forecasts` 等需要返回值的服务）
- 成功返回：

```json
{
  "status": "ok",
  "domain": "light",
  "service": "turn_on",
  "result": []
}
```

`result` 是 HA `/api/services/...` 的原生返回（无 `return_response` 时通常为状态数组；带 `return_response` 时为 `{"changed_states":[...],"service_response":{...}}`）。

### `GET /api/v1/events`

插件维持一个 HA WebSocket `state_changed` 订阅，并把最近事件保存在有界内存环中。客户端用递增序号轮询：

| 参数 | 默认 | 说明 |
|---|---|---|
| `since` | `0` | 只返回 `seq > since` 的事件 |
| `limit` | `200` | 1–1000，并受插件 `event_buffer_size` 上限约束 |
| `entity_id` / `domain` | 空 | 过滤 |

返回：

```json
{
  "status": "ok",
  "oldest_seq": 100,
  "latest_seq": 131,
  "gap": false,
  "events": [
    {
      "seq": 131,
      "event_type": "state_changed",
      "time_fired": "2026-12-18T12:00:00.000Z",
      "entity_id": "light.living_room",
      "domain": "light",
      "name": "客厅主灯",
      "old_state": "off",
      "new_state": "on",
      "state_changed": true,
      "attributes": {"brightness": 128},
      "attributes_changed": true,
      "last_changed": "...",
      "last_updated": "...",
      "context_id": "..."
    }
  ],
  "monitor": {
    "connected": true,
    "subscribed": true,
    "received": 12,
    "recorded": 10,
    "filter_domains": ["*"]
  }
}
```

- 如果 `since` 早于当前环中最老事件，`gap` 为 `true`，客户端应重新拉一次 `/model`。
- 事件环保存在内存中，重启后序号从 0 开始。
- `allowed_domains` 同时过滤事件记录。

### `GET /api/v1/events/status`

只返回 `status` 与 `monitor` 状态。

### `GET /api/v1/areas` / `devices` / `floors`

分别返回模型中的对应数组，带 `generated_at` 与 `cached`。

## 响应状态码约定

| 状态 | 含义 |
|---|---|
| 200 | 成功 |
| 400 | JSON/参数/entity_id 非法 |
| 401 | 机器 API Token 缺失或错误 |
| 403 | `control_disabled` / `domain_not_allowed` / 只读 |
| 404 | 实体、service、路由不存在 |
| 405 | 方法不允许（响应带 `Allow`） |
| 502 | HA Core 不可达、认证异常或返回错误 |
| 500 | 插件内部错误 |
| 413 | 请求体超过 1 MiB |

## 推荐 App 流程

1. `GET /model` 建立房间/设备/实体/状态初始视图；
2. 每 5–10 秒 `GET /events?since=<last_seq>`；`gap=true` 时重新拉 `/model`；
3. 根据 `entity.capabilities` 渲染通用控件；未知类型使用 `GET /services` 的服务目录做通用调用；
4. 控件动作调用 `POST /services/{domain}/{service}`，成功后顺手更新本地状态或等事件回流；
5. 不保存 HA 的长期访问令牌；KinWeave 侧只持有由 kinweave-agent / 后续服务鉴权体系管理的凭据。

## 插件内部面板路径

- `GET /`、`/index.html`、`/app.js`、`/style.css`、`/home-core.js`、`/home-cards.css`、`/floorplan.svg`、`/favicon.svg`：桌面/平板主面板静态资源
- `GET /mobile`、`/mobile.html`、`/mobile.js`、`/mobile.css`：手机主面板（不含 3D 房屋）
- `GET /advanced`、`/advanced.html`、`/advanced.js`、`/advanced.css`：管理面板（全部实体、原始服务、设置与 Token）
- `GET /ui-api/v1/settings`：显示机器 API Token 与运行信息（仅 Ingress 监听器）
- `/ui-api/v1/...`：其余 API 的 UI 同源代理（不带机器 Token，依赖 HA Ingress 登录态）

`/ui-api/...` 和 `/api/v1/settings` **不会**在机器 API 监听器上提供；OpenWrt 桥也只允许 `/api/v1/` 和 `/health`。
