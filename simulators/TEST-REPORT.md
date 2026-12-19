# KinWeave 适配层模拟实测报告

> 说明：本报告记录的是房间分布调整前的集中测试基线（所有模拟设备在 `KW Simulation` 区域，11 个 MQTT 设备 / 23 个 MQTT 实体）。之后默认布局改为 `home_layout.json`，23 个模拟设备分布到客厅/卧室/厨房，共 50 个 MQTT 实体；能力推导结论仍适用。

测试日期：2026-12-19  
测试对象：当前 KinWeave HA 插件 0.1.0 + 标准 Home Assistant 实体，**未修改任何 KinWeave 适配层、面板或桥代码**。

## 测试环境

- Home Assistant 2026.11.2 / Supervisor 2026.12.2 / aarch64
- KinWeave 插件从 Gitee 仓库安装为 `3116bec8_kinweave_haos`，0.1.0，已启动
- HA 已配置 MQTT 集成；模拟器使用 HA 的 Mosquitto broker（`192.168.1.214:1883`）
- 模拟器：23 个 MQTT discovery 实体 + 1 个标准 Template `media_player` 辅助实体
- 所有 MQTT 模拟设备通过 `suggested_area` 自动归入 `KW Simulation` 区域（Template media_player 默认没有绑定设备/区域）

## 一、自动发现结果

HA 中出现了 11 个 MQTT 模拟设备、23 个 MQTT 实体，加上 1 个 `media_player.kw_sim_tv` Template 辅助实体。等待一个刷新周期后，KinWeave `GET /api/v1/model` 中出现了全部模拟实体；没有为模拟设备改过任何插件代码。

KinWeave 模型在模拟设备加入后累计：

- 32 个设备，其中 11 个是模拟设备；
- 134 个实体，其中 24 个来自模拟器；
- 21 个 domain；
- 4 个区域，其中 `KW Simulation` 有 23 个实体、11 个设备（`media_player.kw_sim_tv` 因为未绑定设备，显示为未分配）。

### 模拟设备与识别结果

| 设备 | 实体/能力 | KinWeave 结果 |
|---|---|---|
| 两路开关 | 2 个 switch | 识别为 switch；capabilities 为 `toggle`、`turn_on`、`turn_off` |
| 人体感应器 | motion binary_sensor、光照、电池 | 识别为 binary_sensor / sensor；motion 状态可变化，电池和光照能展示 |
| 空调 | climate | capabilities 含 `turn_on`、`turn_off`、`set_temperature`、`set_hvac_mode`、`set_fan_mode`、`set_swing_mode`；温度、风速、摆风、湿度、动作等属性都进入模型 |
| 电视 | TV 后端 + Template media_player | media_player 被识别；capabilities 含 `turn_on`、`turn_off`、`play`、`play_pause`、`set_volume`、`mute`、`select_source`；后端 5 个 config 实体也在 API 中出现 |
| 温湿度传感器 | 2 个 sensor | 识别为 sensor，temperature/humidity 的 device_class、单位、状态类都保留 |
| 天花板灯 | light | capabilities 含 `toggle`、`turn_on`、`turn_off`、`set_brightness`、`set_color_temp` |
| 门磁 | binary_sensor | 识别为 binary_sensor，door 类别保留 |
| 窗帘 | cover | capabilities 含 `open`、`close`、`stop`、`set_position`；位置 0–100 可用 |
| 智能插座 | switch + power/energy/voltage/current sensor | 开关和 4 个传感器全部被识别 |
| 风扇 | fan | capabilities 含 `toggle`、`turn_on`、`turn_off`、`set_percentage` |
| 门锁 | lock | capabilities 含 `lock`、`unlock` |

结论：当前适配层对 Home Assistant 标准实体模型的覆盖并不只限于“开关/传感器”。新增的 climate、cover、fan、light、lock、media_player、number、select 等标准 domain 都会自动进入模型，并从属性推导通用能力。

## 二、控制链路

通过 KinWeave 的通用服务接口 `POST /api/v1/services/{domain}/{service}` 实际调用并观察 HA 状态，以下均返回 200 且状态发生预期变化：

