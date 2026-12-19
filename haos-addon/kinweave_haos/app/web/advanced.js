/* KinWeave Home panel: vanilla JS so the add-on needs no frontend build step. */

const state = {
  settings: null,
  model: null,
  entityMap: new Map(),
  modelSignature: "",
  services: null,
  servicesLoaded: false,
  servicesError: "",
  servicesPromise: null,
  tab: "rooms",
  search: "",
  area: "",
  domain: "",
  revealToken: false,
  showAdvanced: localStorage.getItem("kw-show-advanced") === "1",
  autoRefresh: localStorage.getItem("kw-auto-refresh") !== "0",
  service: {
    domain: "",
    service: "",
    entityId: "",
    data: "{}",
    returnResponse: false,
    result: null,
    error: "",
  },
  connected: false,
  loading: false,
};

const DOMAIN_LABELS = {
  light: "灯光",
  switch: "开关",
  sensor: "传感器",
  binary_sensor: "二元传感器",
  climate: "空调/温控",
  cover: "窗帘/门",
  fan: "风扇",
  lock: "门锁",
  media_player: "媒体播放器",
  camera: "摄像头",
  vacuum: "扫地机",
  humidifier: "加湿器",
  water_heater: "热水器",
  automation: "自动化",
  scene: "场景",
  script: "脚本",
  button: "按钮",
  input_button: "输入按钮",
  input_boolean: "输入开关",
  input_select: "输入选择",
  input_number: "输入数值",
  input_text: "输入文本",
  select: "选择",
  number: "数值",
  text: "文本",
  person: "成员",
  device_tracker: "位置",
  siren: "警报器",
  alarm_control_panel: "安防",
  valve: "阀门",
  update: "更新",
  weather: "天气",
  sun: "太阳",
};

const DOMAIN_ICONS = {
  light: "💡",
  switch: "🔌",
  sensor: "📊",
  binary_sensor: "🔔",
  climate: "🌡️",
  cover: "🪟",
  fan: "🌀",
  lock: "🔐",
  media_player: "📺",
  camera: "📷",
  vacuum: "🤖",
  humidifier: "💧",
  water_heater: "♨️",
  automation: "⚙️",
  scene: "🎬",
  script: "📜",
  button: "🔘",
  input_button: "🔘",
  input_boolean: "🔘",
  input_select: "📋",
  input_number: "🔢",
  input_text: "✏️",
  select: "📋",
  number: "🔢",
  text: "✏️",
  person: "👤",
  device_tracker: "📍",
  siren: "🚨",
  alarm_control_panel: "🛡️",
  valve: "🚰",
  update: "🔄",
  weather: "⛅",
  sun: "☀️",
};

const DEVICE_CLASS_ICONS = {
  temperature: "🌡️",
  humidity: "💧",
  battery: "🔋",
  power: "⚡",
  energy: "⚡",
  illuminance: "☀️",
  door: "🚪",
  window: "🪟",
  motion: "🏃",
  occupancy: "🙋",
  smoke: "🔥",
  moisture: "💦",
  co2: "🫧",
  pm25: "🌫️",
  pressure: "🎈",
  voltage: "⚡",
  current: "⚡",
  signal_strength: "📶",
};

const BINARY_SENSOR_TEXT = {
  door: ["打开", "关闭"],
  window: ["打开", "关闭"],
  garage_door: ["打开", "关闭"],
  opening: ["打开", "关闭"],
  motion: ["有活动", "无活动"],
  occupancy: ["有人", "无人"],
  presence: ["在家", "离家"],
  smoke: ["检测到烟雾", "正常"],
  gas: ["检测到燃气", "正常"],
  moisture: ["检测到漏水", "干燥"],
  connectivity: ["在线", "离线"],
  battery: ["电量低", "正常"],
  problem: ["异常", "正常"],
  safety: ["不安全", "安全"],
  tamper: ["被打开", "正常"],
};

const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => Array.from(document.querySelectorAll(selector));

const esc = (value) =>
  String(value ?? "").replace(
    /[&<>"']/g,
    (char) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        char
      ],
  );

function findEntity(entityId) {
  return state.entityMap.get(entityId) || null;
}

function hasCap(entity, capability) {
  return (entity.capabilities || []).includes(capability);
}

function entityUnavailable(entity) {
  return (
    !entity.state_exists ||
    String(entity.state ?? "").toLowerCase() === "unavailable"
  );
}

function controlDisabled(entity) {
  return !state.settings?.allow_control || entityUnavailable(entity);
}

function domainLabel(domain) {
  const label = DOMAIN_LABELS[domain];
  return label ? `${label} (${domain})` : domain;
}

function iconFor(entity) {
  const attrs = entity.attributes || {};
  return (
    DEVICE_CLASS_ICONS[attrs.device_class] ||
    DOMAIN_ICONS[entity.domain] ||
    "🧩"
  );
}

function formatNumber(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  const rounded = Math.round(number * 10) / 10;
  return Number.isInteger(rounded) ? String(rounded) : rounded.toFixed(1);
}

function binarySensorText(entity) {
  const deviceClass = (entity.attributes || {}).device_class;
  const pair = BINARY_SENSOR_TEXT[deviceClass];
  const on = String(entity.state).toLowerCase() === "on";
  if (pair) return on ? pair[0] : pair[1];
  return on ? "开启" : "关闭";
}

