/*
 * KinWeave Home shared UI core.
 *
 * The bedroom/study/etc. slots are a fixed visual layout for the approved
 * 3D house. Real Home Assistant areas are discovered at runtime and mapped
 * onto those slots by name (with an index fallback). No room or device data
 * is hardcoded here; the slots only provide coordinates for the illustration.
 */
(function () {
  "use strict";

  const ICON_PATHS = {
    bolt: '<path d="M13 2 5 13.2h5.2L9 22l8-12.1h-5.3L13 2Z" fill="currentColor" stroke="none"/>',
    mic: '<rect x="9" y="3" width="6" height="10" rx="3"/><path d="M5 11a7 7 0 0 0 14 0M12 18v3M8.5 21h7"/>',
    moon: '<path d="M20.5 14.5A8.5 8.5 0 0 1 9.5 3.5a8.5 8.5 0 1 0 11 11Z"/>',
    sliders: '<path d="M4 6h8M16 6h4M4 12h2M10 12h10M4 18h12"/><circle cx="14" cy="6" r="2"/><circle cx="8" cy="12" r="2"/><circle cx="18" cy="18" r="2"/>',
    arrowLeft: '<path d="M19 12H5m6-6-6 6 6 6"/>',
    chevronRight: '<path d="m9 6 6 6-6 6"/>',
    chevronUp: '<path d="m6 15 6-6 6 6"/>',
    chevronDown: '<path d="m6 9 6 6 6-6"/>',
    close: '<path d="m6 6 12 12M18 6 6 18"/>',
    sun: '<circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.93 4.93l1.42 1.42M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.42-1.42M17.65 6.34l1.42-1.42"/>',
    camera: '<path d="M4 7h3l1.6-2h6.8L17 7h3a1 1 0 0 1 1 1v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a1 1 0 0 1 1-1Z"/><circle cx="12" cy="12.5" r="3.2"/>',
    bulb: '<path d="M9.2 18h5.6M10.3 21h3.4M12 3a6 6 0 0 0-3.9 10.6c.8.7 1.2 1.7 1.4 2.9h5c.2-1.2.6-2.2 1.4-2.9A6 6 0 0 0 12 3Z"/>',
    fan: '<circle cx="12" cy="12" r="1.7"/><g fill="currentColor" stroke="none"><path d="M12 10.2c0-3.8 1.3-6.4 3.5-6.4 1.9 0 2.4 2.6.8 4.4-1.2 1.3-2.7 2-4.3 2Z"/><path d="M12 10.2c0-3.8 1.3-6.4 3.5-6.4 1.9 0 2.4 2.6.8 4.4-1.2 1.3-2.7 2-4.3 2Z" transform="rotate(90 12 12)"/><path d="M12 10.2c0-3.8 1.3-6.4 3.5-6.4 1.9 0 2.4 2.6.8 4.4-1.2 1.3-2.7 2-4.3 2Z" transform="rotate(180 12 12)"/><path d="M12 10.2c0-3.8 1.3-6.4 3.5-6.4 1.9 0 2.4 2.6.8 4.4-1.2 1.3-2.7 2-4.3 2Z" transform="rotate(270 12 12)"/></g>',
    snowflake: '<path d="M12 2v20M3.5 7l17 10M20.5 7 3.5 17M12 5.5l2-2M12 5.5l-2-2M12 18.5l2 2M12 18.5l-2 2M7.5 8.7l2.3-.6M7.5 8.7l-1 2.1M16.5 8.7l-2.3-.6M16.5 8.7l1 2.1M7.5 15.3l2.3.6M7.5 15.3l-1-2.1M16.5 15.3l-2.3.6M16.5 15.3l1-2.1"/>',
    flame: '<path d="M12 22c4 0 7-2.8 7-6.8 0-3-1.7-5.3-4.2-7.1.2 2-1 3.5-2.1 4.1.3-3.8-1.4-7.3-3.8-9.2.1 4-2.5 6.1-3.1 9.2C8.2 15.6 6.9 18.1 12 22Z"/>',
    wind: '<path d="M3 8h11a3 3 0 1 0-3-3M3 12h16a2.5 2.5 0 1 1-2.5 2.5M3 16h8a2 2 0 1 1-2 2"/>',
    droplet: '<path d="M12 3s5.5 6 5.5 10a5.5 5.5 0 0 1-11 0C6.5 9 12 3 12 3Z"/>',
    curtain: '<path d="M5 3v18M19 3v18M8.5 3c.2 5-1.5 8.5-3 12M15.5 3c-.2 5 1.5 8.5 3 12M8 13h8"/>',
    power: '<path d="M12 3v9M7.1 6.1a8 8 0 1 0 9.8 0"/>',
    car: '<path d="M4 15h16l-1.2-4.5A2.4 2.4 0 0 0 16.5 9h-9A2.4 2.4 0 0 0 5.2 10.5L4 15ZM8 17.5a1.5 1.5 0 1 0 0 .1M16 17.5a1.5 1.5 0 1 0 0 .1"/>',
    thermometer: '<path d="M14 14.8V5a2 2 0 1 0-4 0v9.8a4 4 0 1 0 4 0ZM12 8v7.4"/>',
    home: '<path d="m3 11.5 9-7.5 9 7.5M5.5 10.3V20h13V10.3M9.5 20v-6h5v6"/>',
    vacuum: '<circle cx="12" cy="13" r="7"/><circle cx="12" cy="13" r="2"/><path d="M12 6V3M9 6l-1-2M15 6l1-2"/>',
    check: '<path d="m5 12 4 4L19 6"/>',
    plug: '<path d="M9 3v5M15 3v5M7 8h10v3a5 5 0 0 1-10 0V8ZM12 16v5"/>',
    sofa: '<path d="M4 11V8.5A1.5 1.5 0 0 1 5.5 7h1A1.5 1.5 0 0 1 8 8.5V11M8 11V9h8v2M16 11V8.5A1.5 1.5 0 0 1 17.5 7h1A1.5 1.5 0 0 1 20 8.5V11M3 11h18v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4Z"/>',
    bed: '<path d="M3 18V8a2 2 0 0 1 2-2h7v9h7a2 2 0 0 1 2 2v2M3 16h18M6 13h3v3H6z"/>',
    book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5V5.5ZM4 20.5A2.5 2.5 0 0 1 6.5 18H20v2.5H6.5A2.5 2.5 0 0 1 4 20.5Z"/>',
    pot: '<path d="M5 11h14v5a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4v-5ZM2 11h20M9 8c0-1.5 1-2 1.5-3M13 8c0-1.5 1-2 1.5-3M7 20v1M17 20v1"/>',
    bath: '<path d="M4 12h16v3a4 4 0 0 1-4 4H8a4 4 0 0 1-4-4v-3ZM6 12V6a2 2 0 0 1 4 0v6M8 19v2M16 19v2"/>',
    plant: '<path d="M12 21V9M12 9c0-4 3-6 6-6 0 4-2 6-6 6ZM12 13c0-3-2-5-5-5 0 3 2 5 5 5ZM12 17c0-2 2-4 4-4 0 3-1 4-4 4Z"/>',
    phone: '<rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 19h2"/>',
    monitor: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    expand: '<path d="M8 3H3v5M16 3h5v5M8 21H3v-5M16 21h5v-5"/>',
    compress: '<path d="M8 3v5H3M16 3v5h5M8 21v-5H3M16 21v-5h5"/>',
    lock: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    tv: '<rect x="3" y="4" width="18" height="12" rx="2"/><path d="M8 20h8M12 16v4"/>',
    sensor: '<circle cx="12" cy="12" r="8"/><path d="M8 12h8M12 8v8"/>',
    battery: '<rect x="3" y="8" width="16" height="8" rx="2"/><path d="M21 11v2M7 11v2"/>',
    door: '<path d="M5 21V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16M5 21h14M15 12h.01"/>',
    motion: '<circle cx="12" cy="12" r="2"/><path d="M5 12a7 7 0 0 1 14 0M8 12a4 4 0 0 1 8 0"/>',
    bell: '<path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9ZM10 21h4"/>',
    cloud: '<path d="M6 18a4 4 0 0 1-.8-7.9A6 6 0 0 1 17 9a4.5 4.5 0 0 1 1 8.9H6Z"/>',
    auto: '<path d="M4 12a8 8 0 0 1 14-5M20 12a8 8 0 0 1-14 5"/><path d="M18 4v4h-4M6 20v-4h4"/>'
  };

  const CONTROL_DOMAINS = new Set([
    "light", "switch", "climate", "fan", "cover", "lock", "media_player",
    "vacuum", "water_heater", "humidifier", "siren", "valve"
  ]);

  // Sensor classes that are useful in the everyday room view. Other readable
  // entities remain available in the management page.
  const SENSOR_CLASSES = new Set([
    "temperature", "humidity", "power", "energy", "illuminance", "battery",
    "door", "window", "opening", "garage_door", "motion", "occupancy",
    "smoke", "moisture", "co2", "pm25"
  ]);

  const CONTROL_PRIORITY = [
    "climate", "media_player", "light", "fan", "cover", "valve", "lock",
    "vacuum", "water_heater", "humidifier", "siren", "switch"
  ];
  const SENSOR_PRIORITY = [
    "temperature", "humidity", "power", "energy", "illuminance", "co2",
    "pm25", "smoke", "moisture", "door", "window", "opening", "garage_door",
    "motion", "occupancy", "battery"
  ];

  const MODE_LABELS = {
    off: "关闭", auto: "自动", cool: "制冷", heat: "制热", dry: "除湿",
    fan_only: "送风", fan: "送风", heat_cool: "冷热自动"
  };
  const MODE_ICONS = {
    off: "power", auto: "auto", cool: "snowflake", heat: "flame", dry: "droplet",
    fan_only: "wind", fan: "wind", heat_cool: "auto"
  };
  const FAN_LABELS = {
    auto: "自动", low: "低风", medium: "中风", high: "高风", on: "开", off: "关",
    quiet: "静音", turbo: "强风", middle: "中风"
  };

  const WEATHER_TEXT = {
    "clear-night": "晴",
    cloudy: "多云",
    fog: "雾",
    hail: "冰雹",
    lightning: "雷电",
    "lightning-rainy": "雷雨",
    partlycloudy: "局部多云",
    pouring: "暴雨",
    rainy: "雨",
    snowy: "雪",
    "snowy-rainy": "雨夹雪",
    sunny: "晴",
    windy: "大风",
    "windy-variant": "阵风",
    exceptional: "异常"
  };

  const WEATHER_ICONS = {
    "clear-night": "moon", cloudy: "cloud", fog: "cloud", hail: "cloud",
    lightning: "bolt", "lightning-rainy": "bolt", partlycloudy: "cloud",
    pouring: "droplet", rainy: "droplet", snowy: "snowflake",
    "snowy-rainy": "snowflake", sunny: "sun", windy: "wind",
    "windy-variant": "wind", exceptional: "sensor"
  };

  const DOMAIN_ICONS = {
    light: "bulb", switch: "plug", climate: "snowflake", fan: "fan",
    cover: "curtain", valve: "curtain", lock: "lock", media_player: "tv",
    vacuum: "vacuum", water_heater: "flame", humidifier: "droplet",
    siren: "bell"
  };

  const DEVICE_CLASS_ICONS = {
    temperature: "thermometer", humidity: "droplet", power: "bolt",
    energy: "bolt", battery: "battery", illuminance: "sun", door: "door",
    window: "door", opening: "door", garage_door: "door", motion: "motion",
    occupancy: "motion", smoke: "flame", moisture: "droplet", co2: "wind",
    pm25: "wind"
  };

  const BINARY_SENSOR_TEXT = {
    door: ["打开", "关闭"], window: ["打开", "关闭"], opening: ["打开", "关闭"],
    garage_door: ["打开", "关闭"], motion: ["有人", "无人"],
    occupancy: ["有人", "无人"], smoke: ["报警", "正常"],
    moisture: ["潮湿", "干燥"]
  };

  const ADJECTIVE = {
    light: "light", switch: "power", climate: "climate", fan: "fan",
    cover: "curtain", valve: "curtain", lock: "lock", media_player: "media",
    vacuum: "vacuum", water_heater: "water", humidifier: "humidifier",
    siren: "siren"
  };

  const MAP_WIDTH = 1400;
  const MAP_HEIGHT = 900;
  const MAP_SCALE = 42;
  const MAP_CENTER_X = 700;
  const MAP_CENTER_Y = 140;
  const MAP_COS30 = Math.cos(Math.PI / 6);
  const MAP_SIN30 = 0.5;

  // Fixed visual slots for the approved isometric house. They do not imply
  // that a Home Assistant installation has a matching area.
  const SCENE_SLOTS = [
    {
      id: "living",
      icon: "sofa",
      anchor: [4.8, 8.8, 1.2],
      focus: { tx: 2, ty: -1, scale: 1.2 },
      specific: ["livingroom", "living", "lounge", "客厅", "客餐厅", "起居室", "大厅", "家庭厅"],
      generic: [],
      devicePositions: [
        [5.3, 9.5, 1.85], [2.0, 4.45, 1.12], [0.85, 12.9, 1.25],
        [8.35, 9.3, 1.85], [8.65, 12.6, 1.55]
      ]
    },
    {
      id: "master",
      icon: "bed",
      anchor: [14.4, 3.3, 1.2],
      focus: { tx: -38, ty: -13, scale: 1.25 },
      specific: ["masterbedroom", "masterbed", "主卧", "主卧室", "主卧房"],
      generic: ["卧室"],
      devicePositions: [
        [14.9, 2.8, 2.0], [11.95, 1.2, 0.9], [10.6, 5.5, 1.8],
        [17.3, 5.7, 1.5], [15.2, 5.1, 1.3]
      ]
    },
    {
      id: "study",
      icon: "book",
      anchor: [6.6, 2.0, 1.2],
      focus: { tx: -26, ty: 13, scale: 1.3 },
      specific: ["study", "homeoffice", "office", "书房", "工作室", "工作间"],
      generic: [],
      devicePositions: [
        [6.5, 2.0, 2.0], [6.7, 0.7, 1.0], [8.4, 3.2, 1.8],
        [8.6, 1.5, 1.4], [7.6, 4.9, 1.4]
      ]
    },
    {
      id: "second",
      icon: "bed",
      anchor: [11.0, 8.9, 1.1],
      focus: { tx: -21, ty: -22, scale: 1.32 },
      specific: ["secondbedroom", "secondbed", "次卧", "次卧室", "儿童房", "kidsroom", "客卧", "guestroom"],
      generic: ["卧室"],
      devicePositions: [
        [11.2, 8.4, 1.9], [12.3, 9.4, 1.7], [9.5, 10.3, 1.4],
        [10.4, 7.1, 1.2], [13.4, 10.1, 1.2]
      ]
    },
    {
      id: "kitchen",
      icon: "pot",
      anchor: [2.0, 2.0, 1.3],
      focus: { tx: -16, ty: 27, scale: 1.32 },
      specific: ["kitchen", "厨房", "餐厨"],
      generic: [],
      devicePositions: [
        [2.0, 2.0, 2.0], [2.7, 0.7, 1.7], [0.7, 1.7, 1.1],
        [1.2, 3.2, 1.2], [2.8, 2.7, 1.1]
      ]
    },
    {
      id: "guestBath",
      icon: "bath",
      anchor: [15.3, 11.4, 1.1],
      focus: { tx: -26, ty: -44, scale: 1.34 },
      specific: ["guestbathroom", "guestbath", "bathroom", "客卫", "卫生间", "公共卫生间", "洗手间", "浴室"],
      generic: [],
      devicePositions: [
        [15.0, 11.4, 1.9], [16.4, 11.2, 1.8], [14.3, 11.9, 1.0],
        [16.2, 10.2, 1.2], [14.6, 12.5, 0.9]
      ]
    },
    {
      id: "masterBath",
      icon: "bath",
      anchor: [15.3, 8.4, 1.1],
      focus: { tx: -33, ty: -35, scale: 1.34 },
      specific: ["masterbathroom", "masterbath", "主卫", "主卫生间", "主浴室"],
      generic: [],
      devicePositions: [
        [14.8, 8.3, 1.9], [16.4, 8.3, 1.8], [13.9, 9.0, 1.2],
        [16.3, 9.4, 1.2], [14.1, 7.2, 1.0]
      ]
    },
    {
      id: "balcony",
      icon: "plant",
      anchor: [11.0, 12.4, 1.1],
      focus: { tx: -12, ty: -33, scale: 1.34 },
      specific: ["balcony", "terrace", "阳台", "露台", "阳光房"],
      generic: [],
      devicePositions: [
        [10.8, 12.6, 1.9], [12.4, 11.7, 1.4], [10.0, 12.4, 0.9],
        [12.6, 13.4, 1.3], [9.1, 11.6, 1.1]
      ]
    }
  ];

  const state = {
    settings: null,
    model: null,
    home: null,
    entities: new Map(),
    signature: "",
    loading: false,
    connected: false,
    lastError: null,
    historyCache: new Map()
  };
  const listeners = new Set();
  let toastHandler = null;
  let pollTimer = null;
  let pollingStarted = false;
  let controlsBound = false;
  let fullscreenBound = false;

  function iconSvg(name) {
    return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">${ICON_PATHS[name] || ""}</svg>`;
  }

  function hydrateIcons(root = document) {
    if (!root || !root.querySelectorAll) return;
    root.querySelectorAll("[data-icon]").forEach((el) => {
      el.innerHTML = iconSvg(el.dataset.icon);
    });
  }

  function esc(value) {
    return String(value ?? "").replace(
      /[&<>"']/g,
      (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char])
    );
  }

  function formatNumber(value) {
    const number = Number(value);
    if (!Number.isFinite(number)) return "—";
    const rounded = Math.round(number * 10) / 10;
    return Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1);
  }

  function formatTemp(value) {
    const number = Number(value);
    if (!Number.isFinite(number)) return "—";
    return Math.round(number * 10) / 10 === Math.round(number) ? String(Math.round(number)) : number.toFixed(1);
  }

  function formatPower(value) {
    const number = Number(value);
    if (!Number.isFinite(number)) return "—";
    const rounded = Math.round(number * 100) / 100;
    return Number.isInteger(rounded)
      ? String(rounded)
      : rounded.toFixed(2).replace(/0+$/, "").replace(/\.$/, "");
  }

  function entityUnavailable(entity) {
    if (!entity) return true;
    if (entity.state_exists === false) return true;
    return String(entity.state ?? "").toLowerCase() === "unavailable";
  }

  function entityAvailable(entity) {
    return !entityUnavailable(entity);
  }

  function hasCap(entity, capability) {
    return Boolean(entity && (entity.capabilities || []).includes(capability));
  }

  function entityIsOn(entity) {
    if (!entity) return false;
    const value = String(entity.state ?? "").toLowerCase();
    if (["off", "unavailable", "unknown", "standby"].includes(value)) return false;
    if (entity.domain === "cover" || entity.domain === "valve") {
      return ["open", "opening"].includes(value);
    }
    if (entity.domain === "lock") return value === "unlocked" || value === "open";
    if (entity.domain === "media_player") return !["off", "standby"].includes(value);
    if (entity.domain === "vacuum") return ["cleaning", "returning"].includes(value);
    if (entity.domain === "climate") return value !== "off";
    return value === "on";
  }

  function entityActive(entity) {
    if (!entity) return false;
    const value = String(entity.state ?? "").toLowerCase();
    if (["off", "unavailable", "unknown"].includes(value)) return false;
    if (entity.domain === "binary_sensor") return value === "on";
    if (["sensor", "number", "input_number"].includes(entity.domain)) return false;
    if (entity.domain === "lock") return value === "unlocked" || value === "open";
    if (entity.domain === "cover" || entity.domain === "valve") {
      return ["open", "opening"].includes(value);
    }
    return true;
  }

  function domainAllowed(domain) {
    const allowed = state.settings && Array.isArray(state.settings.allowed_domains)
      ? state.settings.allowed_domains
      : ["*"];
    return allowed.includes("*") || allowed.includes(domain);
  }

  function controlDisabled(entity) {
    if (!entity) return true;
    if (!state.settings || !state.settings.allow_control) return true;
    if (!domainAllowed(entity.domain)) return true;
    return entityUnavailable(entity);
  }

  function kindFor(entity) {
    if (!entity) return "unknown";
    return ADJECTIVE[entity.domain] || entity.domain || "unknown";
  }

  function binarySensorText(entity) {
    const deviceClass = (entity.attributes || {}).device_class;
    const pair = BINARY_SENSOR_TEXT[deviceClass];
    const on = String(entity.state ?? "").toLowerCase() === "on";
    if (pair) return on ? pair[0] : pair[1];
    return on ? "打开" : "关闭";
  }

  function displayState(entity) {
    const domain = entity.domain;
    const raw = entity.state;
    const attrs = entity.attributes || {};
    if (entity.state_exists === false || raw === null || raw === undefined) return "无状态";
    const value = String(raw).toLowerCase();
    if (value === "unavailable") return "不可用";
    if (value === "unknown") return "未知";
    const unit = entity.unit ? ` ${entity.unit}` : "";

    if (domain === "light") {
      if (value === "on") {
        const brightness = Number(attrs.brightness);
        if (Number.isFinite(brightness)) return `已开启 · ${Math.round((brightness / 255) * 100)}%`;
        return "已开启";
      }
      return "已关闭";
    }
    if (domain === "binary_sensor") return binarySensorText(entity);
    if (["switch", "input_boolean", "siren", "humidifier"].includes(domain)) {
      return value === "on" ? "已开启" : "已关闭";
    }
    if (domain === "fan") {
      if (value !== "on") return "已关闭";
      const percentage = Number(attrs.percentage);
      return Number.isFinite(percentage) ? `已开启 · ${percentage}%` : "已开启";
    }
    if (domain === "automation") return value === "on" ? "已启用" : "已停用";
    if (domain === "script") return value === "off" ? "空闲" : "运行中";
    if (domain === "cover" || domain === "valve") {
      const labels = {
        open: "打开", closed: "关闭", opening: "正在打开",
        closing: "正在关闭", partially_open: "部分打开", stopped: "已停止"
      };
      const position = Number(attrs.current_position ?? attrs.current_valve_position);
      const positionText = Number.isFinite(position) ? ` · ${position}%` : "";
      return `${labels[value] || raw}${positionText}`;
    }
    if (domain === "lock") {
      const labels = { locked: "已锁定", unlocked: "已解锁", jammed: "卡住", opening: "正在打开", open: "已打开" };
      return labels[value] || raw;
    }
    if (domain === "climate") {
      const temperatureUnit = attrs.temperature_unit || entity.unit || attrs.unit_of_measurement || "°C";
      const current = Number(attrs.current_temperature);
      const target = Number(attrs.temperature);
      const parts = [];
      if (Number.isFinite(current)) parts.push(`当前 ${formatNumber(current)}${temperatureUnit}`);
      if (Number.isFinite(target)) parts.push(`目标 ${formatNumber(target)}${temperatureUnit}`);
      return parts.length ? parts.join(" · ") : raw;
    }
    if (domain === "water_heater") {
      const temperature = Number(attrs.temperature);
      return Number.isFinite(temperature) ? `${formatNumber(temperature)}${unit || "°C"}` : raw;
    }
    if (domain === "media_player") {
      const labels = {
        off: "已关闭", idle: "空闲", playing: "正在播放", paused: "已暂停",
        buffering: "缓冲中", standby: "待机", on: "已开启"
      };
      return labels[value] || raw;
    }
    if (domain === "vacuum") {
      const labels = {
        cleaning: "清扫中", docked: "已回充", returning: "正在回充",
        idle: "空闲", paused: "已暂停", error: "故障"
      };
      return labels[value] || raw;
    }
    if (domain === "alarm_control_panel") {
      const labels = {
        disarmed: "已撤防", armed_home: "在家设防", armed_away: "离家设防",
        armed_night: "夜间设防", armed_vacation: "度假设防", triggered: "已触发",
        pending: "等待中", arming: "设防中", disarming: "撤防中"
      };
      return labels[value] || raw;
    }
    if (domain === "sensor" || domain === "number" || domain === "input_number") {
      const numeric = Number(raw);
      return Number.isFinite(numeric) ? `${formatNumber(raw)}${unit}` : `${raw}${unit}`;
    }
    if (value === "on") return "开启";
    if (value === "off") return "关闭";
    return `${raw}${unit}`;
  }

  function markerState(entity) {
    if (entityUnavailable(entity)) return "不可用";
    const domain = entity.domain;
    const attrs = entity.attributes || {};
    const value = String(entity.state ?? "").toLowerCase();
    if (domain === "sensor" || domain === "number" || domain === "input_number") {
      return displayState(entity);
    }
    if (domain === "binary_sensor") return binarySensorText(entity);
    if (domain === "climate") {
      if (value === "off") return "关闭";
      const target = Number(attrs.temperature);
      const unit = attrs.temperature_unit || entity.unit || "°C";
      return Number.isFinite(target) ? `${formatNumber(target)}${unit}` : displayState(entity);
    }
    if (domain === "fan") {
      if (value !== "on") return "关闭";
      const percentage = Number(attrs.percentage);
      return Number.isFinite(percentage) ? `${percentage}%` : "开启";
    }
    if (domain === "cover" || domain === "valve") {
      const position = Number(attrs.current_position ?? attrs.current_valve_position);
      return Number.isFinite(position) ? `${position}%` : (entityIsOn(entity) ? "打开" : "关闭");
    }
    if (domain === "light" || domain === "switch" || domain === "humidifier" || domain === "siren") {
      return value === "on" ? "开启" : "关闭";
    }
    if (domain === "lock") return value === "locked" ? "已锁定" : (value === "unlocked" ? "已解锁" : displayState(entity));
    if (domain === "media_player") return displayState(entity);
    if (domain === "vacuum") return displayState(entity);
    return displayState(entity);
  }

  function markerAccent(entity) {
    if (!entity || !entityIsOn(entity)) return "#9d9284";
    const domain = entity.domain;
    if (domain === "light") return "#b4823f";
    if (domain === "climate") return "#4f8fbd";
    if (domain === "fan") return "#6e9088";
    if (domain === "cover" || domain === "valve") return "#a18a68";
    if (domain === "lock") return "#7c986f";
    if (domain === "media_player") return "#6f86a4";
    if (domain === "vacuum") return "#7c986f";
    if (domain === "water_heater") return "#528cba";
    if (domain === "humidifier") return "#7195ab";
    if (domain === "siren") return "#b4823f";
    return "#7c986f";
  }

  function entityIconName(entity) {
    if (!entity) return "home";
    if (entity.domain === "climate") {
      return MODE_ICONS[String(entity.state ?? "").toLowerCase()] || "snowflake";
    }
    const attrs = entity.attributes || {};
    if (entity.domain === "sensor" || entity.domain === "binary_sensor") {
      return DEVICE_CLASS_ICONS[attrs.device_class] || "sensor";
    }
    return DOMAIN_ICONS[entity.domain] || "home";
  }

  function entityIconSvg(entity) {
    return iconSvg(entityIconName(entity));
  }

  function weatherLabel(weather) {
    if (!weather) return "";
    return WEATHER_TEXT[weather.state] || weather.state || "";
  }

  function weatherIconName(weather) {
    if (!weather) return "cloud";
    return WEATHER_ICONS[weather.state] || "cloud";
  }

  function mapPercent(x, y, z = 0) {
    const projectedX = MAP_CENTER_X + (x - y) * MAP_COS30 * MAP_SCALE;
    const projectedY = MAP_CENTER_Y + (x + y) * MAP_SIN30 * MAP_SCALE - z * MAP_SCALE;
    return {
      left: (projectedX / MAP_WIDTH) * 100,
      top: (projectedY / MAP_HEIGHT) * 100
    };
  }

  function normalizeName(value) {
    return String(value || "").toLowerCase().replace(/[\s_\-·'"·]/g, "");
  }

  function areaNames(area) {
    const names = [area.name];
    if (Array.isArray(area.aliases)) names.push(...area.aliases);
    return names.map(normalizeName).filter(Boolean);
  }

  function areaIdOf(area) {
    return area.id ?? area.area_id ?? "";
  }

  function matchSlot(area, slot, useGeneric) {
    const names = areaNames(area);
    const synonyms = useGeneric ? slot.generic : slot.specific;
    return names.some((name) => synonyms.includes(name));
  }

  function sortByPriority(entities, domainPriority, classPriority) {
    return entities.slice().sort((a, b) => {
      const aIndex = a.domain === "sensor" || a.domain === "binary_sensor"
        ? classPriority.indexOf((a.attributes || {}).device_class)
        : domainPriority.indexOf(a.domain);
      const bIndex = b.domain === "sensor" || b.domain === "binary_sensor"
        ? classPriority.indexOf((b.attributes || {}).device_class)
        : domainPriority.indexOf(b.domain);
      const aRank = aIndex < 0 ? 999 : aIndex;
      const bRank = bIndex < 0 ? 999 : bIndex;
      if (aRank !== bRank) return aRank - bRank;
      return String(a.name || a.entity_id).localeCompare(String(b.name || b.entity_id), "zh-Hans-CN");
    });
  }

  function sensorValue(entity) {
    if (!entity || !entityAvailable(entity)) return null;
    const value = Number(entity.state);
    return Number.isFinite(value) ? value : null;
  }

  function readout(entity, label) {
    if (!entity) return null;
    const value = sensorValue(entity);
    if (value === null) return null;
    let unit = entity.unit || (entity.attributes || {}).unit_of_measurement || "";
    let displayValue = value;
    if (entity.attributes && entity.attributes.device_class === "power" && unit === "W" && Math.abs(value) >= 1000) {
      displayValue = value / 1000;
      unit = "kW";
    }
    return {
      entityId: entity.entity_id,
      name: entity.name,
      value: displayValue,
      unit,
      display: `${formatNumber(displayValue)}${unit ? ` ${unit}` : ""}`,
      label
    };
  }

  function pickSensor(entities, deviceClass) {
    const candidates = entities.filter((entity) => {
      if (entity.domain !== "sensor") return false;
      if ((entity.attributes || {}).device_class !== deviceClass) return false;
      if (entity.hidden || entity.disabled) return false;
      if (["diagnostic", "config"].includes(entity.entity_category)) return false;
      return true;
    });
    candidates.sort((a, b) => {
      const availability = Number(entityAvailable(b)) - Number(entityAvailable(a));
      if (availability !== 0) return availability;
      const assigned = Number(Boolean(b.area_id)) - Number(Boolean(a.area_id));
      if (assigned !== 0) return assigned;
      return String(a.entity_id).localeCompare(b.entity_id);
    });
    return candidates.find((entity) => sensorValue(entity) !== null) || null;
  }

  function pickWeather(entities) {
    const candidates = entities.filter((entity) => {
      if (entity.domain !== "weather") return false;
      if (entity.hidden || entity.disabled) return false;
      if (["diagnostic", "config"].includes(entity.entity_category)) return false;
      return true;
    });
    return candidates[0] || null;
  }

  function buildHome(model, settings) {
    const sourceAreas = Array.isArray(model.areas) ? model.areas : [];
    const entities = Array.isArray(model.entities) ? model.entities.filter((entity) => {
      if (entity.hidden || entity.disabled) return false;
      if (["diagnostic", "config"].includes(entity.entity_category)) return false;
      return true;
    }) : [];

    const areaMap = new Map(sourceAreas.map((area) => [areaIdOf(area), area]));
    const visibleEntities = entities.filter((entity) => {
      const value = entity.entity_category;
      if (value && ["diagnostic", "config"].includes(value)) return false;
      if (entity.area_id && !areaMap.has(entity.area_id)) return false;
      if (CONTROL_DOMAINS.has(entity.domain)) return true;
      if (entity.domain === "sensor" || entity.domain === "binary_sensor") {
        return SENSOR_CLASSES.has((entity.attributes || {}).device_class);
      }
      return false;
    });

    const assignedEntities = visibleEntities.filter((entity) => entity.area_id && areaMap.has(entity.area_id));
    const byArea = new Map();
    for (const entity of assignedEntities) {
      if (!byArea.has(entity.area_id)) byArea.set(entity.area_id, []);
      byArea.get(entity.area_id).push(entity);
    }

    const slotForArea = new Map();
    const usedSlots = new Set();
    const match = (useGeneric) => {
      for (const slot of SCENE_SLOTS) {
        if (usedSlots.has(slot.id)) continue;
        const area = sourceAreas.find((candidate) => {
          if (slotForArea.has(areaIdOf(candidate))) return false;
          return matchSlot(candidate, slot, useGeneric);
        });
        if (area) {
          usedSlots.add(slot.id);
          slotForArea.set(areaIdOf(area), { slot, fallback: false });
        }
      }
    };
    match(false);
    match(true);
    const fallbackSlots = SCENE_SLOTS.filter((slot) => !usedSlots.has(slot.id));
    const fallbackAreas = sourceAreas.filter((area) => !slotForArea.has(areaIdOf(area)));
    fallbackAreas.forEach((area, index) => {
      const slot = fallbackSlots[index];
      if (slot) {
        usedSlots.add(slot.id);
        slotForArea.set(areaIdOf(area), { slot, fallback: true });
      }
    });

    const rooms = sourceAreas.map((area) => {
      const roomEntities = byArea.get(areaIdOf(area)) || [];
      const controls = sortByPriority(
        roomEntities.filter((entity) => CONTROL_DOMAINS.has(entity.domain)),
        CONTROL_PRIORITY,
        SENSOR_PRIORITY
      );
      const sensors = sortByPriority(
        roomEntities.filter((entity) => entity.domain === "sensor" || entity.domain === "binary_sensor"),
        CONTROL_PRIORITY,
        SENSOR_PRIORITY
      );
      const matched = slotForArea.get(areaIdOf(area)) || null;
      const slot = matched ? matched.slot : null;
      const fallback = matched ? matched.fallback : true;
      const deviceIds = new Set();
      for (const entity of roomEntities) {
        deviceIds.add(entity.device_id || `entity:${entity.entity_id}`);
      }
      const markerBase = controls.length ? controls : sensors;
      const markerLimit = slot
        ? Math.min(fallback ? 3 : 5, slot.devicePositions.length)
        : 0;
      const markers = slot ? markerBase.slice(0, markerLimit).map((entity, index) => ({
        entity,
        point: mapPercent(...slot.devicePositions[index])
      })) : [];
      const markerPoint = slot ? mapPercent(...slot.anchor) : null;
      const miniBase = controls.length ? controls : sensors;
      return {
        id: areaIdOf(area),
        name: area.name,
        floorId: area.floor_id || null,
        icon: matched && !fallback ? slot.icon : "home",
        slotId: slot ? slot.id : null,
        slotIndex: slot ? SCENE_SLOTS.findIndex((candidate) => candidate.id === slot.id) : 99,
        fallback,
        synthetic: false,
        focus: slot ? slot.focus : { tx: 0, ty: 0, scale: 1 },
        markerPoint,
        markers,
        controls,
        sensors,
        miniEntities: miniBase.slice(0, 4),
        activeCount: controls.filter(entityActive).length,
        deviceCount: deviceIds.size,
        entityCount: roomEntities.length,
        canAllOff: controls.some(canTurnOff)
      };
    });

    rooms.sort((a, b) => {
      const fallbackOrder = Number(a.fallback) - Number(b.fallback);
      if (fallbackOrder !== 0) return fallbackOrder;
      if (a.slotIndex !== b.slotIndex) return a.slotIndex - b.slotIndex;
      return String(a.name).localeCompare(String(b.name), "zh-Hans-CN");
    });

    const unassignedEntities = visibleEntities.filter((entity) => !entity.area_id);
    if (unassignedEntities.length) {
      const controls = sortByPriority(
        unassignedEntities.filter((entity) => CONTROL_DOMAINS.has(entity.domain)),
        CONTROL_PRIORITY,
        SENSOR_PRIORITY
      );
      const sensors = sortByPriority(
        unassignedEntities.filter((entity) => entity.domain === "sensor" || entity.domain === "binary_sensor"),
        CONTROL_PRIORITY,
        SENSOR_PRIORITY
      );
      const deviceIds = new Set();
      for (const entity of unassignedEntities) {
        deviceIds.add(entity.device_id || `entity:${entity.entity_id}`);
      }
      const miniBase = controls.length ? controls : sensors;
      rooms.push({
        id: "__unassigned__",
        name: "未分配",
        floorId: null,
        icon: "home",
        slotId: null,
        slotIndex: 99,
        fallback: true,
        synthetic: true,
        focus: { tx: 0, ty: 0, scale: 1 },
        markerPoint: null,
        markers: [],
        controls,
        sensors,
        miniEntities: miniBase.slice(0, 4),
        activeCount: controls.filter(entityActive).length,
        deviceCount: deviceIds.size,
        entityCount: unassignedEntities.length,
        canAllOff: controls.some(canTurnOff)
      });
    }

    const roomById = new Map(rooms.map((room) => [room.id, room]));
    const allControls = rooms.flatMap((room) => room.controls);
    const assignedControls = rooms
      .filter((room) => !room.synthetic)
      .flatMap((room) => room.controls);
    const scenes = entities
      .filter((entity) => entity.domain === "scene" || entity.domain === "script")
      .sort((a, b) => String(a.name || a.entity_id).localeCompare(String(b.name || b.entity_id), "zh-Hans-CN"));

    const temperature = readout(pickSensor(entities, "temperature"), "temperature");
    const humidity = readout(pickSensor(entities, "humidity"), "humidity");
    const power = readout(pickSensor(entities, "power"), "power");
    const energyEntity = pickSensor(entities, "energy");
    const energy = readout(energyEntity, "energy");
    if (energy) {
      energy.label = /今日|今天|today/i.test(String(energy.name || "")) ? "今日" : "累计";
    }
    const weatherEntity = pickWeather(entities);
    let weather = null;
    if (weatherEntity) {
      const attrs = weatherEntity.attributes || {};
      const temperatureValue = Number(attrs.temperature);
      weather = {
        entityId: weatherEntity.entity_id,
        name: weatherEntity.name,
        state: String(weatherEntity.state ?? ""),
        condition: weatherLabel(weatherEntity),
        icon: weatherIconName(weatherEntity),
        value: Number.isFinite(temperatureValue) ? temperatureValue : null,
        unit: attrs.temperature_unit || "°C",
        display: Number.isFinite(temperatureValue)
          ? `${weatherLabel(weatherEntity)} ${formatTemp(temperatureValue)}${attrs.temperature_unit || "°C"}`
          : weatherLabel(weatherEntity)
      };
    }

    const locationName = (model.home_assistant && model.home_assistant.location_name)
      || (settings && settings.title)
      || "我的家";
    const timeZone = model.home_assistant && model.home_assistant.time_zone;

    return {
      rooms,
      roomById,
      summary: { temperature, humidity, power, energy, weather },
      scenes,
      controls: allControls,
      allOffControls: assignedControls,
      hasUnassigned: rooms.some((room) => room.synthetic),
      stats: {
        rooms: sourceAreas.length,
        devices: (model.counts && model.counts.devices) || new Set(
          visibleEntities.map((entity) => entity.device_id || entity.entity_id)
        ).size,
        entities: (model.counts && model.counts.entities) || visibleEntities.length
      },
      canAllOff: assignedControls.some(canTurnOff),
      readOnly: !(settings && settings.allow_control),
      locationName,
      timeZone,
      title: settings && settings.title ? settings.title : "KinWeave Home"
    };
  }

  function modelSignature(model) {
    if (!model) return "";
    const copy = Object.assign({}, model);
    delete copy.generated_at;
    return JSON.stringify(copy);
  }

  function buildSparkline(values) {
    if (!Array.isArray(values) || values.length < 2) return null;
    const maximumPoints = 48;
    let samples = values;
    if (samples.length > maximumPoints) {
      const step = samples.length / maximumPoints;
      samples = Array.from({ length: maximumPoints }, (_, index) =>
        samples[Math.floor(index * step)]
      );
    }
    const min = Math.min(...samples);
    const max = Math.max(...samples);
    const span = max - min || 1;
    const width = 100;
    const height = 40;
    const pad = 3;
    const points = samples.map((value, index) => {
      const x = pad + (index / (samples.length - 1)) * (width - pad * 2);
      const y = height - pad - ((value - min) / span) * (height - pad * 2);
      return `${x.toFixed(2)} ${y.toFixed(2)}`;
    });
    const line = `M${points.join(" L")}`;
    const firstX = (pad).toFixed(2);
    const lastX = (width - pad).toFixed(2);
    return {
      line,
      fill: `${line} L${lastX} ${height} L${firstX} ${height} Z`,
      points: samples.length,
      min,
      max
    };
  }

  function applyCachedSparkline() {
    const power = state.home && state.home.summary && state.home.summary.power;
    if (!power || !power.entityId) return;
    const cached = state.historyCache.get(power.entityId);
    if (cached && cached.sparkline) power.sparkline = cached.sparkline;
  }

  async function loadPowerHistory() {
    const power = state.home && state.home.summary && state.home.summary.power;
    if (!power || !power.entityId) return;
    const entityId = power.entityId;
    const now = Date.now();
    const cached = state.historyCache.get(entityId);
    if (cached && (cached.fetching || now - cached.at < 300000)) return;
    state.historyCache.set(entityId, {
      at: now,
      sparkline: cached ? cached.sparkline : null,
      fetching: true
    });
    try {
      const payload = await api(
        `/v1/entities/${encodeURIComponent(entityId)}/history?hours=24`
      );
      const history = payload && payload.history ? payload.history : payload;
      const rows = Array.isArray(history) ? history.flat() : [];
      const values = rows
        .map((row) => Number(row && row.state))
        .filter((value) => Number.isFinite(value));
      const sparkline = buildSparkline(values);
      state.historyCache.set(entityId, {
        at: Date.now(),
        sparkline,
        fetching: false
      });
      if (state.home && state.home.summary && state.home.summary.power
        && state.home.summary.power.entityId === entityId) {
        state.home.summary.power.sparkline = sparkline;
        notify("history");
      }
    } catch (error) {
      state.historyCache.set(entityId, {
        at: Date.now(),
        sparkline: cached ? cached.sparkline : null,
        fetching: false
      });
    }
  }

  async function api(path, options = {}) {
    const { method = "GET", body } = options;
    const request = { method, cache: "no-store", headers: {} };
    if (body !== undefined) {
      request.headers["Content-Type"] = "application/json";
      request.body = JSON.stringify(body);
    }
    const response = await fetch(`./ui-api${path}`, request);
    const text = await response.text();
    let payload = null;
    try {
      payload = text ? JSON.parse(text) : null;
    } catch {
      payload = { raw: text };
    }
    if (!response.ok) {
      const message = payload && (payload.error || payload.message || payload.detail);
      const error = new Error(message || `请求失败 (${response.status})`);
      error.status = response.status;
      error.payload = payload;
      throw error;
    }
    return payload;
  }

  async function callService(domain, service, data) {
    return api(`/v1/services/${encodeURIComponent(domain)}/${encodeURIComponent(service)}`, {
      method: "POST",
      body: data
    });
  }

  function showToast(message, type = "info") {
    if (typeof toastHandler === "function") {
      toastHandler(message, type);
    } else if (window.console) {
      console[type === "error" ? "error" : "log"](`[KinWeave] ${message}`);
    }
  }

  function notify(reason) {
    listeners.forEach((listener) => {
      try {
        listener(state.home, reason);
      } catch (error) {
        console.error("[KinWeave] render failed", error);
      }
    });
  }

  function subscribe(listener) {
    listeners.add(listener);
    if (state.home) listener(state.home, "initial");
    return () => listeners.delete(listener);
  }

  async function refresh(force = false, reason = "poll") {
    if (state.loading) return;
    state.loading = true;
    try {
      const model = await api("/v1/model");
      const signature = modelSignature(model);
      const changed = force || signature !== state.signature;
      state.model = model;
      state.entities = new Map((model.entities || []).map((entity) => [entity.entity_id, entity]));
      state.signature = signature;
      state.home = buildHome(model, state.settings);
      applyCachedSparkline();
      state.connected = true;
      state.lastError = null;
      if (changed) notify(reason);
      void loadPowerHistory();
    } catch (error) {
      state.connected = false;
      const message = error && error.message ? error.message : "无法读取 Home Assistant 数据";
      const changed = state.lastError !== message;
      state.lastError = message;
      if (changed) showToast(`无法读取 Home Assistant 数据：${message}`, "error");
      if (!state.home) notify("error");
    } finally {
      state.loading = false;
    }
  }

  function startPolling() {
    if (pollingStarted) return;
    pollingStarted = true;
    pollTimer = window.setInterval(() => {
      if (!document.hidden) refresh(false, "poll");
    }, 5000);
    document.addEventListener("visibilitychange", () => {
      if (!document.hidden) refresh(false, "poll");
    });
  }

  function getEntity(entityId) {
    return state.entities.get(entityId) || null;
  }

  function roomFor(entity) {
    for (const room of (state.home ? state.home.rooms : [])) {
      if (room.controls.some((candidate) => candidate.entity_id === entity.entity_id)
        || room.sensors.some((candidate) => candidate.entity_id === entity.entity_id)) {
        return room;
      }
    }
    return null;
  }

  function escapeAttr(value) {
    return esc(value);
  }

  function disabledAttr(entity) {
    return controlDisabled(entity) ? "disabled" : "";
  }

  function renderSwitch(entity) {
    const on = entityIsOn(entity);
    return `<button class="switch" type="button" role="switch" aria-checked="${on}" aria-label="${esc(entity.name)}" data-kw-action="toggle" data-entity-id="${esc(entity.entity_id)}" ${disabledAttr(entity)}></button>`;
  }

  function showSwitch(entity) {
    if (["cover", "lock", "vacuum", "valve"].includes(entity.domain)) return false;
    return hasCap(entity, "turn_on") || hasCap(entity, "turn_off");
  }

  function sliderRow(entity, kind, label, min, max, step, value, unit, displayValue) {
    const minimum = Number(min);
    const maximum = Number(max);
    const numericValue = Number(value);
    const safeValue = Number.isFinite(numericValue) ? numericValue : minimum;
    const percent = maximum === minimum ? 0 : ((safeValue - minimum) / (maximum - minimum)) * 100;
    const safeDisplay = displayValue !== undefined ? displayValue : `${formatNumber(safeValue)}${unit || ""}`;
    return `
      <div class="slider-row">
        <span class="slider-label">${esc(label)}</span>
        <input type="range" min="${minimum}" max="${maximum}" step="${step}" value="${safeValue}"
          style="--value:${Math.max(0, Math.min(100, percent))}%"
          data-kw-slider="${esc(kind)}" data-entity-id="${esc(entity.entity_id)}"
          data-kw-unit="${esc(unit || "")}" aria-label="${esc(`${entity.name} ${label}`)}"
          ${disabledAttr(entity)}>
        <span class="slider-value">${esc(safeDisplay)}</span>
      </div>
    `;
  }

  function selectRow(entity, kind, label, options, current, serviceName) {
    if (!options || !options.length) return "";
    const selectOptions = options.map((option) => {
      const value = typeof option === "string" ? option : option.value;
      const text = typeof option === "string" ? (FAN_LABELS[option] || MODE_LABELS[option] || option) : option.label;
      return `<option value="${escapeAttr(value)}" ${String(current) === String(value) ? "selected" : ""}>${esc(text)}</option>`;
    }).join("");
    return `
      <label class="select-row">
        <span class="select-label">${esc(label)}</span>
        <select class="control-select" data-kw-select="${esc(kind)}" data-entity-id="${esc(entity.entity_id)}"
          data-kw-service="${esc(serviceName || "")}" ${disabledAttr(entity)}>
          ${selectOptions}
        </select>
      </label>
    `;
  }

  function actionButton(label, action, entity, extra) {
    const disabled = disabledAttr(entity);
    return `<button class="action-button ${extra || ""}" type="button" data-kw-action="${esc(action)}" data-entity-id="${esc(entity.entity_id)}" ${disabled}>${esc(label)}</button>`;
  }

  function controlStatus(entity) {
    return displayState(entity);
  }

  function climateModeButtons(entity) {
    if (!hasCap(entity, "set_hvac_mode")) return "";
    const attrs = entity.attributes || {};
    const modes = Array.isArray(attrs.hvac_modes) ? attrs.hvac_modes : [];
    if (!modes.length) return "";
    return `
      <div class="ac-mode-row">
        ${modes.map((mode) => `
          <button class="mini-control ${String(entity.state) === String(mode) ? "is-selected" : ""}" type="button"
            data-kw-action="hvac-mode" data-value="${escapeAttr(mode)}" data-entity-id="${esc(entity.entity_id)}"
            aria-label="${esc(MODE_LABELS[mode] || mode)}" ${disabledAttr(entity)}>
            <span class="inline-icon">${iconSvg(MODE_ICONS[mode] || "snowflake")}</span>
            <span>${esc(MODE_LABELS[mode] || mode)}</span>
          </button>
        `).join("")}
      </div>
    `;
  }

  function climateFanRow(entity) {
    if (!hasCap(entity, "set_fan_mode")) return "";
    const attrs = entity.attributes || {};
    const modes = Array.isArray(attrs.fan_modes) ? attrs.fan_modes : [];
    if (!modes.length) return "";
    return `
      <div class="ac-fan-row">
        <span class="mini-label">风速</span>
        <div class="fan-pills">
          ${modes.map((mode) => `
            <button class="fan-pill ${String(attrs.fan_mode) === String(mode) ? "is-selected" : ""}" type="button"
              data-kw-action="fan-mode" data-value="${escapeAttr(mode)}" data-entity-id="${esc(entity.entity_id)}"
              ${disabledAttr(entity)}>${esc(FAN_LABELS[mode] || mode)}</button>
          `).join("")}
        </div>
      </div>
    `;
  }

  function temperatureRow(entity) {
    if (!hasCap(entity, "set_temperature")) return "";
    const attrs = entity.attributes || {};
    const target = Number(attrs.temperature);
    const unit = attrs.temperature_unit || entity.unit || "°C";
    if (!Number.isFinite(target)) return "";
    return `
      <div class="temp-row">
        <button class="stepper" type="button" data-kw-action="temp-minus" data-entity-id="${esc(entity.entity_id)}" aria-label="降低温度" ${disabledAttr(entity)}>−</button>
        <div class="temp-value">${formatTemp(target)}<span>${esc(unit)}</span></div>
        <button class="stepper" type="button" data-kw-action="temp-plus" data-entity-id="${esc(entity.entity_id)}" aria-label="升高温度" ${disabledAttr(entity)}>+</button>
      </div>
    `;
  }

  function extraClimateControls(entity) {
    const attrs = entity.attributes || {};
    let html = "";
    if (hasCap(entity, "set_preset_mode") && Array.isArray(attrs.preset_modes) && attrs.preset_modes.length) {
      html += selectRow(entity, "preset-mode", "预设", attrs.preset_modes, attrs.preset_mode, "set_preset_mode");
    }
    if (hasCap(entity, "set_swing_mode") && Array.isArray(attrs.swing_modes) && attrs.swing_modes.length) {
      html += selectRow(entity, "swing-mode", "摆风", attrs.swing_modes, attrs.swing_mode, "set_swing_mode");
    }
    return html;
  }

  function lightBody(entity) {
    const attrs = entity.attributes || {};
    let html = "";
    if (hasCap(entity, "set_brightness")) {
      const brightness = Number(attrs.brightness);
      const percent = Number.isFinite(brightness) && brightness > 0
        ? Math.round((brightness / 255) * 100)
        : 0;
      html += sliderRow(entity, "brightness", "亮度", 0, 100, 1, percent, "%", `${percent}%`);
    }
    if (hasCap(entity, "set_color_temp")) {
      const min = Number(attrs.min_color_temp_kelvin) || (attrs.min_mireds ? Math.round(1e6 / Number(attrs.min_mireds)) : 2000);
      const max = Number(attrs.max_color_temp_kelvin) || (attrs.max_mireds ? Math.round(1e6 / Number(attrs.max_mireds)) : 6500);
      const rawCurrent = attrs.color_temp_kelvin ?? (attrs.color_temp ? Math.round(1e6 / Number(attrs.color_temp)) : null);
      const current = Number(rawCurrent);
      // Do not invent a current color temperature. A control is shown only
      // when the integration actually reports one alongside the capability.
      if (rawCurrent !== null && Number.isFinite(min) && Number.isFinite(max)
        && Number.isFinite(current) && max > min) {
        html += sliderRow(entity, "color_temp", "色温", min, max, 50, current, "K", `${Math.round(current)}K`);
      }
    }
    return html;
  }

  function fanBody(entity) {
    if (!hasCap(entity, "set_percentage")) return "";
    const attrs = entity.attributes || {};
    const percentage = Number(attrs.percentage);
    const value = Number.isFinite(percentage) ? percentage : 0;
    return sliderRow(entity, "fan_percentage", "风速", 0, 100, 1, value, "%", `${value}%`);
  }

  function coverActions(entity) {
    const actions = [];
    if (hasCap(entity, "open")) actions.push(actionButton("打开", entity.domain === "valve" ? "valve-open" : "cover-open", entity));
    if (hasCap(entity, "stop")) actions.push(actionButton("停止", entity.domain === "valve" ? "valve-stop" : "cover-stop", entity));
    if (hasCap(entity, "close")) actions.push(actionButton("关闭", entity.domain === "valve" ? "valve-close" : "cover-close", entity));
    return `<div class="action-row">${actions.join("")}</div>`;
  }

  function coverBody(entity) {
    const attrs = entity.attributes || {};
    let html = coverActions(entity);
    if (hasCap(entity, "set_position")) {
      const position = Number(attrs.current_position ?? attrs.current_valve_position);
      const value = Number.isFinite(position) ? position : 0;
      html += sliderRow(
        entity,
        entity.domain === "valve" ? "valve_position" : "cover_position",
        "开合",
        0,
        100,
        1,
        value,
        "%",
        `${value}%`
      );
    }
    return html;
  }

  function lockBody(entity) {
    const buttons = [];
    if (hasCap(entity, "unlock")) buttons.push(actionButton("解锁", "unlock", entity));
    if (hasCap(entity, "lock")) buttons.push(actionButton("锁定", "lock", entity));
    return buttons.length ? `<div class="action-row">${buttons.join("")}</div>` : "";
  }

  function mediaBody(entity) {
    const attrs = entity.attributes || {};
    const buttons = [];
    if (hasCap(entity, "play_pause")) {
      const playing = String(entity.state).toLowerCase() === "playing";
      buttons.push(actionButton(playing ? "暂停" : "播放", "media-play-pause", entity));
    }
    if (hasCap(entity, "mute")) {
      const muted = Boolean(attrs.is_volume_muted);
      buttons.push(actionButton(muted ? "取消静音" : "静音", "media-mute", entity, muted ? "is-selected" : ""));
    }
    let html = buttons.length ? `<div class="action-row">${buttons.join("")}</div>` : "";
    if (hasCap(entity, "set_volume")) {
      const level = Number(attrs.volume_level);
      const volume = Number.isFinite(level) ? Math.round(level * 100) : 0;
      html += sliderRow(entity, "volume", "音量", 0, 100, 1, volume, "%", `${volume}%`);
    }
    if (hasCap(entity, "select_source") && Array.isArray(attrs.source_list) && attrs.source_list.length) {
      html += selectRow(entity, "media-source", "信号源", attrs.source_list, attrs.source, "select_source");
    }
    return html;
  }

  function vacuumBody(entity) {
    const buttons = [];
    if (hasCap(entity, "start")) buttons.push(actionButton("开始", "vacuum-start", entity));
    if (hasCap(entity, "pause")) buttons.push(actionButton("暂停", "vacuum-pause", entity));
    if (hasCap(entity, "return_home")) buttons.push(actionButton("回充", "vacuum-return", entity));
    if (hasCap(entity, "stop")) buttons.push(actionButton("停止", "vacuum-stop", entity));
    return buttons.length ? `<div class="action-row">${buttons.join("")}</div>` : "";
  }

  function humidifierBody(entity) {
    const attrs = entity.attributes || {};
    let html = "";
    if (hasCap(entity, "set_humidity")) {
      const target = Number(attrs.target_humidity);
      const min = Number(attrs.min_humidity);
      const max = Number(attrs.max_humidity);
      const low = Number.isFinite(min) ? min : 0;
      const high = Number.isFinite(max) ? max : 100;
      const value = Number.isFinite(target) ? target : low;
      html += sliderRow(entity, "humidity", "湿度", low, high, 1, value, "%", `${value}%`);
    }
    if (hasCap(entity, "set_mode")) {
      const modes = attrs.modes || attrs.available_modes;
      if (Array.isArray(modes) && modes.length) {
        html += selectRow(entity, "humidifier-mode", "模式", modes, attrs.mode, "set_mode");
      }
    }
    return html;
  }

  function waterHeaterBody(entity) {
    const attrs = entity.attributes || {};
    let html = "";
    if (hasCap(entity, "set_temperature")) html += temperatureRow(entity);
    if (hasCap(entity, "set_operation_mode")) {
      const modes = attrs.operation_list || attrs.operation_modes;
      if (Array.isArray(modes) && modes.length) {
        html += selectRow(entity, "operation-mode", "模式", modes, attrs.operation_mode, "set_operation_mode");
      }
    }
    return html;
  }

  function renderControlCard(entity) {
    const kind = kindFor(entity);
    const on = entityActive(entity);
    const unavailable = entityUnavailable(entity);
    let body = "";
    if (entity.domain === "climate") {
      body = `${temperatureRow(entity)}${climateModeButtons(entity)}${climateFanRow(entity)}${extraClimateControls(entity)}`;
    } else if (entity.domain === "light") {
      body = lightBody(entity);
    } else if (entity.domain === "fan") {
      body = fanBody(entity);
    } else if (entity.domain === "cover" || entity.domain === "valve") {
      body = coverBody(entity);
    } else if (entity.domain === "lock") {
      body = lockBody(entity);
    } else if (entity.domain === "media_player") {
      body = mediaBody(entity);
    } else if (entity.domain === "vacuum") {
      body = vacuumBody(entity);
    } else if (entity.domain === "humidifier") {
      body = humidifierBody(entity);
    } else if (entity.domain === "water_heater") {
      body = waterHeaterBody(entity);
    }
    return `
      <article class="device-card ${kind} ${on ? "is-on" : ""} ${unavailable ? "is-unavailable" : ""}"
        data-device-card="${esc(entity.entity_id)}">
        <div class="device-head">
          <span class="device-icon">${entityIconSvg(entity)}</span>
          <div class="device-copy">
            <div class="device-name" title="${esc(entity.name)}">${esc(entity.name)}</div>
            <div class="device-status">${esc(controlStatus(entity))}</div>
          </div>
          ${showSwitch(entity) ? renderSwitch(entity) : ""}
        </div>
        ${body}
      </article>
    `;
  }

  function renderSensorTile(entity) {
    const attrs = entity.attributes || {};
    const active = entityActive(entity);
    return `
      <article class="sensor-tile ${active ? "is-active" : ""} ${entityUnavailable(entity) ? "is-unavailable" : ""}"
        data-device-card="${esc(entity.entity_id)}">
        <span class="sensor-icon">${entityIconSvg(entity)}</span>
        <span class="sensor-copy">
          <span class="sensor-name" title="${esc(entity.name)}">${esc(entity.name)}</span>
          <span class="sensor-value">${esc(displayState(entity))}</span>
        </span>
      </article>
    `;
  }

  function renderRoomContent(room) {
    if (!room || (!room.controls.length && !room.sensors.length)) {
      return `<div class="room-empty">这个房间还没有设备或传感器。可在“管理面板”中把设备分配到该区域。</div>`;
    }
    let html = "";
    if (room.controls.length) {
      html += `<div class="control-list">${room.controls.map(renderControlCard).join("")}</div>`;
    }
    if (room.sensors.length) {
      html += `<div class="sensor-section">
        <div class="sensor-heading">传感器</div>
        <div class="sensor-grid">${room.sensors.map(renderSensorTile).join("")}</div>
      </div>`;
    }
    return html;
  }

  function groupByDomain(entities) {
    const groups = new Map();
    for (const entity of entities) {
      if (!groups.has(entity.domain)) groups.set(entity.domain, []);
      groups.get(entity.domain).push(entity);
    }
    return groups;
  }

  function canTurnOff(entity) {
    if (!entity || controlDisabled(entity)) return false;
    if (hasCap(entity, "turn_off")) return true;
    if (entity.domain === "climate" && hasCap(entity, "set_hvac_mode")) {
      const modes = (entity.attributes || {}).hvac_modes;
      return Array.isArray(modes) && modes.includes("off");
    }
    return false;
  }

  async function turnOffEntities(entities) {
    const targets = entities.filter(canTurnOff);
    if (!targets.length) {
      return { count: 0, failures: 0, message: "没有可关闭的设备" };
    }
    const direct = targets.filter((entity) => hasCap(entity, "turn_off"));
    const climateFallback = targets.filter((entity) =>
      !hasCap(entity, "turn_off") && entity.domain === "climate"
    );
    const tasks = [];
    for (const [domain, group] of groupByDomain(direct).entries()) {
      tasks.push({
        count: group.length,
        promise: callService(domain, "turn_off", {
          entity_id: group.map((entity) => entity.entity_id)
        })
      });
    }
    if (climateFallback.length) {
      tasks.push({
        count: climateFallback.length,
        promise: callService("climate", "set_hvac_mode", {
          entity_id: climateFallback.map((entity) => entity.entity_id),
          hvac_mode: "off"
        })
      });
    }
    const results = await Promise.allSettled(tasks.map((task) => task.promise));
    let count = 0;
    let failed = 0;
    results.forEach((result, index) => {
      if (result.status === "fulfilled") count += tasks[index].count;
      else failed += tasks[index].count;
    });
    return {
      count,
      failures: failed,
      message: failed
        ? `已关闭 ${count} 个设备，${failed} 个设备操作失败`
        : `已关闭 ${count} 个设备`
    };
  }

  function scheduleRefresh(delay = 350) {
    window.setTimeout(() => refresh(false, "action"), delay);
  }

  function checkEntityControl(entity) {
    if (!entity) {
      showToast("找不到这个设备", "error");
      return false;
    }
    if (!state.settings || !state.settings.allow_control) {
      showToast("当前为只读模式，控制操作已关闭", "error");
      return false;
    }
    if (!domainAllowed(entity.domain)) {
      showToast(`当前配置不允许控制 ${entity.domain} 设备`, "error");
      return false;
    }
    if (entityUnavailable(entity)) {
      showToast("设备当前不可用", "error");
      return false;
    }
    return true;
  }

  async function changeTemperature(entity, direction) {
    const attrs = entity.attributes || {};
    const unit = attrs.temperature_unit || entity.unit || "°C";
    const step = Number(attrs.target_temp_step) || 1;
    const min = Number(attrs.min_temp);
    const max = Number(attrs.max_temp);
    const current = Number(attrs.temperature);
    const fallback = Number(attrs.current_temperature);
    let target = Number.isFinite(current) ? current : (Number.isFinite(fallback) ? fallback : 24);
    target += direction * step;
    if (Number.isFinite(min)) target = Math.max(min, target);
    if (Number.isFinite(max)) target = Math.min(max, target);
    await callService(entity.domain, "set_temperature", {
      entity_id: entity.entity_id,
      temperature: Number(target.toFixed(1))
    });
  }

  async function runAction(entity, action, value) {
    if (!entity) return false;
    const domain = entity.domain;
    const attrs = entity.attributes || {};
    const data = { entity_id: entity.entity_id };

    switch (action) {
      case "toggle": {
        const on = entityIsOn(entity);
        await callService(domain, on ? "turn_off" : "turn_on", data);
        return true;
      }
      case "temp-minus":
        await changeTemperature(entity, -1);
        return true;
      case "temp-plus":
        await changeTemperature(entity, 1);
        return true;
      case "hvac-mode":
        await callService("climate", "set_hvac_mode", { ...data, hvac_mode: value });
        return true;
      case "fan-mode":
        await callService("climate", "set_fan_mode", { ...data, fan_mode: value });
        return true;
      case "preset-mode":
        await callService("climate", "set_preset_mode", { ...data, preset_mode: value });
        return true;
      case "swing-mode":
        await callService("climate", "set_swing_mode", { ...data, swing_mode: value });
        return true;
      case "brightness": {
        const percentage = Number(value);
        if (!Number.isFinite(percentage)) return false;
        await callService("light", "turn_on", { ...data, brightness_pct: percentage });
        return true;
      }
      case "color_temp": {
        const kelvin = Number(value);
        if (!Number.isFinite(kelvin)) return false;
        await callService("light", "turn_on", { ...data, color_temp_kelvin: Math.round(kelvin) });
        return true;
      }
      case "fan_percentage":
        await callService("fan", "set_percentage", { ...data, percentage: Number(value) });
        return true;
      case "cover-open":
        await callService("cover", "open_cover", data);
        return true;
      case "cover-close":
        await callService("cover", "close_cover", data);
        return true;
      case "cover-stop":
        await callService("cover", "stop_cover", data);
        return true;
      case "cover_position":
        await callService("cover", "set_cover_position", { ...data, position: Number(value) });
        return true;
      case "valve-open":
        await callService("valve", "open_valve", data);
        return true;
      case "valve-close":
        await callService("valve", "close_valve", data);
        return true;
      case "valve-stop":
        await callService("valve", "stop_valve", data);
        return true;
      case "valve_position":
        await callService("valve", "set_valve_position", { ...data, position: Number(value) });
        return true;
      case "lock":
        await callService("lock", "lock", data);
        return true;
      case "unlock":
        await callService("lock", "unlock", data);
        return true;
      case "media-play-pause":
        await callService("media_player", "media_play_pause", data);
        return true;
      case "media-mute":
        await callService("media_player", "volume_mute", {
          ...data,
          is_volume_muted: !Boolean(attrs.is_volume_muted)
        });
        return true;
      case "volume":
        await callService("media_player", "volume_set", { ...data, volume_level: Number(value) / 100 });
        return true;
      case "media-source":
        await callService("media_player", "select_source", { ...data, source: value });
        return true;
      case "vacuum-start":
        await callService("vacuum", "start", data);
        return true;
      case "vacuum-pause":
        await callService("vacuum", "pause", data);
        return true;
      case "vacuum-return":
        await callService("vacuum", "return_to_base", data);
        return true;
      case "vacuum-stop":
        await callService("vacuum", "stop", data);
        return true;
      case "humidity":
        await callService("humidifier", "set_humidity", { ...data, humidity: Number(value) });
        return true;
      case "humidifier-mode":
        await callService("humidifier", "set_mode", { ...data, mode: value });
        return true;
      case "operation-mode":
        await callService("water_heater", "set_operation_mode", { ...data, operation_mode: value });
        return true;
      default:
        return false;
    }
  }

  async function activateScene(entity) {
    if (!entity) return false;
    if (!checkEntityControl(entity)) return false;
    const service = entity.domain === "script" ? "turn_on" : "turn_on";
    await callService(entity.domain, service, { entity_id: entity.entity_id });
    return true;
  }

  function applySliderLabel(input) {
    const min = Number(input.min);
    const max = Number(input.max);
    const value = Number(input.value);
    const percent = max === min ? 0 : ((value - min) / (max - min)) * 100;
    input.style.setProperty("--value", `${Math.max(0, Math.min(100, percent))}%`);
    const row = input.closest(".slider-row");
    const label = row && row.querySelector(".slider-value");
    if (label) {
      const unit = input.dataset.kwUnit || "";
      label.textContent = unit === "K"
        ? `${Math.round(value)}K`
        : `${formatNumber(value)}${unit}`;
    }
  }

  async function handleClick(event) {
    const trigger = event.target.closest && event.target.closest("[data-kw-action]");
    if (!trigger || trigger.disabled) return;
    const action = trigger.dataset.kwAction;
    const entityId = trigger.dataset.entityId;
    const roomId = trigger.dataset.roomId;
    const value = trigger.dataset.value;

    if (!action) return;

    if (action === "all-off") {
      try {
        const result = await turnOffEntities(state.home ? state.home.allOffControls : []);
        showToast(result.message, result.failures ? "error" : "success");
        scheduleRefresh();
      } catch (error) {
        showToast(`操作失败：${error.message || error}`, "error");
      }
      return;
    }

    if (action === "room-all-off") {
      try {
        const room = state.home && state.home.roomById.get(roomId);
        const result = await turnOffEntities(room ? room.controls : []);
        showToast(result.message, result.failures ? "error" : "success");
        scheduleRefresh();
      } catch (error) {
        showToast(`操作失败：${error.message || error}`, "error");
      }
      return;
    }

    if (action === "activate-scene") {
      const entity = getEntity(entityId);
      if (!entity) {
        showToast("找不到这个场景", "error");
        return;
      }
      if (!checkEntityControl(entity)) return;
      try {
        await activateScene(entity);
        showToast(`已触发：${entity.name}`, "success");
        scheduleRefresh();
      } catch (error) {
        showToast(`操作失败：${error.message || error}`, "error");
      }
      return;
    }

    const entity = getEntity(entityId);
    if (!entity) {
      showToast("找不到这个设备", "error");
      return;
    }
    if (!checkEntityControl(entity)) return;
    try {
      await runAction(entity, action, value);
      scheduleRefresh();
    } catch (error) {
      showToast(`操作失败：${error.message || error}`, "error");
    }
  }

  async function handleSliderChange(event) {
    const input = event.target;
    if (!input || !input.matches || !input.matches("input[data-kw-slider]")) return;
    const entity = getEntity(input.dataset.entityId);
    if (!entity) return;
    if (!checkEntityControl(entity)) return;
    const action = input.dataset.kwSlider;
    try {
      await runAction(entity, action, input.value);
      scheduleRefresh();
    } catch (error) {
      showToast(`操作失败：${error.message || error}`, "error");
    }
  }

  async function handleSelectChange(event) {
    const select = event.target;
    if (!select || !select.matches || !select.matches("select[data-kw-select]")) return;
    const entity = getEntity(select.dataset.entityId);
    if (!entity) return;
    if (!checkEntityControl(entity)) return;
    const action = select.dataset.kwSelect;
    try {
      await runAction(entity, action, select.value);
      scheduleRefresh();
    } catch (error) {
      showToast(`操作失败：${error.message || error}`, "error");
    }
  }

  function bindControls() {
    if (controlsBound) return;
    controlsBound = true;
    document.addEventListener("click", handleClick);
    document.addEventListener("input", (event) => {
      const input = event.target;
      if (input && input.matches && input.matches("input[data-kw-slider]")) {
        applySliderLabel(input);
      }
    });
    document.addEventListener("change", (event) => {
      const target = event.target;
      if (!target || !target.matches) return;
      if (target.matches("input[data-kw-slider]")) handleSliderChange(event);
      else if (target.matches("select[data-kw-select]")) handleSelectChange(event);
    });
  }

  function updateFullscreenControls() {
    const active = Boolean(document.fullscreenElement);
    const label = active ? "退出全屏" : "全屏";
    document.querySelectorAll("[data-fullscreen]").forEach((button) => {
      const icon = button.querySelector(".inline-icon, [data-icon]");
      if (icon) icon.innerHTML = iconSvg(active ? "compress" : "expand");
      button.setAttribute("aria-label", label);
      button.setAttribute("title", label);
    });
  }

  async function toggleFullscreen() {
    if (document.fullscreenElement) {
      try {
        await document.exitFullscreen();
      } catch (error) {
        showToast("退出全屏失败", "error");
      }
      return;
    }
    const root = document.documentElement;
    try {
      if (root.requestFullscreen) {
        await root.requestFullscreen();
        return;
      }
      throw new Error("unsupported");
    } catch (error) {
      // Home Assistant may embed the panel in an iframe without the
      // allowfullscreen policy. The independent tab has no HA chrome and is
      // the most reliable fallback; a second click there enters true
      // browser fullscreen.
      if (window.top !== window.self) {
        const opened = window.open(window.location.href, "_blank");
        if (opened) {
          try { opened.opener = null; } catch (ignored) { /* noop */ }
          showToast("已在新窗口打开 KinWeave 面板", "success");
        } else {
          showToast("浏览器阻止了新窗口，请允许弹窗后再试", "error");
        }
      } else {
        showToast("当前浏览器不支持全屏，请使用 F11 或浏览器全屏菜单", "info");
      }
    }
  }

  function bindFullscreenControls() {
    if (fullscreenBound) return;
    fullscreenBound = true;
    document.querySelectorAll("[data-fullscreen]").forEach((button) => {
      button.addEventListener("click", toggleFullscreen);
    });
    document.addEventListener("fullscreenchange", updateFullscreenControls);
    document.addEventListener("webkitfullscreenchange", updateFullscreenControls);
    updateFullscreenControls();
  }

  function formatClock(timeZone, date = new Date()) {
    try {
      return new Intl.DateTimeFormat("zh-CN", {
        hour: "2-digit", minute: "2-digit", hour12: false, timeZone
      }).format(date);
    } catch {
      return date.toLocaleTimeString("zh-CN", { hour: "2-digit", minute: "2-digit", hour12: false });
    }
  }

  function formatDate(timeZone, date = new Date()) {
    try {
      const day = new Intl.DateTimeFormat("zh-CN", {
        month: "2-digit", day: "2-digit", timeZone
      }).format(date);
      const weekday = new Intl.DateTimeFormat("zh-CN", {
        weekday: "short", timeZone
      }).format(date);
      return `${day} ${weekday}`;
    } catch {
      return date.toLocaleDateString("zh-CN");
    }
  }

  async function init() {
    bindControls();
    bindFullscreenControls();
    try {
      state.settings = await api("/v1/settings");
    } catch (error) {
      state.settings = { allow_control: false, allowed_domains: ["*"], title: "KinWeave Home" };
      showToast(`无法读取面板设置：${error.message || error}`, "error");
    }
    await refresh(true, "init");
    startPolling();
  }

  window.KWHome = {
    init,
    subscribe,
    refresh: () => refresh(true, "manual"),
    setToastHandler(handler) { toastHandler = handler; },
    getHome() { return state.home; },
    getSettings() { return state.settings; },
    getEntity,
    iconSvg,
    hydrateIcons,
    escapeHtml: esc,
    formatNumber,
    formatTemp,
    formatPower,
    formatClock,
    formatDate,
    controlDisabled,
    domainAllowed,
    entityUnavailable,
    entityAvailable,
    entityIsOn,
    entityActive,
    hasCap,
    entityIconSvg,
    markerState,
    markerAccent,
    kindFor,
    displayState,
    mapPercent,
    renderControlCard,
    renderSensorTile,
    renderRoomContent
  };
})();