- `switch.turn_off` / `switch.turn_on`
- `light.turn_on`（brightness + color_temp_kelvin）
- `climate.set_temperature`
- `climate.set_hvac_mode`
- `climate.set_fan_mode`
- `climate.set_swing_mode`
- `cover.set_cover_position`
- `lock.unlock`
- `fan.set_percentage`
- `media_player.volume_set`
- `media_player.turn_off` / `media_player.turn_on`
- `media_player.media_play_pause`
- `media_player.volume_mute`
- `select.select_option`
- `number.set_value`

电视 Template media_player 的电源、音量、音源、播放/暂停、静音链路均验证过；其中 MediaPlayer 的电源/播放/静音/音量/音源能力都由 KinWeave 的通用服务接口成功调用。也就是说，当前控制适配不是“只硬编码若干 service”，而是把标准 HA 服务调用透传下去。

## 三、UI 实际能力边界

根据本机 HA 插件面板当前 `app/web/app.js` 的渲染逻辑和实际 API 数据，当前适配层/面板的边界大致是：

### 已经能做到

- 自动读取 HA 区域、设备、实体、状态、属性、服务；
- 为 switch、light、climate、cover、fan、lock、media_player、select、number、button、scene/script、automation、vacuum、alarm 等标准 domain 生成通用控件；
- 空调支持模式、温度、风速、摆风、预设；
- 窗帘支持打开/停止/关闭/位置；
- 风扇支持百分比；
- 电视支持开关、播放/暂停、音量、音源；
- 门锁支持锁定/解锁；
- 服务和实体属性走通用模型；新增标准实体不需要改插件；
- 通用“服务”页仍能调用任意 HA 服务。

### 当前没有做到的

1. **没有历史图表/历史表格 UI。**  
   机器 API 的 `GET /api/v1/entities/{entity_id}/history?hours=6` 能返回温度的真实历史点，但面板没有历史查询/图表/表格视图；`app.js` 里也没有相应渲染逻辑。所以温度历史看不到属于 UI 能力缺口，不是这个温度传感器没有被识别。

2. **部分 capability 没有对应控件。**  
   - 灯的 metadata 已有 `set_color_temp`，但面板目前只看到亮度滑块，没有色温控件；
   - `media_player` 的 capabilities 有 `mute`，但面板没有静音控件（通用服务仍可调用）；
   - 电视当前没有媒体标题、播放进度、应用列表等更细的媒体 UI。

3. **UI 默认隐藏 diagnostic/config 实体。**  
   这是有意设计且符合 HA 习惯：API 仍包含 `entity_category: diagnostic/config` 的实体，面板默认过滤它们；设置里有“显示诊断/隐藏/禁用实体”开关。因此模拟器的电视后端 config 实体默认不会挤在面板里，但 API 中可见。

4. **辅助实体没有设备/区域归属时，会进入“未分配”。**  
   Template media_player 是通过 HA 辅助实体创建的，没有设备和区域；面板会通过“未分配”筛选显示它。`setup_tv_template.py` 支持 `--device-id` 绑定到设备，可用于避免这个情况。

5. **没有为每种设备做专属页面。**  
   当前是通用卡片/通用控件模型，不是逐设备或逐品牌的完整 UI；复杂设备的全部原生功能不会自动变成控件。这是“通用适配大部分标准能力”而不是“完整复刻 HA 所有前端能力”。

## 四、整体判断

当前 KinWeave 适配层已经能自动覆盖比最初预期更广的标准 domain：不仅能接开关、传感器、温湿度，还能接空调、电视、窗帘、风扇、锁、数值和选择器。这次没有为这些设备修改代码，所有变化都由 HA 标准实体模型驱动。

真正的边界主要在：

- **历史/统计类展示**尚未做 UI；
- **少数 capability 缺少面板控件**；
- **复杂设备的功能细节**不会自动获得一对一的专用 UI；
- 依赖标准 HA 实体模型，纯品牌私有/云端语义需要额外适配。

这与之前的判断一致：当前适配层做的是通用的实体/能力映射，适合覆盖大多数设备的常见功能；要做到“完整能力”则需要继续补通用 UI/功能（历史、色温、静音等）和特例语义，而不是继续堆叠“每个设备一个适配器”。