function displayState(entity) {
  const domain = entity.domain;
  const raw = entity.state;
  const attrs = entity.attributes || {};
  if (!entity.state_exists || raw === null || raw === undefined) return "无状态";
  const value = String(raw).toLowerCase();
  if (value === "unavailable") return "不可用";
  if (value === "unknown") return "未知";
  const unit = entity.unit ? ` ${entity.unit}` : "";

  if (domain === "light") {
    if (value === "on") {
      const brightness = Number(attrs.brightness);
      if (Number.isFinite(brightness)) {
        return `已开启 · ${Math.round((brightness / 255) * 100)}%`;
      }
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
  if (domain === "automation") {
    return value === "on" ? "已启用" : "已停用";
  }
  if (domain === "script") {
    return value === "off" ? "空闲" : "运行中";
  }
  if (domain === "cover") {
    const labels = {
      open: "打开",
      closed: "关闭",
      opening: "正在打开",
      closing: "正在关闭",
      partially_open: "部分打开",
    };
    const position = Number(attrs.current_position);
    const positionText = Number.isFinite(position) ? ` · ${position}%` : "";
    return `${labels[value] || raw}${positionText}`;
  }
  if (domain === "valve") {
    const labels = {
      open: "打开",
      closed: "关闭",
      opening: "正在打开",
      closing: "正在关闭",
    };
    return labels[value] || raw;
  }
  if (domain === "lock") {
    const labels = {
      locked: "已锁定",
      unlocked: "已解锁",
      jammed: "卡住",
      opening: "正在打开",
      open: "已打开",
    };
    return labels[value] || raw;
  }
  if (domain === "climate") {
    const temperatureUnit =
      attrs.temperature_unit || entity.unit || attrs.unit_of_measurement || "°C";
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
      off: "已关闭",
      idle: "空闲",
      playing: "正在播放",
      paused: "已暂停",
      buffering: "缓冲中",
      standby: "待机",
      on: "已开启",
    };
    return labels[value] || raw;
  }
  if (domain === "vacuum") {
    const labels = {
      cleaning: "清扫中",
      docked: "已回充",
      returning: "正在回充",
      idle: "空闲",
      paused: "已暂停",
      error: "故障",
    };
    return labels[value] || raw;
  }
  if (domain === "person") {
    const labels = { home: "在家", not_home: "离家" };
    return labels[value] || raw;
  }
  if (domain === "alarm_control_panel") {
    const labels = {
      disarmed: "已撤防",
      armed_home: "在家设防",
      armed_away: "离家设防",
      armed_night: "夜间设防",
      armed_vacation: "度假设防",
      triggered: "已触发",
      pending: "等待中",
      arming: "设防中",
      disarming: "撤防中",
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

function entityIsOn(entity) {
  const value = String(entity.state ?? "").toLowerCase();
  if (["off", "unavailable", "unknown", "standby"].includes(value)) return false;
  if (entity.domain === "media_player") return true;
  if (entity.domain === "climate") return value !== "off";
  return value === "on";
}

function entityActive(entity) {
  const value = String(entity.state ?? "").toLowerCase();
  if (["off", "unavailable", "unknown"].includes(value)) return false;
  if (entity.domain === "binary_sensor") return value === "on";
  if (["sensor", "number", "input_number"].includes(entity.domain)) return false;
  if (entity.domain === "lock") return value === "unlocked" || value === "open";
  if (entity.domain === "cover") return ["open", "opening"].includes(value);
  return true;
}

/* ----------------------------- UI API helpers ----------------------------- */

async function api(path, options = {}) {
  const { method = "GET", body } = options;
  const request = {
    method,
    cache: "no-store",
    headers: {},
  };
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
    const message =
      payload?.error?.message ||
      payload?.error?.code ||
      payload?.message ||
      `HTTP ${response.status}`;
    const error = new Error(message);
    error.status = response.status;
    throw error;
  }
  return payload;
}

async function ensureServices(force = false) {
  if (state.services && !force) return state.services;
  if (state.servicesPromise) return state.servicesPromise;
  state.servicesError = "";
  state.servicesPromise = (async () => {
    const result = await api(`/v1/services${force ? "?refresh=1" : ""}`);
    state.services = Array.isArray(result.services) ? result.services : [];
    state.servicesLoaded = true;
    return state.services;
  })();
  try {
    return await state.servicesPromise;
  } catch (error) {
    state.servicesError = error.message;
    throw error;
  } finally {
    state.servicesPromise = null;
  }
}

async function executeService(domain, service, data, returnResponse = false) {
  if (!state.settings?.allow_control) {
    throw new Error("当前为只读模式");
  }
  const query = returnResponse ? "?return_response=1" : "";
  return api(
    `/v1/services/${encodeURIComponent(domain)}/${encodeURIComponent(service)}${query}`,
    { method: "POST", body: data },
  );
}

async function triggerService(domain, service, data) {
  try {
    const result = await executeService(domain, service, data);
    toast("操作已发送");
    scheduleRefresh();
    return result;
  } catch (error) {
    toast(`操作失败：${error.message}`, "error");
    return null;
  }
}

function scheduleRefresh() {
  window.setTimeout(() => {
    loadModel(true, true).catch(() => {});
  }, 350);
}

/* ------------------------------- status UI -------------------------------- */

function setConnection(connected, pending = false) {
  const badge = $("#connBadge");
  if (!badge) return;
  badge.classList.remove("is-ok", "is-error", "is-pending");
  if (pending) {
    badge.classList.add("is-pending");
    badge.textContent = "连接中";
  } else if (connected) {
    badge.classList.add("is-ok");
    badge.textContent = "已连接";
  } else {
    badge.classList.add("is-error");
    badge.textContent = "连接异常";
  }
}

function showError(message) {
  const box = $("#errorBox");
  box.hidden = false;
  box.innerHTML = `<div>${esc(message)}</div>`;
}

function clearError() {
  const box = $("#errorBox");
  box.hidden = true;
  box.innerHTML = "";
}

let toastTimer = null;
function toast(message, type = "ok") {
  const element = $("#toast");
  element.hidden = false;
  element.textContent = message;
  element.classList.toggle("is-error", type === "error");
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => {
    element.hidden = true;
  }, 3200);
}

function updateHeader() {
  const title = state.settings?.title || "KinWeave Home";
  document.title = title;
  const appTitle = $("#appTitle");
  if (appTitle) appTitle.textContent = title;
  const ha = state.model?.home_assistant || {};
  const parts = [];
  if (ha.location_name) parts.push(ha.location_name);
  if (ha.version) parts.push(`Home Assistant ${ha.version}`);
  const subtitle = $("#homeSubtitle");
  if (subtitle) {
    subtitle.textContent = parts.length ? parts.join(" · ") : "读取 Home Assistant 数据中…";
  }
  const banner = $("#readonlyBanner");
  if (banner) {
    banner.hidden = !!state.settings?.allow_control;
  }
}

function updateChrome() {
  $$(".tab").forEach((button) => {
    button.classList.toggle("is-active", button.dataset.tab === state.tab);
  });
  const dataTab = ["rooms", "devices", "entities"].includes(state.tab);
  const filters = $("#filters");
  if (filters) filters.hidden = !dataTab;
}

/* ------------------------------- model load ------------------------------- */

function signatureOf(model) {
  const entities = (model.entities || []).map((entity) => [
    entity.entity_id,
    entity.state,
    entity.attributes,
    entity.capabilities,
    entity.hidden,
    entity.disabled,
    entity.available,
  ]);
  return JSON.stringify({
    entities,
    areas: model.areas,
    devices: model.devices,
    counts: model.counts,
    warnings: model.warnings,
    home_assistant: model.home_assistant,
  });
}

function isEditingMain() {
  const active = document.activeElement;
  return !!(
    active &&
    active.closest &&
    active.closest("#main") &&
    ["INPUT", "SELECT", "TEXTAREA"].includes(active.tagName)
  );
}

async function loadModel(force = false, silent = false) {
  if (state.loading) return;
  state.loading = true;
  if (!silent) setConnection(false, true);
  try {
    const model = await api(`/v1/model${force ? "?refresh=1" : ""}`);
    const signature = signatureOf(model);
    const changed = signature !== state.modelSignature;
    state.model = model;
    state.entityMap = new Map(
      (model.entities || []).map((entity) => [entity.entity_id, entity]),
    );
    state.connected = true;
    setConnection(true);
    updateHeader();
    updateFilters();
    if (!silent) clearError();
    const dataTab = ["rooms", "devices", "entities"].includes(state.tab);
    if (changed) {
      if (!silent && dataTab) {
        state.modelSignature = signature;
        render();
      } else if (silent && dataTab && !isEditingMain()) {
        state.modelSignature = signature;
        render();
      } else if (!dataTab) {
        // Do not rebuild the service/settings forms; just remember the model.
        state.modelSignature = signature;
      }
      // silent + dataTab + editing: leave the signature unchanged so the next
      // poll retries the render after the user finishes the edit.
    } else if (!silent && dataTab && !isEditingMain()) {
      render();
    }
  } catch (error) {
    state.connected = false;
    setConnection(false);
    if (!silent) {
      showError(`无法加载 Home Assistant 数据：${error.message}`);
    }
  } finally {
    state.loading = false;
  }
}

function updateFilters() {
  const model = state.model;
  if (!model) return;
  const areaSelect = $("#areaFilter");
  const domainSelect = $("#domainFilter");
  if (!areaSelect || !domainSelect) return;

  const areaOptions = (model.areas || []).map((area) => ({
    value: area.id,
    label: area.name || area.id,
  }));
  if ((model.entities || []).some((entity) => !entity.area_id)) {
    areaOptions.push({ value: "__unassigned__", label: "未分配" });
  }
  const areaSignature = JSON.stringify(areaOptions);
  if (areaSelect.dataset.signature !== areaSignature) {
    areaSelect.innerHTML =
      '<option value="">全部房间</option>' +
      areaOptions
        .map(
          (option) =>
            `<option value="${esc(option.value)}">${esc(option.label)}</option>`,
        )
        .join("");
    areaSelect.dataset.signature = areaSignature;
    if (!areaOptions.some((option) => option.value === state.area)) {
      state.area = "";
    }
  }
  areaSelect.value = state.area;

  const domains = Object.entries(model.counts?.by_domain || {}).sort((a, b) =>
    a[0].localeCompare(b[0]),
  );
  const domainSignature = JSON.stringify(domains);
  if (domainSelect.dataset.signature !== domainSignature) {
    domainSelect.innerHTML =
      '<option value="">全部类型</option>' +
      domains
        .map(
          ([domain, count]) =>
            `<option value="${esc(domain)}">${esc(domainLabel(domain))} · ${count}</option>`,
        )
        .join("");
    domainSelect.dataset.signature = domainSignature;
    if (!domains.some(([domain]) => domain === state.domain)) {
      state.domain = "";
    }
  }
  domainSelect.value = state.domain;
}

/* ------------------------------- filtering -------------------------------- */

function visibleEntities() {
  const model = state.model;
  if (!model) return [];
  const entities = model.entities || [];
  const search = state.search.trim().toLowerCase();
  return entities.filter((entity) => {
    if (!state.showAdvanced) {
      if (entity.hidden || entity.disabled) return false;
      if (["diagnostic", "config"].includes(entity.entity_category)) return false;
    }
    if (state.area) {
      if (state.area === "__unassigned__") {
        if (entity.area_id) return false;
      } else if (entity.area_id !== state.area) {
        return false;
      }
    }
    if (state.domain && entity.domain !== state.domain) return false;
    if (search) {
      const haystack = [
        entity.name,
        entity.entity_id,
        entity.device_name,
        entity.area_name,
        entity.domain,
        entity.platform,
        entity.device_class,
        entity.state,
      ]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      if (!haystack.includes(search)) return false;
    }
    return true;
  });
}

function groupByArea(entities) {
  const groups = new Map();
  for (const entity of entities) {
    const key = entity.area_id || "__unassigned__";
    if (!groups.has(key)) {
      groups.set(key, {
        id: key,
        name: entity.area_name || "未分配",
        entities: [],
      });
    }
    groups.get(key).entities.push(entity);
  }
  return Array.from(groups.values()).sort((a, b) => {
    if (a.id === "__unassigned__") return 1;
    if (b.id === "__unassigned__") return -1;
    return a.name.localeCompare(b.name, "zh-CN");
  });
}

function groupByDevice(entities) {
  const devices = new Map((state.model?.devices || []).map((device) => [device.id, device]));
  const groups = new Map();
  for (const entity of entities) {
    const key = entity.device_id || "__no_device__";
    if (!groups.has(key)) {
      const device = key === "__no_device__" ? null : devices.get(key);
      groups.set(key, {
        id: key,
        name: device?.name || entity.device_name || "其他实体",
        device,
        areaName: entity.area_name || device?.area_name || "未分配",
        entities: [],
      });
    }
    groups.get(key).entities.push(entity);
  }
  return Array.from(groups.values()).sort((a, b) =>
    a.name.localeCompare(b.name, "zh-CN"),
  );
}

/* ------------------------------- rendering -------------------------------- */

function statsHTML(entities) {
  const areas = new Set(entities.map((entity) => entity.area_id || "__unassigned__"));
  const devices = new Set(
    entities.map((entity) => entity.device_id).filter(Boolean),
  );
  const available = entities.filter((entity) => !entityUnavailable(entity)).length;
  return `<div class="stats-row">
    <div class="stat"><strong>${esc(areas.size)}</strong><span>房间</span></div>
    <div class="stat"><strong>${esc(devices.size)}</strong><span>设备</span></div>
    <div class="stat"><strong>${esc(entities.length)}</strong><span>当前实体</span></div>
    <div class="stat"><strong>${esc(available)}</strong><span>可用</span></div>
  </div>`;
}

function emptyHTML(title, hint = "") {
  return `<div class="empty-card"><strong>${esc(title)}</strong>${
    hint ? `<span>${esc(hint)}</span>` : ""
  }</div>`;
}

function deviceCardHTML(group) {
  const device = group.device;
  const meta = [];
  if (device?.manufacturer) meta.push(device.manufacturer);
  if (device?.model) meta.push(device.model);
  if (!meta.length && group.areaName) meta.push(group.areaName);
  return `<article class="device-card">
    <header class="device-head">
      <div>
        <h3 title="${esc(group.name)}">${esc(group.name)}</h3>
        <p class="device-meta">${esc(meta.join(" · ") || "Home Assistant 设备")}</p>
      </div>
      <span class="device-entity-count">${group.entities.length} 个实体</span>
    </header>
    <div class="entity-grid">${group.entities.map(entityTileHTML).join("")}</div>
  </article>`;
}

function renderRoomsHTML(entities) {
  if (!entities.length) {
    return statsHTML(entities) + emptyHTML("没有匹配的实体", "试试清空搜索或切换筛选条件。");
  }
  const areas = groupByArea(entities);
  return (
    statsHTML(entities) +
    areas
      .map((area) => {
        const devices = groupByDevice(area.entities);
        return `<section class="area-section">
          <div class="area-heading">
            <h2>${esc(area.name)}</h2>
            <span class="count">${devices.length} 个设备 · ${area.entities.length} 个实体</span>
          </div>
          <div class="device-grid">${devices.map(deviceCardHTML).join("")}</div>
        </section>`;
      })
      .join("")
  );
}

function renderDevicesHTML(entities) {
  if (!entities.length) {
    return emptyHTML("没有匹配的设备", "试试清空搜索或切换筛选条件。");
  }
  const groups = groupByDevice(entities);
  return `<div class="device-grid">${groups.map(deviceCardHTML).join("")}</div>`;
}

function renderEntitiesHTML(entities) {
  if (!entities.length) {
    return emptyHTML("没有匹配的实体", "试试清空搜索或切换筛选条件。");
  }
  return `<div class="entity-grid">${entities.map(entityTileHTML).join("")}</div>`;
}

function render() {
  const main = $("#main");
  if (!main) return;
  updateHeader();
  if (state.tab === "services") {
    renderServices(main);
    return;
  }
  if (state.tab === "settings") {
    renderSettings(main);
    return;
  }
  if (!state.model) {
    main.innerHTML = `<div class="loading-card">
      <div class="spinner" aria-hidden="true"></div>
      <div>正在加载 Home Assistant 数据…</div>
    </div>`;
    return;
  }
  const entities = visibleEntities();
  if (state.tab === "rooms") main.innerHTML = renderRoomsHTML(entities);
  else if (state.tab === "devices") main.innerHTML = renderDevicesHTML(entities);
  else main.innerHTML = renderEntitiesHTML(entities);
}

function entityTileHTML(entity) {
  const caps = entity.capabilities || [];
  const attrs = entity.attributes || {};
  const disabled = controlDisabled(entity);
  const unavailable = entityUnavailable(entity);
  const active = entityActive(entity);
  const stateText = displayState(entity);
  const showToggle = hasCap(entity, "turn_on") || hasCap(entity, "turn_off");
  const platform = entity.platform || entity.domain;
  const icon = iconFor(entity);

  let toggle = "";
  if (showToggle) {
    toggle = `<label class="switch" title="开启 / 关闭">
      <input type="checkbox" data-toggle data-entity-id="${esc(entity.entity_id)}"
        ${entityIsOn(entity) ? "checked" : ""}
        ${disabled ? "disabled" : ""}
        aria-label="切换 ${esc(entity.name)}">
      <span></span>
    </label>`;
  }

  return `<article class="entity-tile ${active ? "is-on" : ""} ${
    unavailable ? "is-unavailable" : ""
  }">
    <div class="entity-head">
      <div class="entity-icon" aria-hidden="true">${icon}</div>
      <div class="entity-title-wrap">
        <h4 class="entity-name" title="${esc(entity.name)}">${esc(entity.name)}</h4>
        <p class="entity-id" title="${esc(entity.entity_id)}">${esc(entity.entity_id)}</p>
      </div>
      ${toggle}
    </div>
    <div class="entity-state">${esc(stateText)}</div>
    ${renderEntityControls(entity, caps, attrs, disabled)}
    <div class="entity-footer">
      <span class="tiny">${esc(platform)}</span>
      <button class="tile-link" type="button" data-action="services-for"
        data-entity-id="${esc(entity.entity_id)}">服务</button>
    </div>
  </article>`;
}

function disabledAttr(entity) {
  return controlDisabled(entity) ? " disabled" : "";
}

function actionButton(entity, action, label, capsNeeded = []) {
  if (!capsNeeded.every((capability) => hasCap(entity, capability))) return "";
  return `<button class="button small" type="button" data-action="${esc(action)}"
    data-entity-id="${esc(entity.entity_id)}"${disabledAttr(entity)}>${esc(label)}</button>`;
}

function sliderRow(entity, kind, label, value) {
  const clamped = Math.max(0, Math.min(100, Math.round(Number(value) || 0)));
  return `<div class="slider-row">
    <label>${esc(label)}</label>
    <input class="range" type="range" min="0" max="100" step="1"
      value="${clamped}" data-slider="${esc(kind)}"
      data-entity-id="${esc(entity.entity_id)}"${disabledAttr(entity)}
      aria-label="${esc(label)}">
    <span class="value-pill">${clamped}%</span>
  </div>`;
}

function selectRow(entity, label, options, current, service, field) {
  if (!Array.isArray(options) || !options.length) return "";
  const optionHTML = options
    .map(
      (option) =>
        `<option value="${esc(option)}" ${
          String(option) === String(current) ? "selected" : ""
        }>${esc(option)}</option>`,
    )
    .join("");
  return `<div class="slider-row">
    <label>${esc(label)}</label>
    <select class="select wide-select" data-entity-id="${esc(entity.entity_id)}"
      data-call-domain="${esc(entity.domain)}" data-call-service="${esc(service)}"
      data-call-field="${esc(field)}"${disabledAttr(entity)}
      aria-label="${esc(label)}">${optionHTML}</select>
  </div>`;
}

function numberRow(entity, label, attrs) {
  const stateValue = entity.state ?? "";
  return `<div class="slider-row">
    <label>${esc(label)}</label>
    <input class="number-input" type="number" value="${esc(stateValue)}"
      ${attrs.min != null ? `min="${esc(attrs.min)}"` : ""}
      ${attrs.max != null ? `max="${esc(attrs.max)}"` : ""}
      ${attrs.step != null ? `step="${esc(attrs.step)}"` : ""}
      data-number data-entity-id="${esc(entity.entity_id)}"
      data-call-domain="${esc(entity.domain)}" data-call-service="set_value"
      data-call-field="value"${disabledAttr(entity)}
      aria-label="${esc(label)}">
  </div>`;
}

function textRow(entity, label) {
  return `<div class="slider-row">
    <label>${esc(label)}</label>
    <input class="input" type="text" value="${esc(entity.state ?? "")}"
      data-text-input data-entity-id="${esc(entity.entity_id)}"
      data-call-domain="${esc(entity.domain)}" data-call-service="set_value"
      data-call-field="value"${disabledAttr(entity)}
      aria-label="${esc(label)}">
  </div>`;
}

function temperatureControl(entity) {
  const attrs = entity.attributes || {};
  const target = Number(attrs.temperature);
  if (!Number.isFinite(target)) return "";
  const unit = attrs.temperature_unit || entity.unit || attrs.unit_of_measurement || "°C";
  const label = entity.domain === "water_heater" ? "目标水温" : "目标温度";
  return `<div class="controls-row">
    <div class="temp-control">
      <button class="button small" type="button" data-action="temp_down"
        data-entity-id="${esc(entity.entity_id)}"${disabledAttr(entity)}
        aria-label="降低${label}">−</button>
      <span class="temp-value">${esc(formatNumber(target))}${esc(unit)}</span>
      <button class="button small" type="button" data-action="temp_up"
        data-entity-id="${esc(entity.entity_id)}"${disabledAttr(entity)}
        aria-label="提高${label}">+</button>
    </div>
    <span class="entity-state">${esc(label)}</span>
  </div>`;
}

function renderEntityControls(entity, caps, attrs, disabled) {
  const controls = [];
  const domain = entity.domain;

  if (domain === "light") {
    if (caps.includes("set_brightness")) {
      const brightness = Number.isFinite(Number(attrs.brightness))
        ? Math.round((Number(attrs.brightness) / 255) * 100)
        : 0;
      controls.push(sliderRow(entity, "brightness", "亮度", brightness));
    }
  }

  if (domain === "fan" && caps.includes("set_percentage")) {
    controls.push(sliderRow(entity, "percentage", "风速", attrs.percentage ?? 0));
  }

  if (domain === "cover" || domain === "valve") {
    if (caps.includes("open") || caps.includes("close") || caps.includes("stop")) {
      controls.push(`<div class="controls-row">
        ${actionButton(entity, "open", "打开", ["open"])}
        ${actionButton(entity, "stop", "停止", ["stop"])}
        ${actionButton(entity, "close", "关闭", ["close"])}
      </div>`);
    }
    if (caps.includes("set_position")) {
      const position =
        attrs.current_position ?? attrs.current_valve_position ?? 0;
      controls.push(
        sliderRow(
          entity,
          domain === "valve" ? "valve_position" : "position",
          "位置",
          position,
        ),
      );
    }
  }

  if (domain === "lock") {
    if (caps.includes("lock") || caps.includes("unlock")) {
      controls.push(`<div class="controls-row">
        ${actionButton(entity, "lock", "锁定", ["lock"])}
        ${actionButton(entity, "unlock", "解锁", ["unlock"])}
        ${actionButton(entity, "open", "打开", ["open"])}
      </div>`);
    }
  }

  if (domain === "climate") {
    if (caps.includes("set_temperature")) controls.push(temperatureControl(entity));
    if (caps.includes("set_hvac_mode")) {
      controls.push(
        selectRow(
          entity,
          "模式",
          attrs.hvac_modes,
          entity.state,
          "set_hvac_mode",
          "hvac_mode",
        ),
      );
    }
    if (caps.includes("set_fan_mode")) {
      controls.push(
        selectRow(
          entity,
          "风速",
          attrs.fan_modes,
          attrs.fan_mode,
          "set_fan_mode",
          "fan_mode",
        ),
      );
    }
    if (caps.includes("set_preset_mode")) {
      controls.push(
        selectRow(
          entity,
          "预设",
          attrs.preset_modes,
          attrs.preset_mode,
          "set_preset_mode",
          "preset_mode",
        ),
      );
    }
    if (caps.includes("set_swing_mode")) {
      controls.push(
        selectRow(
          entity,
          "摆风",
          attrs.swing_modes,
          attrs.swing_mode,
          "set_swing_mode",
          "swing_mode",
        ),
      );
    }
  }

  if (domain === "water_heater") {
    if (caps.includes("set_temperature")) controls.push(temperatureControl(entity));
    if (caps.includes("set_operation_mode")) {
      controls.push(
        selectRow(
          entity,
          "模式",
          attrs.operation_list || attrs.operation_modes,
          attrs.operation_mode || entity.state,
          "set_operation_mode",
          "operation_mode",
        ),
      );
    }
  }

  if (domain === "media_player") {
    if (caps.includes("play_pause")) {
      const label =
        String(entity.state) === "playing" ? "暂停" : "播放";
      controls.push(
        `<div class="controls-row">${actionButton(entity, "play_pause", label, ["play_pause"])}</div>`,
      );
    }
    if (caps.includes("set_volume")) {
      const volume = Number.isFinite(Number(attrs.volume_level))
        ? Math.round(Number(attrs.volume_level) * 100)
        : 0;
      controls.push(sliderRow(entity, "volume", "音量", volume));
    }
    if (caps.includes("select_source")) {
      controls.push(
        selectRow(
          entity,
          "音源",
          attrs.source_list,
          attrs.source,
          "select_source",
          "source",
        ),
      );
    }
  }

  if (domain === "select" || domain === "input_select") {
    if (caps.includes("select_option")) {
      controls.push(
        selectRow(
          entity,
          "选项",
          attrs.options,
          entity.state,
          domain === "input_select" ? "select_option" : "select",
          "option",
        ),
      );
    }
  }

  if (domain === "number" || domain === "input_number") {
    if (caps.includes("set_value")) controls.push(numberRow(entity, "数值", attrs));
  }

  if (domain === "text" || domain === "input_text") {
    if (caps.includes("set_value")) controls.push(textRow(entity, "内容"));
  }

  if (domain === "button" || domain === "input_button") {
    if (caps.includes("press")) {
      controls.push(
        `<div class="controls-row">${actionButton(entity, "press", "按下", ["press"])}</div>`,
      );
    }
  }

  if (domain === "scene" || domain === "script") {
    if (caps.includes("activate")) {
      controls.push(
        `<div class="controls-row">${actionButton(entity, "activate", domain === "scene" ? "激活场景" : "运行脚本", ["activate"])}</div>`,
      );
    }
  }

  if (domain === "automation" && caps.includes("trigger")) {
    controls.push(
      `<div class="controls-row">${actionButton(entity, "trigger", "立即触发", ["trigger"])}</div>`,
    );
  }

  if (domain === "vacuum") {
    const buttons = [];
    if (caps.includes("start")) buttons.push(actionButton(entity, "start", "开始", ["start"]));
    if (caps.includes("pause")) buttons.push(actionButton(entity, "pause", "暂停", ["pause"]));
    if (caps.includes("return_home")) {
      buttons.push(actionButton(entity, "return_home", "回充", ["return_home"]));
    }
    if (buttons.length) controls.push(`<div class="controls-row">${buttons.join("")}</div>`);
  }

  if (domain === "alarm_control_panel") {
    const buttons = [];
    if (caps.includes("arm_home")) buttons.push(actionButton(entity, "arm_home", "在家设防", ["arm_home"]));
    if (caps.includes("arm_away")) buttons.push(actionButton(entity, "arm_away", "离家设防", ["arm_away"]));
    if (caps.includes("disarm")) buttons.push(actionButton(entity, "disarm", "撤防", ["disarm"]));
    if (buttons.length) controls.push(`<div class="controls-row">${buttons.join("")}</div>`);
  }

  if (!controls.length) return "";
  return `<div class="controls-stack">${controls.join("")}</div>`;
}

/* ------------------------------- services tab ------------------------------ */

function renderServices(main) {
  if (!state.servicesLoaded) {
    main.innerHTML = state.servicesError
      ? `<div class="panel">
          <h2>无法读取服务目录</h2>
          <p class="panel-sub">${esc(state.servicesError)}</p>
          <button class="button" type="button" data-action="reload-services">重试</button>
        </div>`
      : `<div class="loading-card"><div class="spinner" aria-hidden="true"></div><div>正在读取 Home Assistant 服务目录…</div></div>`;
    if (!state.servicesError) {
      ensureServices()
        .then(() => {
          if (state.tab === "services") render();
        })
        .catch(() => {
          if (state.tab === "services") render();
        });
    }
    return;
  }

  const domains = (state.services || []).filter((entry) =>
    entry && typeof entry.domain === "string",
  );
  if (!domains.length) {
    main.innerHTML = emptyHTML("没有可用的服务", "请检查 Home Assistant 服务目录或允许的 domain。");
    return;
  }

  if (!state.service.domain || !domains.some((entry) => entry.domain === state.service.domain)) {
    state.service.domain = domains[0].domain;
  }
  const selectedDomain = domains.find((entry) => entry.domain === state.service.domain);
  const serviceNames = Object.keys(selectedDomain?.services || {});
  if (!state.service.service || !serviceNames.includes(state.service.service)) {
    state.service.service = serviceNames[0] || "";
  }

  const domainOptions = domains
    .map(
      (entry) =>
        `<option value="${esc(entry.domain)}" ${
          entry.domain === state.service.domain ? "selected" : ""
        }>${esc(domainLabel(entry.domain))} · ${
          Object.keys(entry.services || {}).length
        }</option>`,
    )
    .join("");
  const serviceOptions = serviceNames
    .map(
      (name) =>
        `<option value="${esc(name)}" ${
          name === state.service.service ? "selected" : ""
        }>${esc(name)}</option>`,
    )
    .join("");

  const disabled = !state.settings?.allow_control;
  const resultHTML =
    state.service.error
      ? `<pre class="service-result">${esc(state.service.error)}</pre>`
      : state.service.result !== null
        ? `<pre class="service-result">${esc(
            JSON.stringify(state.service.result, null, 2),
          )}</pre>`
        : "";

  main.innerHTML = `<div class="services-layout">
    <form class="panel" id="serviceForm">
      <h2>调用 Home Assistant 服务</h2>
      <p class="panel-sub">任何在 HA 中注册的服务都可以从这里调用；未知设备类型不需要改插件代码。</p>
      <div class="form-grid">
        <div class="field">
          <label for="svcDomain">Domain</label>
          <select id="svcDomain" class="select" ${disabled ? "disabled" : ""}>${domainOptions}</select>
        </div>
        <div class="field">
          <label for="svcService">Service</label>
          <select id="svcService" class="select" ${disabled ? "disabled" : ""}>${serviceOptions}</select>
        </div>
        <div class="field full">
          <label for="svcEntityId">Entity ID（可选）</label>
          <input id="svcEntityId" class="input" type="text"
            placeholder="例如 light.kitchen" value="${esc(state.service.entityId)}"
            ${disabled ? "disabled" : ""}>
        </div>
        <div class="field full">
          <label for="svcData">服务数据（JSON）</label>
          <textarea id="svcData" class="textarea" spellcheck="false"
            ${disabled ? "disabled" : ""}>${esc(state.service.data)}</textarea>
        </div>
        <div class="field full">
          <label class="checkbox-row">
            <input id="svcReturnResponse" type="checkbox" ${
              state.service.returnResponse ? "checked" : ""
            } ${disabled ? "disabled" : ""}>
            返回服务响应（return_response）
          </label>
        </div>
      </div>
      <div class="form-actions">
        <button class="button primary" type="submit" ${disabled ? "disabled" : ""}>调用服务</button>
        <span class="muted">${
          disabled ? "只读模式下不可调用" : "调用会直接发往 Home Assistant"
        }</span>
      </div>
      ${resultHTML}
    </form>
    <aside class="panel">
      <h2>通用调用说明</h2>
      <p class="panel-sub">面板和 KinWeave 使用同一套 API；App 做 UI 时无需了解 HA 的 WebSocket 协议。</p>
      <ul class="hint-list">
        <li><span class="kbd">GET /api/v1/model</span> 获取房间、设备、实体和实时状态。</li>
        <li><span class="kbd">GET /api/v1/services</span> 获取所有可调用的 HA 服务定义。</li>
        <li><span class="kbd">POST /api/v1/services/{domain}/{service}</span> 发起控制；请求体是 HA 的服务数据 JSON。</li>
        <li>实体名称、属性、能力（capabilities）都来自 HA，新增设备会自动出现在面板和 API 中。</li>
        <li>当前允许的 domain：${
          state.settings?.allowed_domains?.includes("*")
            ? "全部"
            : esc((state.settings?.allowed_domains || []).join(", "))
        }</li>
      </ul>
    </aside>
  </div>`;

  bindServiceForm();
}

function bindServiceForm() {
  const domain = $("#svcDomain");
  const service = $("#svcService");
  const entityId = $("#svcEntityId");
  const data = $("#svcData");
  const returnResponse = $("#svcReturnResponse");
  const form = $("#serviceForm");
  if (!domain || !service || !entityId || !data || !returnResponse || !form) return;

  domain.addEventListener("change", () => {
    state.service.domain = domain.value;
    const entry = (state.services || []).find((item) => item.domain === domain.value);
    const names = Object.keys(entry?.services || {});
    state.service.service = names[0] || "";
    state.service.result = null;
    state.service.error = "";
    render();
  });
  service.addEventListener("change", () => {
    state.service.service = service.value;
  });
  entityId.addEventListener("input", () => {
    state.service.entityId = entityId.value;
  });
  data.addEventListener("input", () => {
    state.service.data = data.value;
  });
  returnResponse.addEventListener("change", () => {
    state.service.returnResponse = returnResponse.checked;
  });
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (!state.settings?.allow_control) {
      toast("当前为只读模式", "error");
      return;
    }
    let payload = {};
    try {
      payload = JSON.parse(state.service.data || "{}");
    } catch {
      state.service.error = "JSON 格式错误，请检查服务数据。";
      state.service.result = null;
      render();
      return;
    }
    if (payload === null || Array.isArray(payload) || typeof payload !== "object") {
      state.service.error = "服务数据必须是 JSON 对象。";
      state.service.result = null;
      render();
      return;
    }
    const entity = state.service.entityId.trim();
    if (entity) payload.entity_id = entity;
    const button = form.querySelector('button[type="submit"]');
    if (button) button.disabled = true;
    try {
      const result = await executeService(
        state.service.domain,
        state.service.service,
        payload,
        state.service.returnResponse,
      );
      state.service.result = result;
      state.service.error = "";
      toast("服务调用成功");
      scheduleRefresh();
    } catch (error) {
      state.service.error = `调用失败：${error.message}`;
      state.service.result = null;
      toast(`调用失败：${error.message}`, "error");
    } finally {
      if (state.tab === "services") render();
    }
  });
}

