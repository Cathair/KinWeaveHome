# KinWeave 设备模拟器

本目录用于在 PC 上模拟多种 Home Assistant 设备，再观察当前 KinWeave 插件/适配层/UI 能识别到哪里、哪些功能还缺。

**约束：模拟器只使用 Home Assistant 的标准接入方式（MQTT Discovery + 一个 HA 自带 Template media_player helper），不导入、不修改、不绕过 KinWeave 的适配层或面板代码。**

## 默认房间布局

默认会读取同目录的 `home_layout.json`，把模拟设备放进当前家庭已有的三个区域：

| 区域 | 模拟设备 |
|---|---|
| 客厅 | 空调、吸顶灯、窗帘、风扇、插座、两路开关、人体感应、入户门锁、电视 |
| 卧室 | 空调、吸顶灯、窗帘、风扇、插座、两路开关、人体感应、温湿度 |
| 厨房 | 吸顶灯、插座、两路开关、人体感应、温湿度、门磁 |

默认布局共 23 个 MQTT 设备、50 个 MQTT 实体，再加 1 个 Template `media_player`。原来的 11 台基础设备沿用原实体 ID；卧室/厨房新增实例在 object_id / entity_id 前加 `bedroom_`、`kitchen_` 前缀（例如 `climate.bedroom_kw_sim_ac`）。旧的 `KW Simulation` 单区域布局仍可用 `--legacy` 运行。

`home_layout.json` 中的 `area` 名称需要与 HA 区域名一致；默认是当前家庭的 **客厅 / 卧室 / 厨房**，如果你的 HA 房间名称不同，直接修改该 JSON 即可。

已有 HA 实例从旧布局升级时，Home Assistant 不会自动把已经存在的设备从 `KW Simulation` 搬到新区域；需要在 HA 中调整设备区域（当前实例已通过设备注册表迁移），或先 `--clean` 清掉旧 discovery 后重新发现。

## 设备类型与基础实体

下面列出 11 类基础设备和原来的 11 台设备实体 ID；默认房间布局会按房间复用这些类型，新增房间实例的 ID 带 `bedroom_` / `kitchen_` 前缀。

| 设备类型 | 主要实体 | 说明 |
|---|---|---|
| 两路开关 | `switch.kw_sim_switch_1`, `switch.kw_sim_switch_2` | 两路开关，带设备分组 |
| 人体感应器 | `binary_sensor.kw_sim_presence_motion`, `sensor.kw_sim_presence_illuminance`, `sensor.kw_sim_presence_battery` | 人体感应：移动/光照/电池；移动状态会周期变化 |
| 空调 | `climate.kw_sim_ac` | 模式、目标温度、当前温度、湿度、风速、摆风、动作 |
| 电视后端 | `switch.kw_sim_tv_power`, `switch.kw_sim_tv_playback`, `switch.kw_sim_tv_mute`, `number.kw_sim_tv_volume`, `select.kw_sim_tv_source` | 电视控制后端，标记为 config 类别 |
| 温湿度 | `sensor.kw_sim_temperature`, `sensor.kw_sim_humidity` | 温湿度，数值周期变化 |
| 吸顶灯 | `light.kw_sim_light` | 开关、亮度、色温 |
| 门磁 | `binary_sensor.kw_sim_door` | 门磁 |
| 窗帘 | `cover.kw_sim_curtain` | 位置、打开/停止/关闭 |
| 智能插座 | `switch.kw_sim_plug`, `sensor.kw_sim_plug_power`, `sensor.kw_sim_plug_energy`, `sensor.kw_sim_plug_voltage`, `sensor.kw_sim_plug_current` | 开关和功率/电量/电压/电流 |
| 风扇 | `fan.kw_sim_fan` | 开关和百分比风速 |
| 门锁 | `lock.kw_sim_lock` | 锁定/解锁 |
| 电视 helper | `media_player.kw_sim_tv` | Home Assistant 的 Template media_player 辅助实体，映射上面的电视后端；不是 MQTT 实体 |

默认布局下设备通过 `suggested_area` 进入客厅/卧室/厨房；`--legacy` 模式仍使用单个 `KW Simulation` 区域。

## 为什么电视单独用 Template media_player

Home Assistant 的 MQTT 集成目前没有 media_player 平台，不能通过 `homeassistant/media_player/.../config` 发现媒体播放器。因此本模拟器：

