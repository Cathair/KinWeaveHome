/*
 * KinWeave Home mobile panel.
 *
 * Uses the same real data, service calls and room mapping as the desktop
 * panel, but has no 3D scene: rooms are cards and controls open in a sheet.
 */
(function () {
  "use strict";

  const core = window.KWHome;
  const roomGrid = document.getElementById("roomGrid");
  const roomCount = document.getElementById("roomCount");
  const quickScenes = document.getElementById("quickScenes");
  const sheet = document.getElementById("roomSheet");
  const sheetScrim = document.getElementById("sheetScrim");
  const sheetBody = document.getElementById("sheetBody");
  const sheetTitle = document.getElementById("sheetTitle");
  const sheetMetaText = document.getElementById("sheetMetaText");
  const sheetReadonlyChip = document.getElementById("sheetReadonlyChip");
  const sheetAllOff = document.getElementById("sheetAllOff");
  const sheetClose = document.getElementById("sheetClose");
  const toast = document.getElementById("toast");
  const toastText = document.getElementById("toastText");
  const clock = document.getElementById("clock");
  const dateText = document.getElementById("dateText");
  const weatherText = document.getElementById("weatherText");
  const weatherIcon = document.getElementById("weatherIcon");
  const weatherLabel = document.getElementById("weatherLabel");
  const metaDot = document.getElementById("metaDot");
  const homeName = document.getElementById("homeName");
  const nightButton = document.getElementById("nightButton");
  const readonlyChip = document.getElementById("readonlyChip");
  const powerValue = document.getElementById("powerValue");
  const powerUnit = document.getElementById("powerUnit");
  const energyMeta = document.getElementById("energyMeta");
  const energySparkline = document.getElementById("energySparkline");
  const energyCard = document.getElementById("energyCard");
  const homeTempValue = document.getElementById("homeTempValue");
  const homeHumidityValue = document.getElementById("homeHumidityValue");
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
      energySparkline.toggleAttribute("hidden", !spark);
      if (spark) {
        const fill = energySparkline.querySelector("#energySparkFill");
        const line = energySparkline.querySelector("#energySparkLine");
        if (fill) fill.setAttribute("d", spark.fill);
        if (line) line.setAttribute("d", spark.line);
      }
    }
    if (homeTempValue) {
      homeTempValue.textContent = temperature
        ? `${core.formatNumber(temperature.value)}${temperature.unit}`
        : "—";
    }
    if (homeHumidityValue) {
      homeHumidityValue.textContent = humidity
        ? `${core.formatNumber(humidity.value)}${humidity.unit}`
        : "—";
    }
    if (statRooms) statRooms.textContent = String(home.stats.rooms);
    if (statDevices) statDevices.textContent = String(home.stats.devices);
  }

  function renderTime(home) {
    const timeZone = home ? home.timeZone : undefined;
    if (clock) clock.textContent = core.formatClock(timeZone);
    if (dateText) dateText.textContent = core.formatDate(timeZone);
    if (!home) return;
    if (homeName) homeName.textContent = home.locationName;
    const weather = home.summary.weather;
    if (weatherText) weatherText.hidden = !weather;
    if (metaDot) metaDot.hidden = !weather;
    if (weather) {
      if (weatherIcon) weatherIcon.innerHTML = core.iconSvg(weather.icon);
      if (weatherLabel) weatherLabel.textContent = weather.display;
    }
  }

  function renderReadonly(home) {
    if (readonlyChip) readonlyChip.hidden = !home.readOnly;
    if (sheetReadonlyChip) sheetReadonlyChip.hidden = !home.readOnly;
  }

  function renderQuickScenes(home) {
    if (!quickScenes) return;
    const buttons = [];
    for (const scene of home.scenes.slice(0, 3)) {
      const disabled = core.controlDisabled(scene);
      buttons.push(`
        <button class="scene-button" type="button" data-kw-action="activate-scene"
          data-entity-id="${esc(scene.entity_id)}" ${disabled ? "disabled" : ""}
          aria-label="触发场景：${esc(scene.name)}">
          <span class="inline-icon">${core.iconSvg("home")}</span>${esc(scene.name)}
        </button>
      `);
    }
    if (home.canAllOff) {
      buttons.push(`
        <button class="scene-button ghost" type="button" data-kw-action="all-off" aria-label="关闭全屋可关闭设备">
          <span class="inline-icon">${core.iconSvg("power")}</span>全屋全关
        </button>
      `);
    }
    quickScenes.hidden = !buttons.length;
    quickScenes.classList.toggle("is-single", buttons.length === 1);
    quickScenes.innerHTML = buttons.join("");
  }

  function renderRoomCards(home) {
    if (!roomGrid) return;
    if (roomCount) roomCount.textContent = `${home.stats.rooms} 个房间${home.hasUnassigned ? " · 未分配" : ""}`;
    if (!home.rooms.length) {
      roomGrid.innerHTML = '<div class="room-empty">还没有识别到 Home Assistant 区域。</div>';
      return;
    }
    roomGrid.innerHTML = home.rooms.map((room) => {
      const miniDevices = room.miniEntities.map((entity) => {
        const on = core.entityActive(entity);
        return `<span class="mini-device ${on ? `is-on ${core.kindFor(entity)}` : ""}">${core.entityIconSvg(entity)}</span>`;
      }).join("");
      const remaining = Math.max(0, room.deviceCount - room.miniEntities.length);
      const more = remaining > 0 ? `<span class="mini-more">+${remaining}</span>` : "";
      return `
        <button class="room-card ${room.activeCount > 0 ? "has-active" : ""}" type="button"
          data-room-card="${esc(room.id)}"
          aria-label="打开${esc(room.name)}，${room.activeCount} 个开启">
          <span class="room-card-top">
            <span class="room-card-icon">${core.iconSvg(room.icon)}</span>
            <span class="room-chevron">${core.iconSvg("chevronRight")}</span>
          </span>
          <span class="room-card-name">${esc(room.name)}</span>
          <span class="room-card-meta">${room.activeCount} 个开启 · ${room.deviceCount} 个设备</span>
          <span class="room-card-devices">${miniDevices}${more}</span>
        </button>
      `;
    }).join("");
  }

  function renderStatus(home) {
    if (statRooms) statRooms.textContent = String(home.stats.rooms);
    if (statDevices) statDevices.textContent = String(home.stats.devices);
  }

  function isEditingSheet() {
    const active = document.activeElement;
    if (!active || !sheetBody || !sheetBody.contains(active)) return false;
    if (!["INPUT", "SELECT", "TEXTAREA"].includes(active.tagName)) return false;
    return active.type !== "button";
  }

  function renderSheet(home, reason = "poll", resetScroll = false) {
    if (!selectedRoomId) return;
    const room = home.roomById.get(selectedRoomId);
    if (!room) {
      closeRoom();
      return;
    }
    if (sheetTitle) sheetTitle.textContent = room.name;
    if (sheetMetaText) {
      sheetMetaText.textContent = `${room.activeCount} 个开启 · ${room.deviceCount} 个设备`;
    }
    if (sheetReadonlyChip) sheetReadonlyChip.hidden = !home.readOnly;
    if (sheetAllOff) {
      sheetAllOff.disabled = !room.canAllOff;
      sheetAllOff.dataset.kwAction = "room-all-off";
      sheetAllOff.dataset.roomId = room.id;
    }
    if (reason === "poll" && isEditingSheet()) return;
    if (!sheetBody) return;
    const previousScroll = sheetBody.scrollTop;
    sheetBody.innerHTML = core.renderRoomContent(room);
    sheetBody.scrollTop = resetScroll ? 0 : previousScroll;
  }

  function openRoom(roomId) {
    if (!currentHome) return;
    const room = currentHome.roomById.get(roomId);
    if (!room) return;
    selectedRoomId = roomId;
    renderSheet(currentHome, "selection", true);
    sheet.classList.add("is-open");
    sheetScrim.classList.add("is-open");
    sheet.setAttribute("aria-hidden", "false");
    sheetScrim.setAttribute("aria-hidden", "false");
    document.body.classList.add("sheet-open");
  }

  function closeRoom() {
    if (!selectedRoomId) return;
    selectedRoomId = null;
    sheet.classList.remove("is-open");
    sheetScrim.classList.remove("is-open");
    sheet.setAttribute("aria-hidden", "true");
    sheetScrim.setAttribute("aria-hidden", "true");
    document.body.classList.remove("sheet-open");
    if (sheetAllOff) {
      delete sheetAllOff.dataset.kwAction;
      delete sheetAllOff.dataset.roomId;
    }
    if (currentHome) {
      renderRoomCards(currentHome);
      renderSheet(currentHome);
    }
  }

  function renderAll(home, reason) {
    if (!home) return;
    document.title = `${home.locationName} · KinWeave Home`;
    renderReadonly(home);
    renderSummary(home);
    renderTime(home);
    renderQuickScenes(home);
    renderRoomCards(home);
    renderStatus(home);
    renderSheet(home, reason, false);
  }

  function setDim(dim) {
    document.body.classList.toggle("dim", dim);
    if (nightButton) {
      const icon = nightButton.querySelector("[data-icon]");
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
    if (roomGrid) {
      roomGrid.addEventListener("click", (event) => {
        const card = event.target.closest("[data-room-card]");
        if (card) openRoom(card.dataset.roomCard);
      });
    }
    if (sheetScrim) sheetScrim.addEventListener("click", closeRoom);
    if (sheetClose) sheetClose.addEventListener("click", closeRoom);
    if (nightButton) nightButton.addEventListener("click", () => setDim(!document.body.classList.contains("dim")));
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