function openServiceForm(domain, entityId) {
  state.service.domain = domain || state.service.domain;
  state.service.entityId = entityId || "";
  state.service.result = null;
  state.service.error = "";
  setTab("services");
  ensureServices()
    .then(() => {
      if (state.tab === "services") render();
    })
    .catch(() => {
      if (state.tab === "services") render();
    });
}

/* ------------------------------- settings tab ------------------------------ */

function renderSettings(main) {
  const settings = state.settings;
  if (!settings) {
    main.innerHTML = `<div class="loading-card"><div class="spinner" aria-hidden="true"></div><div>正在加载设置…</div></div>`;
    return;
  }
  const token = settings.api_token || "";
  const tokenView = state.revealToken ? token : "•".repeat(Math.min(36, token.length || 24));
  const allowed = settings.allowed_domains?.includes("*")
    ? "全部"
    : (settings.allowed_domains || []).join(", ");
  main.innerHTML = `<div class="settings-grid">
    <section class="panel">
      <h2>运行信息</h2>
      <p class="panel-sub">${esc(settings.name || "KinWeave HA Bridge")} ${esc(settings.version || "")}</p>
      <dl class="info-grid">
        <dt>Home Assistant</dt>
        <dd>${esc(state.model?.home_assistant?.version || "—")} · ${esc(
          state.model?.home_assistant?.location_name || "—",
        )}</dd>
        <dt>机器 API 端口</dt>
        <dd>${esc(settings.api_port)}（容器内/宿主映射端口）</dd>
        <dt>机器 API 路径</dt>
        <dd><span class="kbd">/api/v1</span>（Bearer Token）</dd>
        <dt>控制权限</dt>
        <dd>${settings.allow_control ? "允许控制" : "只读"}</dd>
        <dt>允许的 domain</dt>
        <dd>${esc(allowed || "全部")}</dd>
        <dt>事件缓存</dt>
        <dd>${esc(settings.event_buffer_size)} 条</dd>
        <dt>注册表刷新</dt>
        <dd>${esc(settings.refresh_seconds)} 秒</dd>
      </dl>
      <h3 style="margin:18px 0 4px;font-size:.9rem;">OpenWrt / PFNet 接入提示</h3>
      <p class="muted" style="font-size:.8rem;margin:0 0 8px;">
        OpenWrt 侧桥接器会持有下面的 Token，并经现有 kinweave-agent 服务入口暴露。推荐把服务加入 <span class="kbd">:6443</span> 入口，而不是再开一个 PFNet 监听端口。
      </p>
      <pre class="code-block">${esc(settings.router_service_hint || "https://<router-name>:6443/<service-name>/api/v1")}</pre>
    </section>

    <section class="panel">
      <h2>机器 API Token</h2>
      <p class="panel-sub">用于 OpenWrt 桥接器访问本插件的 <span class="kbd">:${esc(settings.api_port)}</span> API。此页面位于 HA Ingress 登录之后。</p>
      <div class="token-box">
        <div class="token-value">${esc(tokenView)}</div>
        <button class="button small" type="button" data-action="toggle-token">${
          state.revealToken ? "隐藏" : "显示"
        }</button>
        <button class="button small" type="button" data-action="copy-token">复制 Token</button>
      </div>
      <pre class="code-block">curl -H "Authorization: Bearer &lt;token&gt;" \\
  "http://&lt;haos-lan-ip&gt;:${esc(settings.api_port)}/api/v1/model"</pre>
      <p class="muted" style="font-size:.78rem;margin:10px 0 0;">
        OpenWrt 侧不需要把 Token 发给 KinWeave App；桥接器会在转发时注入它。
      </p>

      <h3 style="margin:20px 0 4px;font-size:.9rem;">面板偏好</h3>
      <div class="pref-row">
        <div class="pref-text">
          <strong>显示诊断/隐藏/禁用实体</strong>
          <span>包括 entity_category 为 diagnostic、config 的实体。数据仍始终包含在 API 中。</span>
        </div>
        <label class="switch"><input type="checkbox" id="prefShowAdvanced" ${
          state.showAdvanced ? "checked" : ""
        }><span></span></label>
      </div>
      <div class="pref-row">
        <div class="pref-text">
          <strong>自动刷新</strong>
          <span>只更新状态页，不打断服务表单。</span>
        </div>
        <label class="switch"><input type="checkbox" id="prefAutoRefresh" ${
          state.autoRefresh ? "checked" : ""
        }><span></span></label>
      </div>
    </section>
  </div>`;

  const showAdvanced = $("#prefShowAdvanced");
  if (showAdvanced) {
    showAdvanced.addEventListener("change", () => {
      state.showAdvanced = showAdvanced.checked;
      localStorage.setItem("kw-show-advanced", state.showAdvanced ? "1" : "0");
      render();
    });
  }
  const autoRefresh = $("#prefAutoRefresh");
  if (autoRefresh) {
    autoRefresh.addEventListener("change", () => {
      state.autoRefresh = autoRefresh.checked;
      localStorage.setItem("kw-auto-refresh", state.autoRefresh ? "1" : "0");
    });
  }
}