1. 用 MQTT 正常模拟电视后端（电源、播放/暂停、音量、静音、输入源）；
2. 用 `setup_tv_template.py` 通过 HA 的配置流程创建一个标准的 Template media_player helper，把这个后端映射成 `media_player.kw_sim_tv`。

这样测试的仍然是 Home Assistant 的标准 `media_player` 实体，而不是向 KinWeave 注入特殊数据。模拟器本身不包含任何 KinWeave 逻辑。

## 前置准备

1. Home Assistant 已启用 MQTT 集成并连接到 MQTT broker（本机为 HAOS 的 Mosquitto broker，端口 1883）。
2. 为模拟器准备一个 MQTT 账号。Mosquitto broker 插件可以采用任一方式：
   - 在插件配置的 `logins` 里添加一个本地 MQTT 用户；或
   - 创建一个带本地登录的 Home Assistant 用户，供 MQTT 客户端使用。
3. Python 3.10+，以及 `paho-mqtt`：

```sh
python -m pip install -r requirements.txt
```

4. 复制配置样例并填入 broker 信息：

```sh
copy config.example.json config.json
```

`config.json` 包含密码，已加入 `.gitignore`，不要提交。

## 启动与清理

启动全部模拟器（默认读取同目录 `home_layout.json`）：

```sh
python kinweave_device_simulator.py --config config.json
```

常用参数：

```sh
python kinweave_device_simulator.py --config config.json --list       # 只列出将发布的主题/实体
python kinweave_device_simulator.py --config config.json --static     # 关闭周期变化
python kinweave_device_simulator.py --config config.json --layout home_layout.json  # 指定布局
python kinweave_device_simulator.py --config config.json --legacy     # 旧 KW Simulation 单区域布局
python kinweave_device_simulator.py --config config.json --clean      # 清空当前布局的 discovery 与 retained 状态
```

停止模拟器后，MQTT 的 availability 会变为 `offline`，HA 中的实体仍会保留，但显示不可用。要彻底删除模拟设备，使用 `--clean`；Template media_player 需要另外在 HA 中删除。

## 创建电视的 Template helper

模拟器启动并等待 HA 发现 `switch.kw_sim_tv_power` 等实体后执行：

```sh
python setup_tv_template.py \
  --ha-url http://<ha-lan-ip> \
  --token-file <path-to-ha-long-lived-token>
```

脚本会检查 `media_player.kw_sim_tv` 是否已存在；如果存在则跳过。默认名称为 `客厅 电视`，可用 `--name` 改动；脚本不自动写入区域，可在 HA 的实体设置里把它放进 **客厅**。需要把 helper 绑定到设备时加 `--device-id <HA device_id>`。也可以用 HA 的 **设置 → 设备与服务 → 辅助实体 → 创建辅助实体 → Template → 媒体播放器** 手工创建，字段与脚本中的配置一致。

## 验证 KinWeave

1. 启动模拟器，在 HA 的 **设备与服务 → MQTT**（或开发者工具）中确认实体出现。
2. 等待 KinWeave 的注册表刷新周期（默认约 30 秒），或重启插件后刷新。
3. 打开 KinWeave 面板。侧栏入口若未显示，在插件页面打开 **Show in sidebar**；也可以直接走 API：

```sh
curl -H "Authorization: Bearer <machine-token>" \
  http://<ha-lan-ip>:8098/api/v1/model
```

4. 具体实测结果和当前适配边界见 [TEST-REPORT.md](TEST-REPORT.md)。

## 注意

- 这是 MQTT Discovery 模拟器，不是 Wi-Fi/ESPHome 空口模拟器。Wi-Fi 设备应使用真实的 ESPHome/Tasmota 设备，或针对具体集成选择相应模拟方案；MQTT 工具只用于验证 Home Assistant 实体到 KinWeave 的自动发现与 UI。
- `entity_category: config` 的电视后端实体会进入 HA 实体注册表和 KinWeave API；KinWeave 面板默认隐藏 `diagnostic`/`config` 实体，但可以在设置里打开“显示诊断/隐藏/禁用实体”查看。这是本次要观察的现行为。
- 本地测试账号建议只用于家庭内网测试；不要提交 `config.json` 或 HA 长期访问令牌。
