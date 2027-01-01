(() => {
  const state = {
    catalog: null,
    cards: null,
    game: null,
    map: null,
    fullLog: [],
    recentVisualEvents: [],
    eventQueue: [],
    logNewestFirst: true,
    rerollMode: null, // "free" | "clue"
    mapFilter: "all",
    mapView: "board", // "board" | "list"
    mapZoom: 1,
    selectedLocId: null,
    setup: {
      ancient_id: "azathoth",
      investigator_ids: ["akachi"],
      difficulty: "normal",
      seed: 42,
    },
  };

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  async function api(path, opts = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...opts,
    });
    const data = await res.json();
    if (!data.ok) throw new Error(data.error || "Ошибка запроса");
    return data;
  }

  let toastTimer = null;
  function showToast(msg) {
    const el = $("toast");
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.add("hidden"), 2600);
  }

  // --- Intermediate Event / Drawn Card Popup (OK / X, no auto-dismiss) ---
  function closeEventPopupAll() {
    state.eventQueue = [];
    const m = $("eventPopupModal");
    if (m) m.classList.add("hidden");
  }

  function advanceEventPopup() {
    if (state.eventQueue.length > 0) {
      state.eventQueue.shift();
    }
    if (state.eventQueue.length > 0) {
      renderCurrentEventPopup();
    } else {
      const m = $("eventPopupModal");
      if (m) m.classList.add("hidden");
    }
  }

  function preparePopupEvents(batchEvs) {
    if (!Array.isArray(batchEvs) || !batchEvs.length) return [];
    const popupKinds = new Set([
      "mythos_card",
      "spell_card",
      "spell_gained",
      "condition_card",
      "condition_discarded",
      "condition_check",
      "condition_reckoned",
      "asset_gained",
      "artifact_gained",
      "health",
      "sanity",
      "rest",
      "doom",
      "gate_opened",
      "gate_closed",
      "monster_spawned",
      "monster_defeated",
      "monster_surge",
      "rumor_started",
      "rumor_ended",
      "mystery_solved",
      "awakened",
      "inv_defeated",
      "game_ended",
    ]);

    // 2) Pass 1: collect Mythos outcomes, passed condition checks, and Rest condition checks across the whole batch
    const mythOutcomes = new Map();
    const condCheckPassedIds = new Set();
    const hasRest = batchEvs.some((e) => e.kind === "rest");
    const restChecks = [];

    batchEvs.forEach((e) => {
      if (e.kind === "mythos_resolved" && e.card_id) {
        mythOutcomes.set(e.card_id, e.detail_ru || e.title_ru);
      }
      if (e.kind === "condition_check" && e.theme === "good" && e.card_id) {
        condCheckPassedIds.add(e.card_id);
      }
    });
    batchEvs.forEach((e) => {
      if (hasRest) {
        if (e.kind === "condition_check") restChecks.push(e);
        else if (e.kind === "condition_discarded" && !(e.card_id && condCheckPassedIds.has(e.card_id))) restChecks.push(e);
      }
    });

    // 3) Pass 2: build deduplicated popup items
    const cleaned = [];
    for (let i = 0; i < batchEvs.length; i++) {
      const ev = batchEvs[i];
      if (ev.kind === "mythos_resolved" && ev.card_id && mythOutcomes.has(ev.card_id)) {
        continue;
      }
      if (ev.kind === "condition_discarded" && ev.card_id && condCheckPassedIds.has(ev.card_id)) {
        continue;
      }
      if (hasRest && (ev.kind === "condition_check" || ev.kind === "condition_discarded")) {
        continue;
      }
      if (!popupKinds.has(ev.kind)) continue;
      const copy = { ...ev };
      if (copy.kind === "mythos_card" && copy.card_id && mythOutcomes.has(copy.card_id)) {
        copy.outcome_ru = mythOutcomes.get(copy.card_id);
      }
      if (copy.kind === "rest" && restChecks.length) {
        copy.checks = restChecks.slice();
      }
      cleaned.push(copy);
    }
    return cleaned;
  }

  function enqueueEventPopups(batchEvs) {
    const items = preparePopupEvents(batchEvs);
    if (!items.length) return;
    if (items.length >= 5) {
      // Consolidate big fast-forward steps (e.g. "До конца фазы" / bot multi-actions) into one clear summary popup
      state.eventQueue.push({ kind: "batch_summary", items });
    } else {
      items.forEach((it) => state.eventQueue.push(it));
    }
    renderCurrentEventPopup();
  }

  function renderSingleEventPopupContent(ev) {
    if (ev.kind === "mythos_card") {
      const mcol = ev.mythos_color || "yellow";
      const cDef = state.cards && state.cards.mythos && state.cards.mythos[ev.card_id];
      let fxLines = [];
      if (ev.effects_ru && ev.effects_ru.length) fxLines = ev.effects_ru;
      else if (cDef && cDef.effects_ru && cDef.effects_ru.length) fxLines = cDef.effects_ru;
      const fxTxt = fxLines.length ? fxLines.join(" ") : (ev.detail_ru || "");
      const colRu = { green: "Зелёная", yellow: "Жёлтая", blue: "Синяя" }[mcol] || "Миф";
      const outcomeHtml = ev.outcome_ru ? `<div class="ep-outcome"><strong>Результат:</strong> ${esc(ev.outcome_ru)}</div>` : "";
      return {
        badge: `КАРТА МИФА · ${colRu.toUpperCase()}`,
        sheetCls: `ep-mythos-${mcol}`,
        html: `
          <div class="ep-card-box border-mythos-${esc(mcol)}">
            <div class="ep-kicker">${esc(ev.detail_ru || colRu)}</div>
            <div class="ep-title">${esc(ev.title_ru)}</div>
            ${fxTxt ? `<div class="ep-effect">${esc(fxTxt)}</div>` : ""}
            ${outcomeHtml}
          </div>
        `,
      };
    }

    if (ev.kind === "spell_card") {
      const spDef = state.cards && state.cards.spells && state.cards.spells[ev.card_id];
      const spDesc = spDef ? spDef.description_ru : "";
      const isFail = ev.theme === "bad";
      return {
        badge: isFail ? "ЗАКЛИНАНИЕ · ПРОВАЛ" : "ЗАКЛИНАНИЕ · УСПЕХ",
        sheetCls: isFail ? "ep-bad" : "ep-spell",
        html: `
          <div class="ep-card-box border-spell">
            <div class="ep-kicker">${esc(spDef ? spDef.subtitle : "Разыграно заклинание")}</div>
            <div class="ep-title">${esc(ev.title_ru)}</div>
            ${ev.detail_ru ? `<div class="ep-outcome"><strong>Итог:</strong> ${esc(ev.detail_ru)}</div>` : ""}
            ${spDesc ? `<div class="ep-effect">${esc(spDesc)}</div>` : ""}
          </div>
        `,
      };
    }

    if (ev.kind === "condition_card" || ev.kind === "condition_discarded" || ev.kind === "condition_check" || ev.kind === "condition_reckoned") {
      const cDef = ev.card_type === "conditions" && ev.card_id && state.cards && state.cards.conditions && state.cards.conditions[ev.card_id];
      const kindCls = cDef ? `ep-cond-${cDef.kind}` : (ev.theme === "good" ? "ep-good" : "ep-warn");
      const borderCls = cDef ? (cDef.kind === "boon" ? "border-good" : (cDef.kind === "obstacle" ? "border-warn" : "border-bad")) : (ev.theme === "good" ? "border-good" : "border-warn");
      let badgeTxt = "СОСТОЯНИЕ";
      if (ev.kind === "condition_card") badgeTxt = "ПОЛУЧЕНО СОСТОЯНИЕ";
      else if (ev.kind === "condition_discarded") badgeTxt = "СОСТОЯНИЕ СБРОШЕНО";
      else if (ev.kind === "condition_check") badgeTxt = ev.theme === "good" ? "ПРОВЕРКА СОСТОЯНИЯ · СБРОШЕНО" : "ПРОВЕРКА СОСТОЯНИЯ · НЕУСПЕХ";
      else if (ev.kind === "condition_reckoned") badgeTxt = "ПРОВЕРКА СОСТОЯНИЯ";
      const condTitle = cDef ? cDef.name_ru : ev.title_ru;
      const condSub = cDef ? `${cDef.subtitle} · ${ev.detail_ru}` : (ev.detail_ru || "");
      const condDesc = cDef ? cDef.description_ru : "";
      const condReck = (cDef && cDef.reckoning_ru) ? cDef.reckoning_ru : "";
      return {
        badge: badgeTxt,
        sheetCls: kindCls,
        html: `
          <div class="ep-card-box ${borderCls}">
            <div class="ep-kicker">${esc(ev.icon || "СОСТОЯНИЕ")}</div>
            <div class="ep-title">${esc(ev.title_ru)}</div>
            ${cDef && condTitle !== ev.title_ru ? `<div class="ep-sub">Карта: <strong>${esc(condTitle)}</strong></div>` : ""}
            ${ev.detail_ru ? `<div class="ep-outcome">${esc(ev.detail_ru)}</div>` : (condSub ? `<div class="ep-sub">${esc(condSub)}</div>` : "")}
            ${condDesc ? `<div class="ep-effect">${esc(condDesc)}</div>` : ""}
            ${condReck ? `<div class="ep-sub"><strong>Сброс / расплата:</strong> ${esc(condReck)}</div>` : ""}
          </div>
        `,
      };
    }

    if (ev.kind === "asset_gained" || ev.kind === "artifact_gained" || ev.kind === "spell_gained") {
      const cDef = ev.card_type && ev.card_id && state.cards && state.cards[ev.card_type] && state.cards[ev.card_type][ev.card_id];
      const isArt = ev.kind === "artifact_gained";
      const isSp = ev.kind === "spell_gained";
      const sheetCls = isArt ? "ep-artifact" : (isSp ? "ep-spell" : "ep-warn");
      const borderCls = isArt ? "border-artifact" : (isSp ? "border-spell" : "border-warn");
      const badgeTxt = isArt ? "ПОЛУЧЕН АРТЕФАКТ" : (isSp ? "ИЗУЧЕНО ЗАКЛИНАНИЕ" : "ПОЛУЧЕН АКТИВ");
      return {
        badge: badgeTxt,
        sheetCls,
        html: `
          <div class="ep-card-box ${borderCls}">
            <div class="ep-kicker">${esc(cDef ? cDef.subtitle : badgeTxt)}</div>
            <div class="ep-title">${esc(ev.title_ru)}</div>
            ${ev.detail_ru ? `<div class="ep-sub">${esc(ev.detail_ru)}</div>` : ""}
            ${cDef && cDef.description_ru ? `<div class="ep-effect">${esc(cDef.description_ru)}</div>` : ""}
          </div>
        `,
      };
    }

    if (ev.kind === "health" || ev.kind === "sanity" || ev.kind === "doom") {
      const bigCls = ev.theme === "bad" ? "bad" : (ev.theme === "warn" ? "warn" : "good");
      const sheetCls = ev.theme === "bad" ? "ep-bad" : (ev.theme === "warn" ? "ep-warn" : "ep-good");
      const borderCls = `border-${bigCls}`;
      const badgeTxt = ev.kind === "health" ? "ИЗМЕНЕНИЕ ЗДОРОВЬЯ" : (ev.kind === "sanity" ? "ИЗМЕНЕНИЕ РАССУДКА" : "БЕЗЫСХОДНОСТЬ");
      const parts = (ev.title_ru || "").match(/^(.*?)\s*([+-]\d+)\s*(\(.*\))$/);
      const mainLbl = parts ? parts[1] : (ev.title_ru || "");
      const deltaLbl = parts ? parts[2] : (ev.kind === "health" ? "❤" : (ev.kind === "sanity" ? "🧠" : "⚠"));
      const numsLbl = parts ? parts[3] : "";
      return {
        badge: badgeTxt,
        sheetCls,
        html: `
          <div class="ep-card-box ${borderCls}">
            <div class="ep-delta-hero">
              <div>
                <div class="ep-kicker">${esc(badgeTxt)}</div>
                <div class="ep-title">${esc(mainLbl)} ${numsLbl ? `<span class="ep-sub">${esc(numsLbl)}</span>` : ""}</div>
              </div>
              <span class="ep-delta-big ${bigCls}">${esc(deltaLbl)}</span>
            </div>
            ${ev.detail_ru ? `<div class="ep-outcome">Причина: ${esc(ev.detail_ru)}</div>` : ""}
          </div>
        `,
      };
    }

    if (ev.kind === "rest") {
      const checksHtml = (ev.checks && ev.checks.length)
        ? ev.checks.map((ch) => `
            <div class="ep-row-item ${esc(ch.theme || "warn")}">
              <div class="ep-row-title">${esc(ch.title_ru)}</div>
              ${ch.detail_ru ? `<div class="ep-row-detail">${esc(ch.detail_ru)}</div>` : ""}
            </div>
          `).join("")
        : "";
      return {
        badge: "ОТДЫХ СЫЩИКА",
        sheetCls: "ep-good",
        html: `
          <div class="ep-card-box border-good">
            <div class="ep-kicker">ВОССТАНОВЛЕНИЕ</div>
            <div class="ep-title">${esc(ev.title_ru)}</div>
            ${ev.detail_ru ? `<div class="ep-outcome">${esc(ev.detail_ru)}</div>` : ""}
            ${checksHtml ? `<div class="ep-list">${checksHtml}</div>` : ""}
          </div>
        `,
      };
    }

    const isAwake = ev.kind === "awakened" || ev.kind === "inv_defeated" || ev.kind === "game_ended";
    const sheetCls = ev.theme === "bad" ? "ep-bad" : (ev.theme === "good" ? "ep-good" : "ep-warn");
    const borderCls = ev.theme === "bad" ? "border-bad" : (ev.theme === "good" ? "border-good" : "border-warn");
    return {
      badge: ev.icon || (isAwake ? "ВАЖНОЕ СОБЫТИЕ" : "СОБЫТИЕ"),
      sheetCls,
      html: `
        <div class="ep-card-box ${borderCls}">
          <div class="ep-title">${esc(ev.title_ru)}</div>
          ${ev.detail_ru ? `<div class="ep-effect">${esc(ev.detail_ru)}</div>` : ""}
        </div>
      `,
    };
  }

  function renderBatchSummaryPopupContent(ev) {
    const rows = (ev.items || []).map((it) => {
      if (it.kind === "mythos_card") {
        const mcol = it.mythos_color || "yellow";
        const fx = (it.effects_ru && it.effects_ru.length) ? it.effects_ru.join(" ") : "";
        return `<div class="ep-row-item clickable-card" style="border-left-color:${mcol === "green" ? "#4fc47a" : (mcol === "blue" ? "#5fa0f2" : "#e0b04f")}" data-card-type="mythos" data-card-id="${esc(it.card_id)}">
          <div class="ep-row-title">🃏 ${esc(it.title_ru)} <span class="muted small">(${esc(it.detail_ru || "")})</span></div>
          ${fx ? `<div class="ep-row-detail">${esc(fx)}</div>` : ""}
        </div>`;
      }
      const clickAttr = (it.card_type && it.card_id) ? `data-card-type="${esc(it.card_type)}" data-card-id="${esc(it.card_id)}"` : "";
      return `<div class="ep-row-item ${esc(it.theme || "")}${clickAttr ? " clickable-card" : ""}" ${clickAttr}>
        <div class="ep-row-title">${esc(it.title_ru)}</div>
        ${it.detail_ru ? `<div class="ep-row-detail">${esc(it.detail_ru)}</div>` : ""}
      </div>`;
    }).join("");
    return {
      badge: `СОБЫТИЯ ХОДА (${(ev.items || []).length})`,
      sheetCls: "ep-warn",
      html: `
        <div class="ep-title" style="font-size:16px">Что произошло за этот ход</div>
        <div class="ep-list">${rows}</div>
      `,
    };
  }

  function renderCurrentEventPopup() {
    const m = $("eventPopupModal");
    if (!m) return;
    if (!state.eventQueue.length) {
      m.classList.add("hidden");
      return;
    }
    const ev = state.eventQueue[0];
    const total = state.eventQueue.length;
    const rendered = ev.kind === "batch_summary"
      ? renderBatchSummaryPopupContent(ev)
      : renderSingleEventPopupContent(ev);

    const sheet = $("eventPopupSheet");
    sheet.className = `modal-sheet event-popup-sheet ${rendered.sheetCls || ""}`;
    $("eventPopupBadge").textContent = rendered.badge || "СОБЫТИЕ";

    const counterEl = $("eventPopupCounter");
    if (total > 1) {
      counterEl.textContent = `Ещё ${total - 1} в очереди`;
      counterEl.classList.remove("hidden");
    } else {
      counterEl.classList.add("hidden");
    }

    $("eventPopupBody").innerHTML = rendered.html;
    bindCardInspectors($("eventPopupBody"));

    const cardBtn = $("btnEventPopupCard");
    if (ev.card_type && ev.card_id && ev.kind !== "batch_summary") {
      cardBtn.classList.remove("hidden");
      cardBtn.onclick = () => showCardModal(ev.card_type, ev.card_id, ev.card_copies || "");
    } else {
      cardBtn.classList.add("hidden");
      cardBtn.onclick = null;
    }

    const skipAllBtn = $("btnEventPopupSkipAll");
    if (total > 1) skipAllBtn.classList.remove("hidden");
    else skipAllBtn.classList.add("hidden");

    $("btnEventPopupOk").textContent = total > 1 ? "ОК (далее)" : "ОК";
    m.classList.remove("hidden");
  }

  function appendLogLines(lines, reset = false) {
    if (reset) state.fullLog = [];
    if (Array.isArray(lines) && lines.length) {
      state.fullLog.push(...lines);
      if (state.fullLog.length > 500) state.fullLog = state.fullLog.slice(-500);
    }
  }

  function appendVisualEvents(evs, reset = false) {
    if (reset) {
      state.recentVisualEvents = [];
      closeEventPopupAll();
    }
    if (Array.isArray(evs) && evs.length) {
      const tagged = evs.map((e, idx) => ({ ...e, _fresh: !reset && idx >= evs.length - 4 }));
      // Newest events at the very front
      state.recentVisualEvents = [...tagged.reverse(), ...state.recentVisualEvents].slice(0, 16);
      if (!reset) enqueueEventPopups(evs);
    }
  }

  async function refreshState(resetLog = false) {
    const data = await api("/api/state");
    state.game = data.game;
    appendLogLines(data.game.new_log, resetLog);
    appendVisualEvents(data.game.new_visual_events, resetLog);
    if (!$("mapModal").classList.contains("hidden")) {
      await refreshMap();
    }
    renderAll();
  }

  async function refreshMap() {
    const data = await api("/api/map");
    state.map = data.map;
    if (!state.selectedLocId && state.map && state.map.current_location) {
      state.selectedLocId = state.map.current_location.id;
    }
    renderMapModal();
  }

  async function sendAnswer(reply) {
    try {
      const data = await api("/api/answer", {
        method: "POST",
        body: JSON.stringify({ reply }),
      });
      state.rerollMode = null;
      state.game = data.game;
      appendLogLines(data.game.new_log);
      appendVisualEvents(data.game.new_visual_events);
      renderAll();
    } catch (e) {
      showToast(e.message);
    }
  }

  async function botAction(endpoint) {
    try {
      const data = await api(endpoint, { method: "POST", body: "{}" });
      state.rerollMode = null;
      state.game = data.game;
      appendLogLines(data.game.new_log);
      appendVisualEvents(data.game.new_visual_events);
      renderAll();
    } catch (e) {
      showToast(e.message);
    }
  }

  function renderAll() {
    if (!state.game) return;
    hideCardTooltip();
    renderHud();
    renderDoomPanel();
    renderBoardStrip();
    renderInvestigators();
    renderActionPanel();
    renderEventFeed();
    renderLog();
  }

  function renderHud() {
    const g = state.game;
    $("hudPills").innerHTML = `
      <span class="hud-pill">Раунд <strong>${g.round_number}</strong></span>
      <span class="hud-pill">${esc(g.phase_ru)}</span>
      <span class="hud-pill"><span class="omen-dot omen-${esc(g.omen)}"></span>${esc(g.omen_ru)}</span>
      <span class="hud-pill">${esc(g.difficulty_ru)}</span>
    `;
    $("phaseBadge").textContent = g.finished ? "Партия завершена" : `Фаза: ${g.phase_ru}`;
  }

  function renderDoomPanel() {
    const g = state.game;
    const pct = Math.min(100, Math.round((g.doom / Math.max(1, g.max_doom)) * 100));
    const ancExtra = g.ancient_id === "cthulhu" ? `<span>Жетоны Древнего: <strong>${g.elder_tokens_on_ancient}</strong></span>` : "";
    $("doomPanel").innerHTML = `
      <div class="doom-top">
        <div class="doom-title clickable-card" data-card-type="ancients" data-card-id="${esc(g.ancient_id)}">Древний: ${esc(g.ancient_name_ru)} <span class="muted small">[карточка]</span></div>
        <div class="doom-num">Безысходность ${g.doom} / ${g.max_doom}</div>
      </div>
      <div class="doom-track"><div class="doom-fill" style="width:${pct}%"></div></div>
      <div class="doom-meta">
        <span>Тайны: <strong>${g.mysteries_solved_count} / ${g.mysteries_to_win}</strong></span>
        <span>Жетон Древних (знамение): <strong>${g.elder_tokens_on_omen}</strong></span>
        ${ancExtra}
        <span>Врата: <strong>${g.gates.length}</strong></span>
        <span>Монстры: <strong>${g.monsters.length} / ${g.monster_limit}</strong></span>
      </div>
    `;
    bindCardInspectors($("doomPanel"));
  }

  function renderBoardStrip() {
    const g = state.game;
    const m = g.active_mystery;
    let mystHtml = "";
    if (m) {
      const curProg = m.current_tokens ?? Math.max(m.elder_tokens, m.clue_tokens, m.counter_tokens);
      const progTag = `<span class="badge ${curProg >= m.tokens_needed ? "badge-teal" : "badge-gold"}">Прогресс: ${curProg} / ${m.tokens_needed}</span>`;
      const mapBtn = m.target_map_location
        ? `<button class="btn btn-sm ${m.investigator_at_target ? "btn-gold" : "btn-ghost"}" id="btnShowMystOnMap" data-myst-loc="${esc(m.target_map_location)}" type="button">На карту: ${esc(m.target_map_location_ru)}</button>`
        : "";
      const hereNote = m.investigator_at_target && m.token_location_ru
        ? `<div style="color:#9ce6da;font-weight:700;font-size:13px">Вы в целевой локации тайны (${esc(m.token_location_ru)})! Ищите контакт тайны в фазе контактов.</div>`
        : "";
      mystHtml = `
        <div class="mystery-card">
          <div class="myst-head">
            <div class="clickable-card" data-card-type="mystery" data-card-id="${esc(m.id)}"><strong>Активная тайна:</strong> ${esc(m.title_ru)} <span class="muted">(${esc(m.id)})</span></div>
            ${progTag}
          </div>
          ${m.token_location_ru ? `<div>Целевая локация: <strong>${esc(m.token_location_ru)}</strong></div>` : ""}
          ${m.how_to_solve_ru ? `<div class="myst-step">Как разгадать: ${esc(m.how_to_solve_ru)}</div>` : ""}
          ${m.live_hint_ru ? `<div class="myst-hint">Подсказка: ${esc(m.live_hint_ru)}</div>` : ""}
          ${hereNote}
          ${mapBtn ? `<div>${mapBtn}</div>` : ""}
        </div>
      `;
    } else {
      mystHtml = `<div class="muted">Все доступные тайны Древнего разгаданы.</div>`;
    }

    let rumorHtml = "";
    if (g.rumor) {
      const r = g.rumor;
      const locBtn = r.location
        ? `<button class="btn btn-sm ${r.investigator_at_rumor_loc ? "btn-gold" : "btn-danger"}" id="btnShowRumorOnMap" data-rumor-loc="${esc(r.location)}" type="button">На карту: ${esc(r.location_ru)}</button>`
        : "";
      const gateBanTag = r.gate_close_forbidden
        ? `<span class="badge badge-red">ВРАТА НЕЛЬЗЯ ЗАКРЫВАТЬ</span>`
        : `<span class="badge badge-gold">АКТИВНЫЙ СЛУХ</span>`;
      const clueWarn = r.clues_needed > 0 && !r.inv_has_enough_clues
        ? `<div class="rumor-warn">Внимание: для закрытия слуха нужно улик: ${r.clues_needed} (сейчас у активного сыщика меньше).</div>`
        : "";
      const hereHint = r.investigator_at_rumor_loc
        ? `<div class="rumor-step" style="color:#9ce6da;font-weight:700">Вы в локации слуха (${esc(r.location_ru)})! Выберите контакт слуха в панели решений ниже.</div>`
        : "";
      rumorHtml = `
        <div class="rumor-alert ${r.gate_close_forbidden ? "danger" : ""}">
          <div class="rumor-head">
            <div class="clickable-card" data-card-type="rumor" data-card-id="${esc(r.id)}"><strong>Слух: ${esc(r.name_ru)}</strong> <span class="muted">(${esc(r.id)}, осталось жетонов Древних: <strong>${r.tokens}</strong>)</span></div>
            ${gateBanTag}
          </div>
          ${r.location_ru ? `<div>Локация слуха: <strong>${esc(r.location_ru)}</strong></div>` : ""}
          ${r.how_to_solve_ru ? `<div class="rumor-step">Как закрыть: ${esc(r.how_to_solve_ru)}</div>` : ""}
          ${r.effect_ru ? `<div class="muted small">${esc(r.effect_ru)}</div>` : ""}
          ${clueWarn}
          ${hereHint}
          <div>${locBtn}</div>
        </div>
      `;
    }

    const gatesHtml = g.gates.length
      ? `<span>Врата: ${g.gates.map((x) => `<strong>${esc(x.location_ru)}</strong> (${esc(x.omen_ru)})`).join(", ")}</span>`
      : `<span class="muted">Открытых врат нет</span>`;

    const monsHtml = g.monsters.length
      ? `<span>Монстры: ${g.monsters.map((x) => `<span class="clickable-card" data-card-type="monsters" data-card-id="${esc(x.monster_id)}">${esc(x.name_ru)}</span> (${esc(x.location_ru)}, ст.${x.toughness_left})`).join(", ")}</span>`
      : `<span class="muted">Монстров на поле нет</span>`;

    $("boardStrip").innerHTML = `
      ${mystHtml}
      ${rumorHtml}
      <div class="board-row">${gatesHtml}</div>
      <div class="board-row">${monsHtml}</div>
      <div class="board-row">
        <span>Улики на поле: <strong>${g.clues_on_board_count}</strong></span>
        <span>Экспедиция: <strong>${esc(g.expedition_location_ru)}</strong></span>
      </div>
    `;
    bindCardInspectors($("boardStrip"));
    if ($("btnShowRumorOnMap")) {
      $("btnShowRumorOnMap").addEventListener("click", () => {
        openMapModal($("btnShowRumorOnMap").dataset.rumorLoc);
      });
    }
    if ($("btnShowMystOnMap")) {
      $("btnShowMystOnMap").addEventListener("click", () => {
        openMapModal($("btnShowMystOnMap").dataset.mystLoc);
      });
    }
  }

  function renderInvestigators() {
    const g = state.game;
    const grid = $("investigatorsGrid");
    grid.className = "investigators-grid" + (g.investigators.length > 1 ? " multi" : "");
    grid.innerHTML = g.investigators.map((inv) => {
      const hpPct = Math.round((inv.hp / Math.max(1, inv.max_hp)) * 100);
      const sanPct = Math.round((inv.sanity / Math.max(1, inv.max_sanity)) * 100);
      const badges = [];
      if (inv.is_lead) badges.push(`<span class="badge badge-gold">Ведущий</span>`);
      if (g.investigators.length > 1 && inv.is_active && !g.finished) badges.push(`<span class="badge badge-teal">Активен</span>`);

      const skillsHtml = ["lore", "influence", "observation", "strength", "will"].map((sk) => {
        const s = inv.skills[sk];
        return `<div class="skill-pill" title="${esc(s.name_ru)}: база ${s.base}${s.bonus ? ` + улучшение ${s.bonus}` : ""}">
          <span class="skill-name">${esc(s.name_ru.slice(0, 4))}</span>
          <span class="skill-val">${s.total}${s.bonus ? `<span class="skill-bonus">+${s.bonus}</span>` : ""}</span>
        </div>`;
      }).join("");

      const chips = [];
      chips.push(`<span class="chip chip-clue clickable-card" data-card-type="rule" data-card-id="clues">Улики: ${inv.clues.length}${inv.clues.length ? ` (${esc(inv.clues.join(", "))})` : ""}</span>`);
      chips.push(`<span class="chip chip-focus clickable-card" data-card-type="rule" data-card-id="focus">Фокус: ${inv.focus} (отдых)</span>`);
      if (inv.tickets.length) chips.push(`<span class="chip">Билеты: ${inv.tickets.map((t) => (t === "train" ? "поезд" : "корабль")).join(", ")}</span>`);

      const condMap = new Map();
      inv.conditions.forEach((c) => {
        const key = `${c.id}|${c.kind}`;
        if (!condMap.has(key)) condMap.set(key, { id: c.id, name_ru: c.name_ru, kind: c.kind, count: 0 });
        condMap.get(key).count += 1;
      });
      condMap.forEach((c) => {
        const cnt = c.count > 1 ? ` ×${c.count}` : "";
        chips.push(`<span class="chip chip-${esc(c.kind)} clickable-card" data-card-type="conditions" data-card-id="${esc(c.id)}">${esc(c.name_ru)}${cnt}</span>`);
      });

      const pushGrouped = (items, cls, cardType, showUsed = false) => {
        const map = new Map();
        items.forEach((it) => {
          const usedKey = showUsed && it.used ? "1" : "0";
          const key = `${it.name_ru}|${usedKey}`;
          if (!map.has(key)) map.set(key, { name_ru: it.name_ru, ids: [], used: !!it.used });
          map.get(key).ids.push(it.id);
        });
        map.forEach((grp) => {
          const cnt = grp.ids.length > 1 ? ` ×${grp.ids.length}` : "";
          const usedTxt = grp.used ? " (исп.)" : "";
          const usedCls = grp.used ? " used" : "";
          const copiesAttr = grp.ids.length > 1 ? `data-card-copies="${esc(grp.ids.join(","))}"` : "";
          chips.push(`<span class="chip ${cls}${usedCls} clickable-card" data-card-type="${cardType}" data-card-id="${esc(grp.ids[0])}" ${copiesAttr}>${esc(grp.name_ru)}${cnt}${usedTxt}</span>`);
        });
      };
      pushGrouped(inv.assets, "chip-asset", "assets", false);
      pushGrouped(inv.artifacts, "chip-artifact", "artifacts", false);
      pushGrouped(inv.spells, "chip-spell", "spells", true);

      return `
        <article class="inv-card ${inv.is_active && !g.finished ? "active-inv" : ""}">
          <div class="inv-head">
            <div>
              <div class="inv-name clickable-card" data-card-type="investigators" data-card-id="${esc(inv.id)}">${esc(inv.name_ru)}</div>
              <div class="inv-title">${esc(inv.title_ru)} ${badges.join(" ")}</div>
            </div>
            <div class="inv-loc">${esc(inv.location_ru)}</div>
          </div>
          <div class="bars-row">
            <div class="stat-bar-box">
              <div class="stat-bar-head"><span>Здоровье</span><strong>${inv.hp}/${inv.max_hp}</strong></div>
              <div class="mini-bar"><div class="mini-fill fill-hp" style="width:${hpPct}%"></div></div>
            </div>
            <div class="stat-bar-box">
              <div class="stat-bar-head"><span>Рассудок</span><strong>${inv.sanity}/${inv.max_sanity}</strong></div>
              <div class="mini-bar"><div class="mini-fill fill-san" style="width:${sanPct}%"></div></div>
            </div>
          </div>
          <div class="skills-row">${skillsHtml}</div>
          <div class="chips-wrap">${chips.join("")}</div>
        </article>
      `;
    }).join("");
    bindCardInspectors(grid);
  }

  function optionTag(opt) {
    const id = opt.id;
    if (id === "MOVE") return "ХОД";
    if (id === "REST") return "ОТДЫХ";
    if (id === "PREPARE_FOR_TRAVEL") return "БИЛЕТ";
    if (id === "ACQUIRE_ASSET") return "АКТИВ";
    if (id === "CAST_SPELL" || id.startsWith("CAST_")) return "МАГИЯ";
    if (id === "SPECIAL_ACTION" || id === "CREDIT") return "СПЕЦ";
    if (id === "SKIP_ACTIONS") return "ПРОПУСК";
    if (id.startsWith("CONTACT_OTHER_WORLD")) return "ВРАТА";
    if (id.startsWith("CONTACT_MYSTERY")) return "ТАЙНА";
    if (id.startsWith("CONTACT_RESEARCH")) return "УЛИКА";
    if (id.startsWith("CONTACT_RUMOR")) return "СЛУХ";
    if (id.startsWith("CONTACT_EXPEDITION")) return "ЭКСП";
    if (id.startsWith("CONTACT_LOCATION")) return "ЛОК";
    if (id === "CANCEL" || id === "DONE" || id === "SKIP") return "НАЗАД";
    if (id === "TRADE") return "ОБМЕН";
    if (id === "KEEP" || id === "STAY") return "ОСТАТЬСЯ";
    return "";
  }

  function diePipsHtml(val) {
    const map = {
      1: [4],
      2: [0, 8],
      3: [0, 4, 8],
      4: [0, 2, 6, 8],
      5: [0, 2, 4, 6, 8],
      6: [0, 2, 3, 5, 6, 8],
    };
    const set = new Set(map[val] || []);
    let html = "";
    for (let i = 0; i < 9; i++) html += `<span class="pip ${set.has(i) ? "on" : ""}"></span>`;
    return html;
  }

  function renderActionPanel() {
    const g = state.game;
    const body = $("actionBody");
    const footer = $("actionFooter");
    const turnWho = $("actionTurnWho");
    const badge = $("actionBadge");
    const activeInv = g.investigators[g.active_investigator_index] || g.investigators[0];
    turnWho.textContent = g.finished ? "" : (g.investigators.length > 1 ? activeInv.name_ru : activeInv.location_ru);

    if (g.finished || !g.current_ask) {
      badge.textContent = "Итог";
      badge.className = "badge badge-gold";
      const won = g.status === "won";
      body.innerHTML = `
        <div class="end-banner ${won ? "won" : "defeat"}">
          <div class="end-title">${won ? "ПОБЕДА!" : "ПОРАЖЕНИЕ"}</div>
          <p>${esc(g.end_reason_ru)}</p>
          <p class="muted small">Раунд ${g.round_number} · Разгадано тайн: ${g.mysteries_solved_count}/${g.mysteries_to_win}</p>
          <button class="btn btn-gold" id="btnEndNew" type="button" style="margin-top:8px">Начать новую партию</button>
        </div>
      `;
      footer.classList.add("hidden");
      $("btnEndNew").addEventListener("click", openSetupModal);
      return;
    }

    footer.classList.remove("hidden");
    const ask = g.current_ask;

    if (ask.kind === "choice") {
      badge.textContent = ask.choice_kind === "action" ? "Фаза действий" : "Выбор";
      badge.className = "badge badge-gold";
      const isMove = ask.choice_kind === "move";
      body.innerHTML = `
        <p class="action-prompt">${esc(ask.prompt_ru)}</p>
        <div class="choice-buttons">
          ${ask.options.map((o, i) => {
            const tag = optionTag(o);
            return `<button class="btn choice-btn ${i === 0 && ask.choice_kind === "action" ? "btn-gold" : ""}" data-opt-idx="${i}" type="button">
              ${tag ? `<span class="choice-tag">${tag}</span>` : ""}
              <span>${esc(o.label_ru)}</span>
            </button>`;
          }).join("")}
        </div>
        ${isMove ? `<div style="margin-top:8px"><button class="btn btn-ghost btn-sm" id="btnMapInline" type="button">Открыть карту мира для выбора пути</button></div>` : ""}
      `;
      body.querySelectorAll("[data-opt-idx]").forEach((btn) => {
        btn.addEventListener("click", () => sendAnswer(ask.options[Number(btn.dataset.optIdx)].id));
      });
      if ($("btnMapInline")) $("btnMapInline").addEventListener("click", openMapModal);
      return;
    }

    if (ask.kind === "yes_no") {
      badge.textContent = "Решение";
      badge.className = "badge badge-teal";
      body.innerHTML = `
        <p class="action-prompt">${esc(ask.prompt_ru)}</p>
        <div class="yesno-grid">
          <button class="btn btn-gold" id="btnYes" type="button">${esc(ask.yes_label_ru)}</button>
          <button class="btn btn-ghost" id="btnNo" type="button">${esc(ask.no_label_ru)}</button>
        </div>
      `;
      $("btnYes").addEventListener("click", () => sendAnswer(true));
      $("btnNo").addEventListener("click", () => sendAnswer(false));
      return;
    }

    if (ask.kind === "reroll_die") {
      badge.textContent = "Переброс кубика";
      badge.className = "badge badge-red";
      const canFree = Boolean(ask.free_reroll_source);
      const hasMode = state.rerollMode && (
        (state.rerollMode === "free" && canFree) ||
        (state.rerollMode === "clue" && ask.clues_count > 0)
      );
      if (!hasMode) {
        if (canFree) state.rerollMode = "free";
        else if (ask.clues_count > 0) state.rerollMode = "clue";
        else state.rerollMode = null;
      }

      const modeLabel = state.rerollMode === "free"
        ? `Нажмите на кубик для бесплатного переброса (${ask.free_reroll_source})`
        : state.rerollMode === "clue"
          ? "Нажмите на неудачный кубик, чтобы перебросить его за 1 улику"
          : "";

      const brkHtml = ask.dice_breakdown_ru
        ? `<div class="muted small" style="margin-top:4px">Расчёт: <strong>${esc(ask.dice_breakdown_ru)}</strong></div>`
        : "";
      body.innerHTML = `
        <p class="action-prompt">${esc(ask.prompt_ru)}</p>
        ${brkHtml}
        <div class="dice-tray">
          ${ask.rolls.map((val, idx) => {
            const isSucc = ask.success_faces.includes(val);
            return `<button class="die ${isSucc ? "success" : "fail"}" data-die-idx="${idx}" title="Кубик #${idx + 1}: ${val} (${isSucc ? "успех" : "провал"})" type="button">
              ${diePipsHtml(val)}
            </button>`;
          }).join("")}
        </div>
        <div class="reroll-tools">
          ${canFree ? `<button class="btn btn-ghost btn-sm ${state.rerollMode === "free" ? "reroll-mode-active" : ""}" data-mode="free" type="button">Бесплатно (${esc(ask.free_reroll_source)})</button>` : ""}
          ${ask.clues_count > 0 ? `<button class="btn btn-ghost btn-sm ${state.rerollMode === "clue" ? "reroll-mode-active" : ""}" data-mode="clue" type="button">Улика (${ask.clues_count})</button>` : ""}
          ${ask.can_cigarette_case ? `<button class="btn btn-ghost btn-sm" id="btnCigCase" type="button">Сбросить Портсигар (+1 кубик)</button>` : ""}
        </div>
        ${modeLabel ? `<p class="muted small" style="margin:4px 0 8px">${esc(modeLabel)}</p>` : ""}
        <button class="btn btn-gold" id="btnAcceptRoll" type="button" style="width:100%">Принять результат проверки</button>
      `;

      body.querySelectorAll("[data-mode]").forEach((b) => {
        b.addEventListener("click", () => {
          state.rerollMode = b.dataset.mode;
          renderActionPanel();
        });
      });
      body.querySelectorAll("[data-die-idx]").forEach((dieBtn) => {
        dieBtn.addEventListener("click", () => {
          if (!state.rerollMode) return;
          sendAnswer([state.rerollMode, Number(dieBtn.dataset.dieIdx)]);
        });
      });
      if ($("btnCigCase")) $("btnCigCase").addEventListener("click", () => sendAnswer("cigarette_case"));
      $("btnAcceptRoll").addEventListener("click", () => sendAnswer("accept_fail"));
    }
  }

  function renderEventFeed() {
    const feed = $("eventFeed");
    const hint = $("feedHint");
    if (!feed) return;
    const evs = state.recentVisualEvents || [];
    if (!evs.length) {
      hint.textContent = "";
      feed.innerHTML = `<div class="muted small" style="padding:4px 2px">Здесь будут появляться разыгранные карты Мифа и заклинаний, изменения здоровья, рассудка, состояния и другие события сыщика.</div>`;
      return;
    }
    hint.textContent = "нажмите на карту";
    feed.innerHTML = evs.slice(0, 12).map((ev) => {
      const freshCls = ev._fresh ? " ev-new" : "";
      if (ev.kind === "mythos_card") {
        const mcol = ev.mythos_color || "yellow";
        const cardDef = state.cards && state.cards.mythos && state.cards.mythos[ev.card_id];
        let fxLines = [];
        if (ev.effects_ru && ev.effects_ru.length) fxLines = ev.effects_ru;
        else if (cardDef && cardDef.effects_ru && cardDef.effects_ru.length) fxLines = cardDef.effects_ru;
        const fxHtml = fxLines.length ? `<div class="ev-mythos-fx">${esc(fxLines.join(" "))}</div>` : "";
        return `<div class="ev-mythos-card mythos-${esc(mcol)}${freshCls}" data-card-type="mythos" data-card-id="${esc(ev.card_id)}">
          <div class="ev-mythos-head">
            <span>КАРТА МИФА · ${esc(ev.detail_ru)}</span>
            <span>карточка</span>
          </div>
          <div class="ev-mythos-title">${esc(ev.title_ru)}</div>
          ${fxHtml}
        </div>`;
      }
      if (ev.kind === "spell_card") {
        const spDef = state.cards && state.cards.spells && state.cards.spells[ev.card_id];
        const spDesc = spDef ? spDef.description_ru : ev.detail_ru;
        const failCls = ev.theme === "bad" ? " spell-fail" : "";
        return `<div class="ev-spell-card${failCls}${freshCls}" data-card-type="spells" data-card-id="${esc(ev.card_id)}">
          <div class="ev-mythos-head" style="color:#b2dcf8">
            <span>ЗАКЛИНАНИЕ · ${esc(ev.theme === "bad" ? "ПРОВАЛ" : "УСПЕХ")}</span>
            <span>карточка</span>
          </div>
          <div class="ev-mythos-title">${esc(ev.title_ru)}</div>
          <div class="ev-mythos-desc">${esc(ev.detail_ru)}</div>
          ${spDesc && spDesc !== ev.detail_ru ? `<div class="ev-mythos-fx">${esc(spDesc)}</div>` : ""}
        </div>`;
      }
      const clickAttrs = ev.card_type && ev.card_id
        ? `data-card-type="${esc(ev.card_type)}" data-card-id="${esc(ev.card_id)}" style="cursor:pointer"`
        : "";
      return `<div class="ev-item ${esc(ev.theme || "")}${ev.card_type ? " clickable-card" : ""}${freshCls}" ${clickAttrs}>
        <span class="ev-tag">${esc(ev.icon || "СОБЫТ.")}</span>
        <div class="ev-body">
          <div class="ev-title">${esc(ev.title_ru)}</div>
          ${ev.detail_ru ? `<div class="ev-detail">${esc(ev.detail_ru)}</div>` : ""}
        </div>
      </div>`;
    }).join("");
    feed.scrollTop = 0;
    bindCardInspectors(feed);
  }

  function renderLog() {
    const list = $("logList");
    const logFileEl = $("logFileName");
    if (logFileEl && state.game) {
      logFileEl.textContent = state.game.log_file ? "автосейв в logs/" : "";
      logFileEl.title = state.game.log_file ? `Файл: logs/${state.game.log_file}` : "";
    }
    const lines = state.logNewestFirst ? [...state.fullLog].reverse() : state.fullLog;
    list.innerHTML = lines.map((line) => {
      let cls = "log-line";
      if (line.startsWith("===")) cls += " log-round";
      else if (line.includes("ПОБЕДА") || line.includes("ТАЙНА РАЗГАДАНА")) cls += " log-win";
      else if (line.includes("ПОРАЖЕНИЕ") || line.includes("выбыл") || line.includes("пробудился")) cls += " log-loss";
      else if (line.includes("улик") || line.includes("Улика")) cls += " log-clue";
      else if (line.includes("Врата") || line.includes("врата")) cls += " log-gate";
      // Make Mythos card IDs inside chronicle lines clickable!
      const mMyth = line.match(/Карта Мифа: «([^»]+)» \(([^,]+),/);
      if (mMyth && state.cards && state.cards.mythos && state.cards.mythos[mMyth[2]]) {
        const cid = mMyth[2];
        const safe = esc(line);
        return `<div class="${cls} clickable-card" data-card-type="mythos" data-card-id="${esc(cid)}">${safe}</div>`;
      }
      return `<div class="${cls}">${esc(line)}</div>`;
    }).join("");
    bindCardInspectors(list);
  }

  // --- World Map Modal ---
  // --- World Map Modal (Geographic SVG Board + List) ---
  const SHORT_NAMES_RU = {
    location01: "Аляска", location02: "Тихий ок. (З)", location03: "Юж. Тих. ок.",
    location04: "Сев.-Зап. глушь", location05: "Сред. Запад", location06: "Центр. Ам.",
    location07: "Панама", location08: "Кариб. море", location09: "Гренландия",
    location10: "Зап. Африка", location11: "Юж. Атл.", location12: "Море Уэдд.",
    location13: "Сев. море", location14: "Вост. Европа", location15: "Юж. Африка",
    location16: "Зап. Сибирь", location17: "Индия", location18: "Инд. океан",
    location19: "Дальн. Восток", location20: "Юго-Вост. Азия", location21: "Австр. глушь",
    rome: "Рим", london: "Лондон", istanbul: "Стамбул", buenosaires: "Буэнос-Айрес",
    arkham: "Аркхэм", sanfrancisco: "Сан-Франциско", antarctica: "Антарктика",
    tunguska: "Тунгуска", tokyo: "Токио", pyramids: "Пирамиды", himalayas: "Гималаи",
    africa: "Сердце Африки", sydney: "Сидней", amazon: "Амазонка", shanghai: "Шанхай",
  };

  const PORTAL_STROKE = { red: "#e0625e", blue: "#5ca0f2", green: "#52c47a" };
  const PORTAL_FILL = { red: "#2d191e", blue: "#14233d", green: "#122b20" };
  const PORTAL_BADGE_BG = { green: "#2f9e5b", blue: "#3b7dd8", red: "#cc4545" };
  const PORTAL_SHORT = { green: "зел", blue: "син", red: "крс" };

  function openMapModal(focusLocId = null) {
    if (focusLocId) {
      state.selectedLocId = focusLocId;
      state.mapFilter = "all";
      $("mapTabs").querySelectorAll("[data-space]").forEach((x) => x.classList.toggle("active", x.dataset.space === "all"));
    }
    $("mapModal").classList.remove("hidden");
    refreshMap().catch((e) => showToast(e.message));
  }

  function renderSvgWorldMap(m, selLoc) {
    const allLocs = [...m.cities, ...m.wilds, ...m.seas];
    const byId = {};
    allLocs.forEach((l) => { byId[l.id] = l; });

    // Highlight edges along shortest route from current location to selected target
    const pathEdgeKeys = new Set();
    if (selLoc && selLoc.path_from_here && selLoc.path_from_here.length) {
      let prevId = m.current_location.id;
      selLoc.path_from_here.forEach((step) => {
        const a = prevId < step.id ? prevId : step.id;
        const b = prevId < step.id ? step.id : prevId;
        pathEdgeKeys.add(`${a}|${b}`);
        prevId = step.id;
      });
    }

    const roadColor = { train: "#e07a5f", ship: "#5fa8f5", uncharted: "#e2b857" };
    let roadsSvg = "";
    let highlightRoadsSvg = "";

    // Helper for broken off-map ocean links (just like the official Eldritch Horror board!)
    function renderBrokenOceanStub(loc, side, label, col, sw, isPath, pillPos = "below") {
      const stubLen = 24;
      const x1 = side === "left" ? Math.max(6, loc.x - 52 - stubLen) : Math.min(994, loc.x + 50);
      const x2 = side === "left" ? loc.x - 50 : Math.min(996, loc.x + 50 + stubLen);
      const hasMini = loc.gates.length || loc.monsters.length || loc.has_clue || loc.is_mystery_target || loc.is_expedition;
      let badgeY = loc.y + (loc.space === "city" ? 25 : 22) + (hasMini ? 18 : 0);
      if (pillPos === "above") badgeY = loc.y - (loc.space === "city" ? 23 : 21);
      const badgeW = Math.max(68, label.length * 6.2 + 12);
      const strokeDash = "4,3";
      const pillFill = isPath ? "rgba(94,242,200,0.22)" : "#0e1c30";
      const pillStroke = isPath ? "#5ef2c8" : "#3c74b8";
      const txtCol = isPath ? "#c8fff0" : "#9bc7f5";
      return `<g>
        <line x1="${x1}" y1="${loc.y}" x2="${x2}" y2="${loc.y}" stroke="${col}" stroke-width="${sw}" stroke-dasharray="${strokeDash}" stroke-linecap="round" opacity="${isPath ? 1 : 0.9}" />
        <rect x="${loc.x - badgeW / 2}" y="${badgeY - 8}" width="${badgeW}" height="15" rx="6" fill="${pillFill}" stroke="${pillStroke}" stroke-width="${isPath ? 1.8 : 1}" />
        <text x="${loc.x}" y="${badgeY + 2.5}" text-anchor="middle" font-size="9" font-weight="${isPath ? 800 : 600}" fill="${txtCol}">${esc(label)}</text>
      </g>`;
    }

    (m.roads || []).forEach((r) => {
      const a = byId[r.from];
      const b = byId[r.to];
      if (!a || !b) return;
      const key = r.from < r.to ? `${r.from}|${r.to}` : `${r.to}|${r.from}`;
      const isPath = pathEdgeKeys.has(key);
      const col = isPath ? "#5ef2c8" : (roadColor[r.route_type] || "#8f9db8");
      const sw = isPath ? 3.8 : 2.1;
      const dash = r.route_type === "uncharted" ? (isPath ? "7,4" : "5,4") : "";
      const op = isPath ? 1 : 0.85;

      if (r.wrap) {
        // Broken off-map ocean connections (just like the official Eldritch Horror game board)
        let stubHtml = "";
        if ((r.from === "location01" && r.to === "location19") || (r.from === "location19" && r.to === "location01")) {
          stubHtml =
            renderBrokenOceanStub(a, "left", "⇄ Дальн. Восток", col, sw, isPath, "below") +
            renderBrokenOceanStub(b, "right", "⇄ Аляска", col, sw, isPath, "above");
        } else if ((r.from === "location02" && r.to === "tokyo") || (r.from === "tokyo" && r.to === "location02")) {
          stubHtml =
            renderBrokenOceanStub(a, "left", "⇄ Токио", col, sw, isPath, "below") +
            renderBrokenOceanStub(b, "right", "⇄ Тих. ок. (З)", col, sw, isPath, "below");
        } else if ((r.from === "location03" && r.to === "sydney") || (r.from === "sydney" && r.to === "location03")) {
          stubHtml =
            renderBrokenOceanStub(a, "left", "⇄ Сидней", col, sw, isPath, "below") +
            renderBrokenOceanStub(b, "right", "⇄ Юж. Тих. ок.", col, sw, isPath, "below");
        } else {
          return;
        }
        if (isPath) highlightRoadsSvg += stubHtml;
        else roadsSvg += stubHtml;
        return;
      }

      const el = `<line x1="${a.x}" y1="${a.y}" x2="${b.x}" y2="${b.y}" stroke="${col}" stroke-width="${sw}" stroke-dasharray="${dash}" opacity="${op}" stroke-linecap="round" />`;
      if (isPath) highlightRoadsSvg += el;
      else roadsSvg += el;
    });

    let nodesSvg = "";
    allLocs.forEach((loc) => {
      const x = loc.x;
      const y = loc.y;
      const shortName = SHORT_NAMES_RU[loc.id] || loc.name_ru;
      const isSelected = selLoc && loc.id === selLoc.id;
      const isHere = loc.is_here;
      const isRumor = loc.is_rumor_target;
      const isNb = loc.is_neighbor;

      let shapeSvg = "";
      let strokeCol = "#4b5d7a";
      let fillCol = "#172236";
      let sw = 2;
      let textCol = "#e7ecf5";
      let w = 92, h = 28;

      if (loc.space === "city") {
        w = 96; h = 30;
        if (loc.portal_omen && PORTAL_STROKE[loc.portal_omen]) {
          strokeCol = PORTAL_STROKE[loc.portal_omen];
          fillCol = PORTAL_FILL[loc.portal_omen];
        } else {
          strokeCol = "#889cc0";
          fillCol = "#1b263b";
        }
      } else if (loc.space === "wild") {
        w = 88; h = 26;
        strokeCol = "#46a373";
        fillCol = "#122922";
      } else {
        w = 84; h = 26;
        strokeCol = "#4d96e8";
        fillCol = "#102440";
      }

      if (isRumor) {
        strokeCol = "#ff4f7b";
        fillCol = "#3d1525";
        sw = 3;
      } else if (isHere) {
        strokeCol = "#f2cf78";
        fillCol = "#3a2f16";
        sw = 3;
        textCol = "#fff6d6";
      } else if (isNb) {
        strokeCol = "#48b8a8";
        sw = 2.4;
      }

      if (loc.space === "city") {
        // Arch-topped city card like official game board
        shapeSvg = `<rect class="svg-shape" x="${x - w / 2}" y="${y - h / 2}" width="${w}" height="${h}" rx="8" fill="${fillCol}" stroke="${strokeCol}" stroke-width="${sw}" />`;
      } else if (loc.space === "wild") {
        // Octagonal / chamfered green wilderness token
        const hw = w / 2, hh = h / 2, c = 6;
        const pts = `${x - hw + c},${y - hh} ${x + hw - c},${y - hh} ${x + hw},${y} ${x + hw - c},${y + hh} ${x - hw + c},${y + hh} ${x - hw},${y}`;
        shapeSvg = `<polygon class="svg-shape" points="${pts}" fill="${fillCol}" stroke="${strokeCol}" stroke-width="${sw}" />`;
      } else {
        // Sea oval/pill wheel
        shapeSvg = `<rect class="svg-shape" x="${x - w / 2}" y="${y - h / 2}" width="${w}" height="${h}" rx="${h / 2}" fill="${fillCol}" stroke="${strokeCol}" stroke-width="${sw}" />`;
      }

      // Active badges placed cleanly around node without hiding the name
      let badgesSvg = "";
      if (isHere) {
        const invTag = loc.investigators.map((i) => i.first_name).join(",") || "ВЫ";
        const tw = Math.max(46, invTag.length * 7 + 12);
        badgesSvg += `<g transform="translate(${x}, ${y - h / 2 - 13})">
          <rect x="${-tw / 2}" y="-10" width="${tw}" height="17" rx="8" fill="#d8b25c" stroke="#fff0c2" stroke-width="1.2" />
          <text x="0" y="2" text-anchor="middle" font-size="10.5" font-weight="800" fill="#10141d">${esc(invTag)}</text>
        </g>`;
      } else if (loc.investigators.length) {
        const invTag = loc.investigators.map((i) => i.first_name).join(",");
        const tw = Math.max(46, invTag.length * 7 + 12);
        badgesSvg += `<g transform="translate(${x}, ${y - h / 2 - 13})">
          <rect x="${-tw / 2}" y="-10" width="${tw}" height="17" rx="8" fill="#d8b25c" stroke="#fff0c2" stroke-width="1.2" />
          <text x="0" y="2" text-anchor="middle" font-size="10" font-weight="800" fill="#10141d">${esc(invTag)}</text>
        </g>`;
      }

      if (isRumor) {
        badgesSvg += `<g transform="translate(${x + w / 2 - 4}, ${y - h / 2 - 8})">
          <rect x="-22" y="-9" width="44" height="15" rx="5" fill="#d92654" stroke="#ffd0dc" stroke-width="1" />
          <text x="0" y="2" text-anchor="middle" font-size="9.5" font-weight="800" fill="#fff">СЛУХ</text>
        </g>`;
      }

      // Bottom mini-markers row: Gate, Monster, Clue, Mystery, Expedition
      const mini = [];
      loc.gates.forEach((g) => {
        const bg = PORTAL_BADGE_BG[g.omen] || "#cc4545";
        mini.push({ txt: `В:${PORTAL_SHORT[g.omen] || g.omen.slice(0, 3)}`, w: 32, bg, fg: "#fff" });
      });
      if (loc.monsters.length) mini.push({ txt: `М:${loc.monsters.length}`, w: 24, bg: "#d97a29", fg: "#fff" });
      if (loc.has_clue) mini.push({ txt: "У", w: 17, bg: "#2b9e8f", fg: "#fff" });
      if (loc.is_mystery_target) mini.push({ txt: "ТАЙНА", w: 40, bg: "#8e52d9", fg: "#fff" });
      if (loc.is_expedition) mini.push({ txt: "ЭКСП", w: 34, bg: "#3d7cc9", fg: "#fff" });

      if (mini.length) {
        const totW = mini.reduce((acc, mIt) => acc + mIt.w + 3, -3);
        let mx = x - totW / 2;
        const my = y + h / 2 + 3;
        mini.forEach((mIt) => {
          badgesSvg += `<g transform="translate(${mx}, ${my})">
            <rect x="0" y="0" width="${mIt.w}" height="14" rx="4" fill="${mIt.bg}" stroke="#0b101a" stroke-width="1" />
            <text x="${mIt.w / 2}" y="10" text-anchor="middle" font-size="9" font-weight="700" fill="${mIt.fg}">${esc(mIt.txt)}</text>
          </g>`;
          mx += mIt.w + 3;
        });
      }

      nodesSvg += `<g class="svg-loc ${isSelected ? "selected" : ""}" data-svg-loc="${esc(loc.id)}" transform="translate(0,0)">
        <title>${esc(loc.name_ru)} (${esc(loc.space_ru)})</title>
        ${shapeSvg}
        <text x="${x}" y="${y + 4}" text-anchor="middle" font-size="10.5" font-weight="${isHere || isRumor ? 800 : 600}" fill="${textCol}" pointer-events="none">${esc(shortName)}</text>
        ${badgesSvg}
      </g>`;
    });

    return `
      <svg viewBox="0 0 1000 560" xmlns="http://www.w3.org/2000/svg">
        <!-- Subtle geographic continent backdrop -->
        <g opacity="0.16" fill="#5a759e" stroke="#7fa2cf" stroke-width="1.2">
          <!-- North America -->
          <path d="M40 115 L165 100 L280 115 L325 175 L275 255 L220 278 L150 255 L70 215 Z" />
          <!-- Greenland -->
          <path d="M295 85 L375 78 L362 142 L308 148 Z" />
          <!-- South America -->
          <path d="M242 345 L335 350 L382 415 L345 510 L295 495 L275 405 Z" />
          <!-- Europe -->
          <path d="M390 132 L535 118 L568 195 L490 248 L405 225 Z" />
          <!-- Africa -->
          <path d="M418 268 L568 255 L622 345 L580 482 L508 476 L422 348 Z" />
          <!-- Eurasia / Asia -->
          <path d="M545 125 L920 128 L952 275 L848 375 L725 342 L648 232 L555 208 Z" />
          <!-- Australia -->
          <path d="M835 385 L955 388 L958 498 L855 502 L825 442 Z" />
          <!-- Antarctica strip -->
          <path d="M330 518 L940 514 L940 556 L330 556 Z" />
        </g>
        <!-- Ocean watermarks -->
        <g fill="#456289" opacity="0.45" font-size="11" font-weight="700" letter-spacing="2">
          <text x="64" y="372" text-anchor="middle">ТИХИЙ ОКЕАН</text>
          <text x="394" y="382" text-anchor="middle">АТЛАНТИКА</text>
          <text x="728" y="402" text-anchor="middle">ИНДИЙСКИЙ ОКЕАН</text>
        </g>
        <!-- Roads: base + highlighted path -->
        <g>${roadsSvg}</g>
        <g>${highlightRoadsSvg}</g>
        <!-- 36 Location Nodes -->
        <g>${nodesSvg}</g>
      </svg>
    `;
  }

  function applyMapZoom() {
    const wrap = $("mapSvgWrap");
    if (!wrap) return;
    const pct = Math.round(state.mapZoom * 100);
    wrap.style.width = pct + "%";
    $("mapZoomGroup").querySelectorAll("[data-map-zoom]").forEach((b) => {
      b.classList.toggle("active", Math.abs(Number(b.dataset.mapZoom) - state.mapZoom) < 0.05);
    });
  }

  function renderMapModal() {
    const m = state.map;
    if (!m) return;
    const cur = m.current_location;
    const moveStatus = m.free_move_available
      ? "Бесплатный переход на 1 локацию доступен"
      : "Бесплатный переход уже использован (далее по билетам или тропам)";
    const rumorBanner = (state.game && state.game.rumor && state.game.rumor.location_ru)
      ? ` · Слух «${state.game.rumor.name_ru}»: ${state.game.rumor.location_ru}`
      : "";
    $("mapCurrentHint").textContent = `Вы в локации: ${cur.name_ru} (${cur.space_ru}) · ${moveStatus}${rumorBanner}`;

    const isBoard = state.mapView === "board";
    $("mapBoardPane").classList.toggle("hidden", !isBoard);
    $("mapZoomGroup").classList.toggle("hidden", !isBoard);
    $("mapListPane").classList.toggle("hidden", isBoard);
    $("mapViewTabs").querySelectorAll("[data-map-view]").forEach((b) => {
      b.classList.toggle("active", b.dataset.mapView === state.mapView);
    });

    const allLocs = [...m.cities, ...m.wilds, ...m.seas];
    const sel = allLocs.find((l) => l.id === state.selectedLocId) || cur;

    if (isBoard) {
      $("mapSvgWrap").innerHTML = renderSvgWorldMap(m, sel);
      applyMapZoom();
      $("mapSvgWrap").querySelectorAll("[data-svg-loc]").forEach((g) => {
        g.addEventListener("click", () => {
          state.selectedLocId = g.dataset.svgLoc;
          renderMapModal();
        });
      });
    } else {
      const groups = [];
      if (state.mapFilter === "all" || state.mapFilter === "city") groups.push(["Города (" + m.cities.length + ")", m.cities]);
      if (state.mapFilter === "all" || state.mapFilter === "wild") groups.push(["Глушь (" + m.wilds.length + ")", m.wilds]);
      if (state.mapFilter === "all" || state.mapFilter === "sea") groups.push(["Море (" + m.seas.length + ")", m.seas]);

      $("mapBody").innerHTML = groups.map(([title, locs]) => `
        <div>
          <div class="map-group-title">${esc(title)}</div>
          <div class="map-grid">
            ${locs.map((loc) => {
              const cls = [
                "loc-tile",
                loc.is_here ? "here" : "",
                loc.is_rumor_target ? "has-rumor" : "",
                loc.is_neighbor ? "reachable" : "",
                loc.id === state.selectedLocId ? "selected" : "",
              ].filter(Boolean).join(" ");
              const badges = [];
              loc.investigators.forEach((i) => badges.push(`<span class="lbadge lb-inv">${esc(i.first_name)}</span>`));
              if (loc.is_rumor_target) badges.push(`<span class="lbadge lb-rumor">СЛУХ: ${esc(loc.rumor_name_ru || "активен")}</span>`);
              loc.gates.forEach((g) => badges.push(`<span class="lbadge lb-gate">ВРАТА:${esc(g.omen_ru.slice(0, 3))}</span>`));
              if (loc.monsters.length) badges.push(`<span class="lbadge lb-mon">М:${loc.monsters.length}</span>`);
              if (loc.has_clue) badges.push(`<span class="lbadge lb-clue">УЛИКА</span>`);
              if (loc.is_mystery_target) badges.push(`<span class="lbadge lb-myst">ТАЙНА</span>`);
              if (loc.is_expedition) badges.push(`<span class="lbadge lb-exp">ЭКСП</span>`);
              if (loc.is_neighbor && loc.neighbor_route) badges.push(`<span class="lbadge">${esc(loc.neighbor_route)}</span>`);
              return `<button class="${cls}" data-loc-id="${esc(loc.id)}" type="button">
                <span class="loc-name">${esc(loc.name_ru)}</span>
                ${badges.length ? `<span class="loc-badges">${badges.join("")}</span>` : ""}
              </button>`;
            }).join("")}
          </div>
        </div>
      `).join("");

      $("mapBody").querySelectorAll("[data-loc-id]").forEach((btn) => {
        btn.addEventListener("click", () => {
          state.selectedLocId = btn.dataset.locId;
          renderMapModal();
        });
      });
      if (sel && sel.id) {
        const targetTile = $("mapBody").querySelector(`[data-loc-id="${sel.id}"]`);
        if (targetTile) {
          setTimeout(() => targetTile.scrollIntoView({ behavior: "smooth", block: "center" }), 30);
        }
      }
    }

    // Inspector for selected location
    const monStr = sel.monsters.length
      ? sel.monsters.map((x) => `<span class="clickable-card" data-card-type="monsters" data-card-id="${esc(x.monster_id)}">${esc(x.name_ru)}</span> (ст.${x.toughness_left})`).join(", ")
      : "нет";
    const gateStr = sel.gates.length ? sel.gates.map((x) => esc(x.omen_ru)).join(", ") : "нет";
    const nbStr = sel.neighbors.map((n) => {
      let note = "";
      if (sel.is_here) {
        if (n.route_type === "uncharted") note = " — тропа, без билета";
        else if (n.is_free) note = " — бесплатно";
        else if (n.reachable_now) note = " — по билету";
        else note = " — нужен билет";
      }
      return `${esc(n.name_ru)} (${esc(n.route_ru)}${note})`;
    }).join(", ");
    const rumorInfo = sel.is_rumor_target
      ? `<div class="rumor-alert danger clickable-card" data-card-type="rumor" data-card-id="${esc(state.game && state.game.rumor ? state.game.rumor.id : "")}"><strong>Здесь активен слух «${esc(sel.rumor_name_ru)}»!</strong><div>${esc(sel.rumor_how_to_solve_ru || "")}</div></div>`
      : "";
    const actMyst = state.game && state.game.active_mystery;
    const mystInfo = sel.is_mystery_target && actMyst
      ? `<div class="mystery-card clickable-card" data-card-type="mystery" data-card-id="${esc(actMyst.id)}"><strong>Цель активной тайны «${esc(actMyst.title_ru)}»!</strong><div>${esc(actMyst.how_to_solve_ru || "")}</div></div>`
      : "";
    const routeLine = sel.route_summary_ru
      ? `<div><strong>${esc(sel.route_summary_ru)}</strong></div>`
      : "";
    $("locInspector").innerHTML = `
      <div><strong>${esc(sel.name_ru)}</strong> (${esc(sel.id)}, ${esc(sel.space_ru)})${sel.is_here ? " — <strong>вы здесь</strong>" : ""}</div>
      ${rumorInfo}
      ${mystInfo}
      ${routeLine}
      <div>Врата: ${gateStr} · Монстры: ${monStr} · Улика на поле: ${sel.has_clue ? "есть" : "нет"}</div>
      <div class="muted">Соседи: ${nbStr}</div>
    `;
    bindCardInspectors($("locInspector"));
  }

  // --- New Game Setup Modal ---
  function openSetupModal() {
    $("setupModal").classList.remove("hidden");
    renderSetupModal();
  }

  function renderSetupModal() {
    const cat = state.catalog;
    if (!cat) return;
    $("ancientPicker").innerHTML = cat.ancients.map((a) => `
      <button class="pick-card ${state.setup.ancient_id === a.id ? "selected" : ""}" data-anc="${esc(a.id)}" type="button">
        <span class="pick-card-title">${esc(a.name_ru)}</span>
        <span class="muted small">Безысходность ${a.base_doom} · «${esc(a.awakening_title_ru)}»</span>
      </button>
    `).join("");
    $("ancientPicker").querySelectorAll("[data-anc]").forEach((b) => {
      b.addEventListener("click", () => {
        state.setup.ancient_id = b.dataset.anc;
        renderSetupModal();
      });
    });

    $("invPicker").innerHTML = cat.investigators.map((inv) => {
      const order = state.setup.investigator_ids.indexOf(inv.id);
      const sel = order >= 0;
      const badge = sel ? `<span class="badge badge-gold">#${order + 1}${order === 0 ? " Ведущий" : ""}</span>` : "";
      return `
        <button class="pick-card ${sel ? "selected" : ""}" data-inv="${esc(inv.id)}" type="button">
          <span class="pick-card-title">${esc(inv.name_ru)} ${badge}</span>
          <span class="muted small">${esc(inv.title_ru)} · HP ${inv.max_hp} / Расс ${inv.max_sanity}</span>
          <span class="muted small">Старт: ${esc(inv.start_location_ru)}</span>
          <span class="small">${esc(inv.ability_ru)}</span>
        </button>
      `;
    }).join("");
    $("invPicker").querySelectorAll("[data-inv]").forEach((b) => {
      b.addEventListener("click", () => {
        const id = b.dataset.inv;
        const idx = state.setup.investigator_ids.indexOf(id);
        if (idx >= 0) {
          if (state.setup.investigator_ids.length > 1) state.setup.investigator_ids.splice(idx, 1);
        } else {
          if (state.setup.investigator_ids.length < 4) state.setup.investigator_ids.push(id);
          else showToast("Можно выбрать максимум 4 сыщиков");
        }
        renderSetupModal();
      });
    });

    $("diffPicker").innerHTML = cat.difficulties.map((d) => `
      <button class="pick-card ${state.setup.difficulty === d.id ? "selected" : ""}" data-diff="${esc(d.id)}" type="button">
        <span class="pick-card-title">${esc(d.name_ru)}</span>
        <span class="muted small">${esc(d.desc_ru)}</span>
      </button>
    `).join("");
    $("diffPicker").querySelectorAll("[data-diff]").forEach((b) => {
      b.addEventListener("click", () => {
        state.setup.difficulty = b.dataset.diff;
        renderSetupModal();
      });
    });

    const anc = cat.ancients.find((a) => a.id === state.setup.ancient_id);
    $("setupSummary").textContent = `${anc ? anc.name_ru : ""} · Сыщиков: ${state.setup.investigator_ids.length} · Ведущий: ${state.setup.investigator_ids[0]}`;
  }

  async function startNewGameFromSetup() {
    const seed = parseInt($("seedInput").value, 10) || 42;
    try {
      const data = await api("/api/new", {
        method: "POST",
        body: JSON.stringify({
          seed,
          investigator_ids: state.setup.investigator_ids,
          ancient_id: state.setup.ancient_id,
          difficulty: state.setup.difficulty,
        }),
      });
      state.game = data.game;
      state.rerollMode = null;
      state.selectedLocId = null;
      appendLogLines(data.game.new_log, true);
      appendVisualEvents(data.game.new_visual_events, true);
      $("setupModal").classList.add("hidden");
      renderAll();
      showToast("Новая партия началась!");
    } catch (e) {
      showToast(e.message);
    }
  }

  // --- Save / Load Modal ---
  async function openSaveModal() {
    $("saveModal").classList.remove("hidden");
    switchSaveTab("saves");
    await refreshSavesList();
  }

  function switchSaveTab(tab) {
    $("saveTabs").querySelectorAll("[data-save-tab]").forEach((b) => {
      b.classList.toggle("active", b.dataset.saveTab === tab);
    });
    $("tabSavesPane").classList.toggle("hidden", tab !== "saves");
    $("tabLogsPane").classList.toggle("hidden", tab !== "logs");
    if (tab === "logs") {
      $("logsListView").classList.remove("hidden");
      $("logsDetailView").classList.add("hidden");
      refreshLogsList();
    } else {
      refreshSavesList();
    }
  }

  async function refreshLogsList() {
    try {
      const data = await api("/api/logs");
      const list = $("logsList");
      if (!data.logs.length) {
        list.innerHTML = `<p class="muted small">Логов партий пока нет — сыграйте хотя бы один ход, и лог автоматически сохранится.</p>`;
        return;
      }
      list.innerHTML = data.logs.map((l) => {
        let stBadge = `<span class="badge badge-gold">${esc(l.status)}</span>`;
        if (l.status === "won") stBadge = `<span class="badge badge-teal">ПОБЕДА</span>`;
        else if (l.status === "defeat") stBadge = `<span class="badge badge-red">ПОРАЖЕНИЕ</span>`;
        let auditBadge = "";
        if (l.audit_ok === true) auditBadge = ` · <span style="color:#8df0ad">Аудит: OK</span>`;
        else if (l.audit_ok === false) auditBadge = ` · <span style="color:#ffb5b5">Аудит: есть замечания</span>`;
        const ancLabel = l.ancient_name_ru || l.ancient_id || "";
        const invLabel = (l.investigators_ru && l.investigators_ru.length ? l.investigators_ru : (l.investigators || [])).join(", ");
        return `
          <div class="save-item">
            <div>
              <div>${stBadge} <strong>${esc(ancLabel)}</strong> · ${esc(invLabel)}</div>
              <div class="muted small">Раунд ${l.round || "-"} · ${esc(l.difficulty || "")} · сид ${l.seed || "-"} · ${esc((l.timestamp || "").replace("T", " "))}${auditBadge}</div>
            </div>
            <button class="btn btn-sm btn-gold" data-view-log="${esc(l.log_file)}" type="button">Открыть лог</button>
          </div>
        `;
      }).join("");
      list.querySelectorAll("[data-view-log]").forEach((b) => {
        b.addEventListener("click", async () => {
          try {
            const res = await api(`/api/logs/view?file=${encodeURIComponent(b.dataset.viewLog)}`);
            $("logsListView").classList.add("hidden");
            $("logsDetailView").classList.remove("hidden");
            $("logDetailName").textContent = res.log.file;
            $("logDetailText").textContent = res.log.text;
          } catch (err) {
            showToast(err.message);
          }
        });
      });
    } catch (e) {
      showToast(e.message);
    }
  }

  async function refreshSavesList() {
    try {
      const data = await api("/api/saves");
      const list = $("saveList");
      if (!data.saves.length) {
        list.innerHTML = `<p class="muted small">Сохранённых партий пока нет.</p>`;
        return;
      }
      list.innerHTML = data.saves.map((s) => `
        <div class="save-item">
          <div>
            <div><strong>${esc(s.slot)}</strong> — ${esc(s.ancient_name_ru)}</div>
            <div class="muted small">Раунд ${s.round_number} · ${esc(s.investigators.join(", "))} · ${esc(s.status)}</div>
          </div>
          <button class="btn btn-sm btn-gold" data-load-slot="${esc(s.slot)}" type="button">Загрузить</button>
        </div>
      `).join("");
      list.querySelectorAll("[data-load-slot]").forEach((b) => {
        b.addEventListener("click", async () => {
          try {
            const res = await api("/api/load", {
              method: "POST",
              body: JSON.stringify({ name: b.dataset.loadSlot }),
            });
            state.game = res.game;
            state.rerollMode = null;
            appendLogLines(res.game.new_log, true);
            appendVisualEvents(res.game.new_visual_events, true);
            $("saveModal").classList.add("hidden");
            renderAll();
            showToast(`Загружено: ${b.dataset.loadSlot}`);
          } catch (err) {
            showToast(err.message);
          }
        });
      });
    } catch (e) {
      showToast(e.message);
    }
  }

  async function doSaveGame() {
    const name = $("saveNameInput").value.trim() || "quick";
    try {
      const res = await api("/api/save", { method: "POST", body: JSON.stringify({ name }) });
      showToast(`Сохранено в слот «${res.slot}»`);
      await refreshSavesList();
    } catch (e) {
      showToast(e.message);
    }
  }

  // --- Rich Game Card Inspector & Hover Tooltip ---
  function lookupCardDef(cardType, cardId, copiesCsv = "") {
    if (!state.cards) return null;
    if (cardType === "rule") {
      if (cardId === "clues") {
        return {
          id: "clues",
          name_ru: "Улики (жетоны улик)",
          subtitle: "Базовое правило Eldritch Horror",
          badge: "ПРАВИЛО",
          theme: "cond-boon",
          sections: [
            { title: "Для чего нужны", text: "1 улика позволяет перебросить 1 любой кубик в любой вашей проверке навыка (можно тратить несколько улик подряд на одну проверку)." },
            { title: "Сбор и трата", text: "Улики получают в контактах локаций, поисковых контактах, экспедициях, по картам Мифа и артефактам. Также улики тратятся для продвижения и разгадки активных тайн, а также для закрытия некоторых слухов и расплаты «Заключения»." },
          ],
        };
      }
      if (cardId === "focus") {
        return {
          id: "focus",
          name_ru: "Жетон фокуса",
          subtitle: "Официальное правило Eldritch Horror (отдых)",
          badge: "ПРАВИЛО",
          theme: "spell",
          sections: [
            { title: "Как получить", text: "Жетон фокуса (максимум 1 у сыщика) получается при выполнении действия «Отдых» (плюс +1 здоровье и +1 рассудок)." },
            { title: "Как потратить", text: "Во время действия «Отдых» вы можете потратить 1 жетон фокуса, чтобы восстановить дополнительно +1 здоровье ИЛИ +1 рассудок. Фокус НЕ используется для переброса кубиков (переброс кубиков — это трата улик)." },
          ],
        };
      }
      return null;
    }
    if (cardType === "mystery" && state.game && state.game.active_mystery) {
      const m = state.game.active_mystery;
      const curProg = m.current_tokens ?? Math.max(m.elder_tokens, m.clue_tokens, m.counter_tokens);
      return {
        id: m.id,
        name_ru: m.title_ru,
        subtitle: `Активная тайна (${m.id}) · Прогресс ${curProg}/${m.tokens_needed}`,
        badge: "ТАЙНА",
        theme: "artifact",
        sections: [
          { title: "Как разгадать", text: m.how_to_solve_ru || "" },
          { title: "Подсказка по доске", text: m.live_hint_ru || "" },
        ],
      };
    }
    if (cardType === "rumor") {
      if (state.game && state.game.rumor && (!cardId || state.game.rumor.id === cardId)) {
        const r = state.game.rumor;
        return {
          id: r.id,
          name_ru: r.name_ru,
          subtitle: `Активный слух (${r.id}) · Осталось жетонов Древних: ${r.tokens}`,
          badge: r.gate_close_forbidden ? "СЛУХ · ВРАТА ЗАПР." : "СЛУХ",
          theme: "cond-bane",
          sections: [
            { title: "Как закрыть", text: r.how_to_solve_ru || "" },
            { title: "Эффект и расплата", text: r.effect_ru || "" },
          ],
        };
      }
      if (cardId && state.cards.mythos) {
        for (const cid of Object.keys(state.cards.mythos)) {
          const mc = state.cards.mythos[cid];
          if (cid === cardId || cid.endsWith(cardId.replace("blue_myth_", "")) || (mc.effects_ru && mc.effects_ru.join(" ").includes(cardId))) {
            return {
              id: cardId,
              name_ru: mc.name_ru,
              subtitle: mc.subtitle,
              badge: "СЛУХ · МИФ",
              theme: "cond-bane",
              sections: [{ title: "Эффект карты и слуха", text: (mc.effects_ru || []).join(" ") }],
            };
          }
        }
      }
      return null;
    }
    const bucket = state.cards[cardType];
    if (!bucket || !bucket[cardId]) return null;
    const c = bucket[cardId];
    const sections = [];
    if (cardType === "ancients") {
      sections.push({ title: "Предел безысходности", text: `По карте: ${c.base_doom} · Обычная сложность: ${c.normal_doom || c.base_doom + 4} · Лёгкая: ${c.easy_doom || c.base_doom + 6}. При достижении предела Древний немедленно пробуждается.` });
      if (c.setup_ru) sections.push({ title: "Подготовка и свойства", text: c.setup_ru });
      if (c.cultist_ru) sections.push({ title: "Культисты на поле", text: c.cultist_ru });
      if (c.reckoning_ru) sections.push({ title: "Расплата Древнего", text: c.reckoning_ru });
      if (c.mysteries_ru) sections.push({ title: "Тайны Древнего", text: c.mysteries_ru });
      if (c.win_ru) sections.push({ title: "Условие победы сыщиков", text: c.win_ru });
      if (c.awakening_title_ru) sections.push({ title: `Пробуждение: «${c.awakening_title_ru}»`, text: c.awakening_story_ru });
    } else if (cardType === "investigators") {
      sections.push({ title: "Характеристики", text: `Здоровье: ${c.hp} · Рассудок: ${c.sanity} · Стартовая локация: ${c.start_location_ru}` });
      sections.push({ title: "Базовые навыки", text: c.skills_ru });
      sections.push({ title: "Способность сыщика", text: c.ability_ru });
      sections.push({ title: "Стартовое снаряжение", text: c.starting_gear_ru });
      if (c.starting_clues_ru) sections.push({ title: "Стартовая улика", text: c.starting_clues_ru });
      const liveInv = state.game && state.game.investigators && state.game.investigators.find((x) => x.id === c.id);
      if (liveInv) {
        const held = [];
        if (liveInv.conditions.length) held.push("Состояния: " + liveInv.conditions.map((x) => x.name_ru).join(", "));
        if (liveInv.assets.length) held.push("Активы: " + liveInv.assets.map((x) => x.name_ru).join(", "));
        if (liveInv.artifacts.length) held.push("Артефакты: " + liveInv.artifacts.map((x) => x.name_ru).join(", "));
        if (liveInv.spells.length) held.push("Заклинания: " + liveInv.spells.map((x) => x.name_ru + (x.used ? " (исп.)" : "")).join(", "));
        sections.push({
          title: "Сейчас в партии",
          text: `Локация: ${liveInv.location_ru} · Здоровье: ${liveInv.hp}/${liveInv.max_hp} · Рассудок: ${liveInv.sanity}/${liveInv.max_sanity} · Улики: ${liveInv.clues.length} · Фокус: ${liveInv.focus}` + (held.length ? "\n" + held.join("\n") : ""),
        });
      }
    } else if (cardType === "assets") {
      sections.push({ title: "Текст карты актива", text: c.description_ru });
    } else if (cardType === "artifacts") {
      sections.push({ title: "Текст карты артефакта", text: c.description_ru });
    } else if (cardType === "conditions") {
      sections.push({ title: "Эффект состояния", text: c.description_ru });
      if (c.reckoning_ru) sections.push({ title: "Расплата и условия сброса", text: c.reckoning_ru });
    } else if (cardType === "spells") {
      const copyIds = copiesCsv ? copiesCsv.split(",").filter(Boolean) : [];
      if (copyIds.length > 1) {
        copyIds.forEach((cid, i) => {
          const sp = bucket[cid];
          if (!sp) return;
          sections.push({ title: `Копия #${i + 1} (${sp.id}) — лицевая сторона`, text: sp.description_ru });
          if (sp.flip_penalty_ru) sections.push({ title: `Копия #${i + 1} (${sp.id}) — оборот карты`, text: sp.flip_penalty_ru });
        });
      } else {
        sections.push({ title: "Лицевая сторона", text: c.description_ru });
        if (c.flip_penalty_ru) sections.push({ title: "Оборот карты", text: c.flip_penalty_ru });
      }
    } else if (cardType === "mythos") {
      if (c.effects_ru && c.effects_ru.length) {
        sections.push({ title: "Текст и эффект карты", text: c.effects_ru.join(" ") });
      }
    } else if (cardType === "monsters") {
      sections.push({ title: "Боевые параметры", text: c.subtitle });
      sections.push({ title: "Правила боя и свойства", text: c.description_ru });
    }
    return { ...c, sections };
  }

  function buildRichCardHtml(card) {
    return `
      <div class="game-card-view theme-${esc(card.theme || "asset")}">
        <div class="gc-badge">${esc(card.badge || "КАРТА")}</div>
        <div class="gc-title">${esc(card.name_ru)}</div>
        <div class="gc-sub">${esc(card.subtitle || "")}</div>
        ${(card.sections || []).map((s) => `
          <div class="gc-section">
            <div class="gc-section-title">${esc(s.title)}</div>
            <div>${esc(s.text).replace(/\n/g, "<br>")}</div>
          </div>
        `).join("")}
      </div>
    `;
  }

  function showCardModal(cardType, cardId, copiesCsv = "") {
    const card = lookupCardDef(cardType, cardId, copiesCsv);
    if (!card) return;
    hideCardTooltip();
    $("cardModalBadge").textContent = card.badge || "КАРТА";
    $("cardModalBody").innerHTML = buildRichCardHtml(card);
    $("cardModal").classList.remove("hidden");
  }

  function showCardTooltip(cardType, cardId, targetEl, copiesCsv = "") {
    if (!state.cards || window.innerWidth < 700) return;
    const card = lookupCardDef(cardType, cardId, copiesCsv);
    if (!card) return;
    const tt = $("cardTooltip");
    tt.innerHTML = `
      <div class="ct-badge">${esc(card.badge || "КАРТА")}</div>
      <div class="ct-title">${esc(card.name_ru)}</div>
      <div class="ct-sub">${esc(card.subtitle || "")}</div>
      ${(card.sections || []).map((s) => `<div class="ct-extra"><strong>${esc(s.title)}:</strong> ${esc(s.text)}</div>`).join("")}
    `;
    tt.classList.remove("hidden");
    const rect = targetEl.getBoundingClientRect();
    const ttW = Math.min(370, window.innerWidth * 0.9);
    let left = rect.left;
    if (left + ttW > window.innerWidth - 12) left = Math.max(8, window.innerWidth - ttW - 12);
    let top = rect.bottom + 8;
    const estH = Math.min(360, 90 + (card.sections || []).length * 54);
    if (top + estH > window.innerHeight) top = Math.max(8, rect.top - estH - 8);
    tt.style.left = left + "px";
    tt.style.top = top + "px";
  }

  function hideCardTooltip() {
    const tt = $("cardTooltip");
    if (tt) tt.classList.add("hidden");
  }

  function bindCardInspectors(rootEl) {
    if (!rootEl) return;
    rootEl.querySelectorAll("[data-card-type][data-card-id]").forEach((el) => {
      el.addEventListener("mouseenter", () => showCardTooltip(el.dataset.cardType, el.dataset.cardId, el, el.dataset.cardCopies || ""));
      el.addEventListener("mouseleave", hideCardTooltip);
      el.addEventListener("click", (ev) => {
        ev.stopPropagation();
        showCardModal(el.dataset.cardType, el.dataset.cardId, el.dataset.cardCopies || "");
      });
    });
  }

  // --- Wire Events ---
  function wireEvents() {
    $("btnMap").addEventListener("click", openMapModal);
    $("btnNewGame").addEventListener("click", openSetupModal);
    $("btnSaves").addEventListener("click", openSaveModal);
    $("btnBackToLogs").addEventListener("click", () => {
      $("logsDetailView").classList.add("hidden");
      $("logsListView").classList.remove("hidden");
    });
    $("saveTabs").querySelectorAll("[data-save-tab]").forEach((b) => {
      b.addEventListener("click", () => switchSaveTab(b.dataset.saveTab));
    });
    $("btnDoSave").addEventListener("click", doSaveGame);
    $("btnStartGame").addEventListener("click", startNewGameFromSetup);
    $("btnRandSeed").addEventListener("click", () => {
      const s = Math.floor(Math.random() * 99999) + 1;
      $("seedInput").value = String(s);
      state.setup.seed = s;
    });
    $("btnBotStep").addEventListener("click", () => botAction("/api/bot_step"));
    $("btnBotPlay").addEventListener("click", () => botAction("/api/bot_play"));
    $("btnToggleLogOrder").addEventListener("click", () => {
      state.logNewestFirst = !state.logNewestFirst;
      $("btnToggleLogOrder").textContent = state.logNewestFirst ? "Сначала новые" : "По порядку";
      renderLog();
    });

    $("btnEventPopupOk").addEventListener("click", advanceEventPopup);
    $("btnEventPopupClose").addEventListener("click", closeEventPopupAll);
    $("btnEventPopupSkipAll").addEventListener("click", closeEventPopupAll);

    document.querySelectorAll("[data-close]").forEach((b) => {
      b.addEventListener("click", () => $(b.dataset.close).classList.add("hidden"));
    });
    document.querySelectorAll(".modal").forEach((m) => {
      m.addEventListener("click", (ev) => {
        if (ev.target === m) {
          if (m.id === "eventPopupModal") closeEventPopupAll();
          else m.classList.add("hidden");
        }
      });
    });
    document.addEventListener("keydown", (ev) => {
      if (ev.key === "Escape") {
        if (!$("cardModal").classList.contains("hidden")) {
          $("cardModal").classList.add("hidden");
        } else if (!$("eventPopupModal").classList.contains("hidden")) {
          closeEventPopupAll();
        }
      } else if (ev.key === "Enter" && $("cardModal").classList.contains("hidden") && !$("eventPopupModal").classList.contains("hidden")) {
        if (document.activeElement && document.activeElement.tagName === "INPUT") return;
        ev.preventDefault();
        advanceEventPopup();
      }
    });
    $("mapTabs").querySelectorAll("[data-space]").forEach((b) => {
      b.addEventListener("click", () => {
        state.mapFilter = b.dataset.space;
        $("mapTabs").querySelectorAll("[data-space]").forEach((x) => x.classList.toggle("active", x === b));
        renderMapModal();
      });
    });
    $("mapViewTabs").querySelectorAll("[data-map-view]").forEach((b) => {
      b.addEventListener("click", () => {
        state.mapView = b.dataset.mapView;
        renderMapModal();
      });
    });
    $("mapZoomGroup").querySelectorAll("[data-map-zoom]").forEach((b) => {
      b.addEventListener("click", () => {
        state.mapZoom = Number(b.dataset.mapZoom) || 1;
        applyMapZoom();
      });
    });
  }

  async function init() {
    wireEvents();
    try {
      const [catRes, cardsRes] = await Promise.all([api("/api/catalog"), api("/api/cards")]);
      state.catalog = catRes.catalog;
      state.cards = cardsRes.cards;
      await refreshState(true);
    } catch (e) {
      $("actionBody").innerHTML = `<p class="muted">Ошибка загрузки: ${esc(e.message)}</p>`;
    }
  }

  init();
})();