/* ------------------------------- theme tab -------------------------------- */

function applyThemeFromStorage() {
  const saved = localStorage.getItem("kw-theme");
  if (saved === "light" || saved === "dark") {
    document.documentElement.dataset.theme = saved;
  }
}

function toggleTheme() {
  const current =
    document.documentElement.dataset.theme ||
    (window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
  const next = current === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = next;
  localStorage.setItem("kw-theme", next);
}

/* --------------------------------- actions -------------------------------- */

function initialTab() {
  const hash = window.location.hash.replace(/^#/, "");
  return ["rooms", "devices", "entities", "services", "settings"].includes(hash)
    ? hash
    : "rooms";
}

function setTab(tab) {
  state.tab = tab;
  if (window.history && window.history.replaceState) {
    window.history.replaceState(null, "", "#" + tab);
  }
  updateChrome();
  render();
}

function adjustTemperature(entity, direction) {
  const attrs = entity.attributes || {};
  const current = Number(attrs.temperature);
  if (!Number.isFinite(current)) return;
  const step =
    Number.isFinite(Number(attrs.target_temp_step)) && Number(attrs.target_temp_step) > 0
      ? Number(attrs.target_temp_step)
      : 0.5;
  const min = Number.isFinite(Number(attrs.min_temp)) ? Number(attrs.min_temp) : -Infinity;
  const max = Number.isFinite(Number(attrs.max_temp)) ? Number(attrs.max_temp) : Infinity;
  const next = Math.round(Math.min(max, Math.max(min, current + direction * step)) * 100) / 100;
  const domain = entity.domain;
  triggerService(
    domain,
    "set_temperature",
    domain === "water_heater"
      ? { entity_id: entity.entity_id, temperature: next }
      : { entity_id: entity.entity_id, temperature: next },
  );
}

async function runEntityAction(action, entity) {
  if (!state.settings?.allow_control) {
    toast("当前为只读模式", "error");
    return;
  }
  const id = entity.entity_id;
  const base = { entity_id: id };

  if (action === "temp_up") return adjustTemperature(entity, 1);
  if (action === "temp_down") return adjustTemperature(entity, -1);
  if (action === "toggle") {
    return triggerService(entity.domain, entityIsOn(entity) ? "turn_off" : "turn_on", base);
  }
  if (action === "open") {
    if (entity.domain === "lock") return triggerService("lock", "open", base);
    if (entity.domain === "valve") return triggerService("valve", "open_valve", base);
    return triggerService("cover", "open_cover", base);
  }
  if (action === "close") {
    if (entity.domain === "valve") return triggerService("valve", "close_valve", base);
    return triggerService("cover", "close_cover", base);
  }
  if (action === "stop") {
    if (entity.domain === "valve") return triggerService("valve", "stop_valve", base);
    return triggerService("cover", "stop_cover", base);
  }
  if (action === "lock") return triggerService("lock", "lock", base);
  if (action === "unlock") return triggerService("lock", "unlock", base);
  if (action === "play_pause") return triggerService("media_player", "media_play_pause", base);
  if (action === "press") {
    if (entity.domain === "input_button") return triggerService("input_button", "press", base);
    return triggerService("button", "press", base);
  }
  if (action === "activate") {
    if (entity.domain === "scene") return triggerService("scene", "turn_on", base);
    return triggerService("script", "turn_on", base);
  }
  if (action === "trigger") return triggerService("automation", "trigger", base);
  if (action === "start") return triggerService("vacuum", "start", base);
  if (action === "pause") return triggerService("vacuum", "pause", base);
  if (action === "return_home") return triggerService("vacuum", "return_to_base", base);
  if (action === "locate") return triggerService("vacuum", "locate", base);
  if (action === "arm_home") return triggerService("alarm_control_panel", "alarm_arm_home", base);
  if (action === "arm_away") return triggerService("alarm_control_panel", "alarm_arm_away", base);
  if (action === "disarm") return triggerService("alarm_control_panel", "alarm_disarm", base);
}

async function copyText(text) {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      toast("已复制");
      return;
    }
  } catch {
    // fall through to the legacy path
  }
  const textarea = document.createElement("textarea");
  textarea.value = text;
  textarea.setAttribute("readonly", "");
  textarea.style.position = "fixed";
  textarea.style.opacity = "0";
  document.body.appendChild(textarea);
  textarea.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  textarea.remove();
  toast(ok ? "已复制" : "复制失败，请手动选择文本", ok ? "ok" : "error");
}

