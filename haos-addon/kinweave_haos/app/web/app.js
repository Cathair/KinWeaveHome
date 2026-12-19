/*
 * KinWeave Home desktop/tablet panel.
 *
 * All room/device data comes from KWHome (home-core.js), which reads the real
 * /ui-api/v1/model endpoint. The only fixed visual data in this file is the
 * illustration's coordinate mapping supplied by the shared core.
 */
(function () {
  "use strict";

  const core = window.KWHome;
  const app = document.getElementById("app");
  const floorplanWrap = document.getElementById("floorplanWrap");
  const markerLayer = document.getElementById("markerLayer");
  const cameraRail = document.getElementById("cameraRail");
  const roomPanel = document.getElementById("roomPanel");
  const roomTitle = document.getElementById("roomTitle");
  const roomMetaText = document.getElementById("roomMetaText");
  const roomReadonlyChip = document.getElementById("roomReadonlyChip");
  const deviceList = document.getElementById("deviceList");
  const roomTabs = document.getElementById("roomTabs");
  const toast = document.getElementById("toast");
  const toastText = document.getElementById("toastText");
  const clock = document.getElementById("clock");
  const dateText = document.getElementById("dateText");
  const weatherText = document.getElementById("weatherText");
  const weatherIcon = document.getElementById("weatherIcon");
  const weatherLabel = document.getElementById("weatherLabel");
  const indoorRow = document.getElementById("indoorRow");
  const nightButton = document.getElementById("nightButton");
  const backHome = document.getElementById("backHome");
  const closePanelButton = document.getElementById("closePanelButton");
  const allOffButton = document.getElementById("allOffButton");
  const prevRoomButton = document.getElementById("prevRoomButton");
  const nextRoomButton = document.getElementById("nextRoomButton");
  const readonlyChip = document.getElementById("readonlyChip");
  const powerValue = document.getElementById("powerValue");
  const powerUnit = document.getElementById("powerUnit");
  const energyMeta = document.getElementById("energyMeta");
  const energySparkline = document.getElementById("energySparkline");
  const energyCard = document.getElementById("energyCard");
  const homeTempValue = document.getElementById("homeTempValue");
  const homeTempUnit = document.getElementById("homeTempUnit");
  const homeHumidityValue = document.getElementById("homeHumidityValue");
  const homeHumidityUnit = document.getElementById("homeHumidityUnit");
  const statRooms = document.getElementById("statRooms");
  const statDevices = document.getElementById("statDevices");
  const homeError = document.getElementById("homeError");

  let currentHome = null;
  let selectedRoomId = null;
  let toastTimer = null;

  function esc(value) {
    return core.escapeHtml(value);
  }

  function showToast(text, type = "info") {
    if (!text) return;
    toastText.textContent = text;
    toast.classList.toggle("error", type === "error");
    toast.classList.add("show");
    window.clearTimeout(toastTimer);
    toastTimer = window.setTimeout(() => {
      toast.classList.remove("show");
    }, type === "error" ? 4200 : 2600);
  }

  function showHomeError(message) {
    if (!homeError) return;
    homeError.textContent = message || "";
    homeError.hidden = !message;
  }

  function markerPin(inner, attrs, classes, point, accent) {
    return `
      <div class="map-marker" style="left:${point.left}%;top:${point.top}%;--marker-accent:${accent};">
        <button class="marker-pin ${classes}" type="button" ${attrs}>
          ${inner}
        </button>
        <span class="marker-stem" aria-hidden="true"></span>
        <span class="marker-anchor" aria-hidden="true"></span>
      </div>
    `;
  }

  function renderMarkers(home) {
    if (!markerLayer) return;
    if (selectedRoomId) {
      const room = home.roomById.get(selectedRoomId);
      if (!room) {
        markerLayer.innerHTML = "";
        return;
      }
      markerLayer.innerHTML = room.markers.map(({ entity, point }) => {
        const state = core.markerState(entity);
        const inner = `
          <span class="marker-icon">${core.entityIconSvg(entity)}</span>
          <span class="marker-copy">
            <span class="marker-name">${esc(entity.name)}</span>
            <span class="marker-state">${esc(state)}</span>
          </span>
        `;
        return markerPin(
          inner,
          `data-marker-device="${esc(entity.entity_id)}" aria-label="${esc(`${entity.name}：${state}，点击定位到设备`)}"`,
          `${core.kindFor(entity)} ${core.entityIsOn(entity) ? "is-on" : "is-off"}`,
          point,
          core.markerAccent(entity)
        );
      }).join("");
      return;
    }
    markerLayer.innerHTML = home.rooms.filter((room) => room.markerPoint).map((room) => {
      const state = `${room.activeCount} 个开启`;
      const inner = `
        <span class="marker-icon">${core.iconSvg(room.icon)}</span>
        <span class="marker-copy">
          <span class="marker-name">${esc(room.name)}</span>
          <span class="marker-state">${esc(state)}</span>
        </span>
      `;
      return markerPin(
        inner,
        `data-marker-room="${esc(room.id)}" aria-label="${esc(`${room.name}：${state}，点击打开房间`)}"`,
        `room ${room.activeCount > 0 ? "is-on" : "is-off"}`,
        room.markerPoint,
        room.activeCount > 0 ? "#b58c58" : "#9d9284"
      );
    }).join("");
  }

  function renderRoomTabs(home) {
    if (!roomTabs) return;
    if (!home.rooms.length) {
      roomTabs.innerHTML = '<span class="room-tabs-empty">暂无房间</span>';
      return;
    }
    roomTabs.innerHTML = home.rooms.map((room) => {
      const active = selectedRoomId === room.id;
      return `
        <button class="room-tab ${active ? "is-active" : ""}" type="button" role="tab"
          aria-selected="${active}" data-room-tab="${esc(room.id)}">
          <span>${esc(room.name)}</span>
          <span class="tab-dot ${room.activeCount > 0 ? "is-on" : ""}"></span>
        </button>
      `;
    }).join("");
  }

  function renderCameraRail(home) {
    if (!cameraRail) return;
    const quick = home.rooms.slice(0, 3);
    cameraRail.hidden = !quick.length;
    cameraRail.innerHTML = quick.map((room) => `
      <button class="camera-item" type="button" data-camera-room="${esc(room.id)}" aria-label="查看${esc(room.name)}">
        <span class="inline-icon">${core.iconSvg(room.icon)}</span>
        <span>${esc(room.name)}</span>
      </button>
    `).join("");
    cameraRail.classList.toggle("is-hidden", Boolean(selectedRoomId));
  }

  function renderReadonly(home) {
    if (readonlyChip) readonlyChip.hidden = !home.readOnly;
    if (roomReadonlyChip) roomReadonlyChip.hidden = !home.readOnly;
  }

  function renderSummary(home) {
    const { power, energy, temperature, humidity } = home.summary;
    if (powerValue) powerValue.textContent = power ? core.formatPower(power.value) : "—";
    if (powerUnit) powerUnit.textContent = power ? power.unit : "";
    if (energyCard) energyCard.classList.toggle("is-empty", !power);
    if (energyMeta) {
      if (energy) {
        const unit = energy.unit ? ` ${esc(energy.unit)}` : "";
        energyMeta.innerHTML = `${esc(energy.label)} <strong>${esc(core.formatNumber(energy.value))}</strong>${unit}`;
      } else if (power) {
        energyMeta.textContent = "已接入功率传感器";
      } else {
        energyMeta.textContent = "暂无功率数据";
      }
    }
    if (energySparkline) {
      const spark = power && power.sparkline;
      // SVGElement has no reflected .hidden property; keep the attribute in
      // sync so the shared [hidden] rule can hide/show the graph.
      energySparkline.toggleAttribute("hidden", !spark);
      if (spark) {
        const fill = energySparkline.querySelector("#energySparkFill");
        const line = energySparkline.querySelector("#energySparkLine");
        if (fill) fill.setAttribute("d", spark.fill);
        if (line) line.setAttribute("d", spark.line);
      }
    }
    if (homeTempValue) homeTempValue.textContent = temperature ? core.formatNumber(temperature.value) : "—";
    if (homeTempUnit) homeTempUnit.textContent = temperature ? temperature.unit : "";
    if (homeHumidityValue) homeHumidityValue.textContent = humidity ? core.formatNumber(humidity.value) : "—";
    if (homeHumidityUnit) homeHumidityUnit.textContent = humidity ? humidity.unit : "";
    if (statRooms) statRooms.textContent = String(home.stats.rooms);
    if (statDevices) statDevices.textContent = String(home.stats.devices);
    if (indoorRow) {
      indoorRow.textContent = temperature
        ? `室内 ${core.formatNumber(temperature.value)}${temperature.unit}`
        : "室内 —";
    }
  }

  function renderTime(home) {
    const timeZone = home ? home.timeZone : undefined;
    if (clock) clock.textContent = core.formatClock(timeZone);
    if (dateText) dateText.textContent = core.formatDate(timeZone);
    if (!home) return;
    const weather = home.summary.weather;
    if (weatherText) weatherText.hidden = !weather;
    if (weather) {
      if (weatherIcon) weatherIcon.innerHTML = core.iconSvg(weather.icon);
      if (weatherLabel) weatherLabel.textContent = weather.display;
    }
  }

  function isEditingPanel() {
    const active = document.activeElement;
    if (!active || !deviceList || !deviceList.contains(active)) return false;
    if (!["INPUT", "SELECT", "TEXTAREA"].includes(active.tagName)) return false;
    return active.type !== "button";
  }

  function renderPanel(home, reason = "poll", resetScroll = false) {
    if (!selectedRoomId) return;
    const room = home.roomById.get(selectedRoomId);
    if (!room) {
      closeRoom();
      return;
    }
    if (roomTitle) roomTitle.textContent = room.name;
    if (roomMetaText) {
      roomMetaText.textContent = `${room.activeCount} 个开启 · ${room.deviceCount} 个设备`;
    }
    if (roomReadonlyChip) roomReadonlyChip.hidden = !home.readOnly;
    if (allOffButton) {
      allOffButton.disabled = !room.canAllOff;
      allOffButton.dataset.kwAction = "room-all-off";
      allOffButton.dataset.roomId = room.id;
    }
    if (reason === "poll" && isEditingPanel()) return;
    if (!deviceList) return;
    const previousScroll = deviceList.scrollTop;
    deviceList.innerHTML = core.renderRoomContent(room);
    deviceList.scrollTop = resetScroll ? 0 : previousScroll;
  }

  function applyFocus(room) {
    if (!floorplanWrap) return;
    if (!room) {
      floorplanWrap.style.transform = "translate(0, 0) scale(1)";
      return;
    }
    const focus = room.focus || { tx: 0, ty: 0, scale: 1 };
    floorplanWrap.style.transform = `translate(${focus.tx}%, ${focus.ty}%) scale(${focus.scale})`;
  }

  function openRoom(roomId) {
    if (!currentHome) return;
    const room = currentHome.roomById.get(roomId);
    if (!room) return;
    selectedRoomId = roomId;
    app.classList.add("panel-open");
    roomPanel.classList.add("is-open");
    roomPanel.setAttribute("aria-hidden", "false");
    cameraRail.classList.add("is-hidden");
    applyFocus(room);
    renderRoomTabs(currentHome);
    renderMarkers(currentHome);
    renderPanel(currentHome, "selection", true);
  }

  function closeRoom() {
    if (!selectedRoomId) return;
    selectedRoomId = null;
    app.classList.remove("panel-open");
    roomPanel.classList.remove("is-open");
    roomPanel.setAttribute("aria-hidden", "true");
    if (cameraRail) cameraRail.classList.remove("is-hidden");
    if (allOffButton) {
      delete allOffButton.dataset.kwAction;
      delete allOffButton.dataset.roomId;
    }
    applyFocus(null);
    if (currentHome) {
      renderRoomTabs(currentHome);
      renderMarkers(currentHome);
    }
  }

  function cycleRoom(offset) {
    if (!currentHome || !selectedRoomId) return;
    const rooms = currentHome.rooms;
    const index = rooms.findIndex((room) => room.id === selectedRoomId);
    if (index < 0) return;
    const next = rooms[(index + offset + rooms.length) % rooms.length];
    if (next) openRoom(next.id);
  }

  function focusEntityCard(entityId) {
    if (!deviceList || !entityId) return;
    const cards = deviceList.querySelectorAll("[data-device-card]");
    let target = null;
    for (const card of cards) {
      if (card.dataset.deviceCard === entityId) {
        target = card;
        break;
      }
    }
    if (!target) return;
    deviceList.querySelectorAll(".is-highlighted").forEach((card) => card.classList.remove("is-highlighted"));
    target.classList.add("is-highlighted");
    if (target.scrollIntoView) {
      target.scrollIntoView({ block: "center", behavior: "smooth" });
    }
    window.setTimeout(() => target.classList.remove("is-highlighted"), 1800);
  }

  function renderAll(home, reason) {
    if (!home) return;
    document.title = `${home.locationName} · KinWeave Home`;
    renderReadonly(home);
    renderSummary(home);
    renderTime(home);
    renderRoomTabs(home);
    renderCameraRail(home);
    renderMarkers(home);
    renderPanel(home, reason, false);
  }

  function setDim(dim) {
    app.classList.toggle("dim", dim);
    if (nightButton) {
      const icon = nightButton.querySelector(".inline-icon");
      if (icon) icon.innerHTML = core.iconSvg(dim ? "sun" : "moon");
      const label = dim ? "退出夜间模式" : "夜间模式";
      nightButton.setAttribute("aria-label", label);
      nightButton.setAttribute("title", label);
    }
    try {
      localStorage.setItem("kw-dim", dim ? "1" : "0");
    } catch (error) {
      /* Storage may be disabled. */
    }
  }

  function initDim() {
    let stored = null;
    try {
      stored = localStorage.getItem("kw-dim");
    } catch (error) {
      stored = null;
    }
    setDim(stored === "1");
  }

  function bindEvents() {
    if (roomTabs) {
      roomTabs.addEventListener("click", (event) => {
        const tab = event.target.closest("[data-room-tab]");
        if (tab) openRoom(tab.dataset.roomTab);
      });
    }
    if (cameraRail) {
      cameraRail.addEventListener("click", (event) => {
        const item = event.target.closest("[data-camera-room]");
        if (item) openRoom(item.dataset.cameraRoom);
      });
    }
    if (markerLayer) {
      markerLayer.addEventListener("click", (event) => {
        const roomMarker = event.target.closest("[data-marker-room]");
        if (roomMarker) {
          openRoom(roomMarker.dataset.markerRoom);
          return;
        }
        const deviceMarker = event.target.closest("[data-marker-device]");
        if (deviceMarker) focusEntityCard(deviceMarker.dataset.markerDevice);
      });
    }
    if (backHome) backHome.addEventListener("click", closeRoom);
    if (closePanelButton) closePanelButton.addEventListener("click", closeRoom);
    if (prevRoomButton) prevRoomButton.addEventListener("click", () => cycleRoom(-1));
    if (nextRoomButton) nextRoomButton.addEventListener("click", () => cycleRoom(1));
    if (nightButton) nightButton.addEventListener("click", () => setDim(!app.classList.contains("dim")));
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape") closeRoom();
    });
  }

  function startClock() {
    window.setInterval(() => renderTime(currentHome), 30000);
  }

  document.addEventListener("DOMContentLoaded", () => {
    core.setToastHandler(showToast);
    core.hydrateIcons(document);
    initDim();
    bindEvents();
    renderTime(null);
    startClock();
    core.subscribe((home, reason) => {
      if (!home) {
        if (reason === "error") {
          showHomeError("无法读取 Home Assistant 数据，正在自动重试…");
        }
        return;
      }
      showHomeError("");
      currentHome = home;
      renderAll(home, reason);
    });
    core.init();
  });
})();