function handleSliderChange(input) {
  const entity = findEntity(input.dataset.entityId);
  if (!entity) return;
  const value = Number(input.value);
  if (!Number.isFinite(value)) return;
  const kind = input.dataset.slider;
  let done = null;
  if (kind === "brightness") {
    done = triggerService("light", "turn_on", {
      entity_id: entity.entity_id,
      brightness_pct: value,
    });
  } else if (kind === "percentage") {
    done = triggerService("fan", "set_percentage", {
      entity_id: entity.entity_id,
      percentage: value,
    });
  } else if (kind === "position") {
    done = triggerService("cover", "set_cover_position", {
      entity_id: entity.entity_id,
      position: value,
    });
  } else if (kind === "valve_position") {
    done = triggerService("valve", "set_valve_position", {
      entity_id: entity.entity_id,
      position: value,
    });
  } else if (kind === "volume") {
    done = triggerService("media_player", "volume_set", {
      entity_id: entity.entity_id,
      volume_level: value / 100,
    });
  }
  if (done) done.catch(() => {});
}

function handleSelectChange(select) {
  const entity = findEntity(select.dataset.entityId);
  if (!entity) return;
  const data = { entity_id: entity.entity_id };
  data[select.dataset.callField] = select.value;
  triggerService(select.dataset.callDomain, select.dataset.callService, data);
}

function handleNumberChange(input) {
  const entity = findEntity(input.dataset.entityId);
  if (!entity) return;
  const value = Number(input.value);
  if (!Number.isFinite(value)) {
    toast("请输入有效数值", "error");
    input.value = entity.state ?? "";
    return;
  }
  const data = { entity_id: entity.entity_id };
  data[input.dataset.callField] = value;
  triggerService(input.dataset.callDomain, input.dataset.callService, data);
}

function handleTextChange(input) {
  const entity = findEntity(input.dataset.entityId);
  if (!entity) return;
  const data = { entity_id: entity.entity_id };
  data[input.dataset.callField] = input.value;
  triggerService(input.dataset.callDomain, input.dataset.callService, data);
}

function bindEvents() {
  $$(".tab").forEach((button) => {
    button.addEventListener("click", () => setTab(button.dataset.tab));
  });

  const search = $("#searchInput");
  if (search) {
    search.addEventListener("input", () => {
      state.search = search.value;
      if (["rooms", "devices", "entities"].includes(state.tab)) render();
    });
  }
  const areaFilter = $("#areaFilter");
  if (areaFilter) {
    areaFilter.addEventListener("change", () => {
      state.area = areaFilter.value;
      if (["rooms", "devices", "entities"].includes(state.tab)) render();
    });
  }
  const domainFilter = $("#domainFilter");
  if (domainFilter) {
    domainFilter.addEventListener("change", () => {
      state.domain = domainFilter.value;
      if (["rooms", "devices", "entities"].includes(state.tab)) render();
    });
  }

  const refresh = $("#refreshBtn");
  if (refresh) {
    refresh.addEventListener("click", async () => {
      refresh.disabled = true;
      try {
        await loadModel(true, false);
        if (state.tab === "services") {
          await ensureServices(true).catch(() => {});
          render();
        }
      } finally {
        refresh.disabled = false;
      }
    });
  }

  const themeToggle = $("#themeToggle");
  if (themeToggle) themeToggle.addEventListener("click", toggleTheme);

  const main = $("#main");
  main.addEventListener("click", async (event) => {
    const actionElement = event.target.closest("[data-action]");
    if (!actionElement) return;
    const action = actionElement.dataset.action;

    if (action === "reload-services") {
      try {
        await ensureServices(true);
        render();
      } catch (error) {
        showError(`无法读取服务目录：${error.message}`);
      }
      return;
    }
    if (action === "toggle-token") {
      state.revealToken = !state.revealToken;
      render();
      return;
    }
    if (action === "copy-token") {
      if (state.settings?.api_token) await copyText(state.settings.api_token);
      return;
    }
    if (action === "services-for") {
      const entity = findEntity(actionElement.dataset.entityId);
      if (entity) openServiceForm(entity.domain, entity.entity_id);
      return;
    }

    const entity = findEntity(actionElement.dataset.entityId);
    if (!entity) return;
    await runEntityAction(action, entity);
  });

  main.addEventListener("change", (event) => {
    const target = event.target;
    if (target.matches("input[data-toggle]")) {
      const entity = findEntity(target.dataset.entityId);
      if (!entity) return;
      if (!state.settings?.allow_control) {
        target.checked = !target.checked;
        toast("当前为只读模式", "error");
        return;
      }
      triggerService(entity.domain, target.checked ? "turn_on" : "turn_off", {
        entity_id: entity.entity_id,
      });
      return;
    }
    if (target.matches("input[type='range'][data-slider]")) {
      handleSliderChange(target);
      return;
    }
    if (target.matches("select[data-call-service]")) {
      handleSelectChange(target);
      return;
    }
    if (target.matches("input[data-number]")) {
      handleNumberChange(target);
      return;
    }
    if (target.matches("input[data-text-input]")) {
      handleTextChange(target);
      return;
    }
  });

  main.addEventListener("input", (event) => {
    const target = event.target;
    if (target.matches("input[type='range'][data-slider]")) {
      const pill = target.parentElement?.querySelector(".value-pill");
      if (pill) pill.textContent = `${target.value}%`;
    }
  });
}

/* ---------------------------------- poll ---------------------------------- */

function poll() {
  window.setTimeout(async () => {
    if (
      !document.hidden &&
      state.autoRefresh &&
      ["rooms", "devices", "entities"].includes(state.tab)
    ) {
      await loadModel(false, true);
    }
    poll();
  }, 5000);
}

/* ----------------------------------- init --------------------------------- */

async function init() {
  applyThemeFromStorage();
  state.tab = initialTab();
  bindEvents();
  updateChrome();
  setConnection(false, true);
  try {
    state.settings = await api("/v1/settings");
    updateHeader();
    $("#readonlyBanner").hidden = !!state.settings.allow_control;
  } catch (error) {
    showError(`无法读取插件设置：${error.message}`);
  }
  await loadModel(false, false);
  // loadModel only paints the live data tabs; deep links (#services/#settings)
  // and an initial service-tab load still need one render pass here.
  render();
  poll();
}

document.addEventListener("DOMContentLoaded", init);
