(() => {
  const state = {
    catalog: null,
    game: null,
    map: null,
    fullLog: [],
    logNewestFirst: true,
    rerollMode: null, // "free" | "clue"
    mapFilter: "all",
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

  function appendLogLines(lines, reset = false) {
    if (reset) state.fullLog = [];
    if (Array.isArray(lines) && lines.length) {
      state.fullLog.push(...lines);
      if (state.fullLog.length > 500) state.fullLog = state.fullLog.slice(-500);
    }
  }

  async function refreshState(resetLog = false) {
    const data = await api("/api/state");
    state.game = data.game;
    appendLogLines(data.game.new_log, resetLog);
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
      renderAll();
    } catch (e) {
      showToast(e.message);
    }
  }

  function renderAll() {
    if (!state.game) return;
    renderHud();
    renderDoomPanel();
    renderBoardStrip();
    renderInvestigators();
    renderActionPanel();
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
        <div class="doom-title">Древний: ${esc(g.ancient_name_ru)}</div>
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
            <div><strong>Активная тайна:</strong> ${esc(m.title_ru)} <span class="muted">(${esc(m.id)})</span></div>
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
            <div><strong>Слух: ${esc(r.name_ru)}</strong> <span class="muted">(${esc(r.id)}, осталось жетонов Древних: <strong>${r.tokens}</strong>)</span></div>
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
      ? `<span>Монстры: ${g.monsters.map((x) => `${esc(x.name_ru)} (${esc(x.location_ru)}, ст.${x.toughness_left})`).join(", ")}</span>`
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
      chips.push(`<span class="chip chip-clue">Улики: ${inv.clues.length}${inv.clues.length ? ` (${esc(inv.clues.join(", "))})` : ""}</span>`);
      chips.push(`<span class="chip chip-focus">Фокус: ${inv.focus} (отдых)</span>`);
      if (inv.tickets.length) chips.push(`<span class="chip">Билеты: ${inv.tickets.map((t) => (t === "train" ? "поезд" : "корабль")).join(", ")}</span>`);
      inv.conditions.forEach((c) => chips.push(`<span class="chip chip-${esc(c.kind)}" title="${esc(c.id)}">${esc(c.name_ru)}</span>`));
      inv.assets.forEach((a) => chips.push(`<span class="chip chip-asset" title="${esc(a.desc_ru)}">${esc(a.name_ru)}</span>`));
      inv.artifacts.forEach((a) => chips.push(`<span class="chip chip-artifact" title="${esc(a.desc_ru)}">${esc(a.name_ru)}</span>`));
      inv.spells.forEach((sp) => chips.push(`<span class="chip chip-spell ${sp.used ? "used" : ""}" title="${esc(sp.desc_ru)}">${esc(sp.name_ru)}${sp.used ? " (исп.)" : ""}</span>`));

      return `
        <article class="inv-card ${inv.is_active && !g.finished ? "active-inv" : ""}">
          <div class="inv-head">
            <div>
              <div class="inv-name">${esc(inv.name_ru)}</div>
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

  function renderLog() {
    const list = $("logList");
    const logFileEl = $("logFileName");
    if (logFileEl && state.game) {
      logFileEl.textContent = state.game.log_file ? `Файл: logs/${state.game.log_file}` : "";
    }
    const lines = state.logNewestFirst ? [...state.fullLog].reverse() : state.fullLog;
    list.innerHTML = lines.map((line) => {
      let cls = "log-line";
      if (line.startsWith("===")) cls += " log-round";
      else if (line.includes("ПОБЕДА") || line.includes("ТАЙНА РАЗГАДАНА")) cls += " log-win";
      else if (line.includes("ПОРАЖЕНИЕ") || line.includes("выбыл") || line.includes("пробудился")) cls += " log-loss";
      else if (line.includes("улик") || line.includes("Улика")) cls += " log-clue";
      else if (line.includes("Врата") || line.includes("врата")) cls += " log-gate";
      return `<div class="${cls}">${esc(line)}</div>`;
    }).join("");
  }

  // --- World Map Modal ---
  function openMapModal(focusLocId = null) {
    if (focusLocId) {
      state.selectedLocId = focusLocId;
      state.mapFilter = "all";
      $("mapTabs").querySelectorAll("[data-space]").forEach((x) => x.classList.toggle("active", x.dataset.space === "all"));
    }
    $("mapModal").classList.remove("hidden");
    refreshMap().catch((e) => showToast(e.message));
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

    // Inspector for selected location
    const allLocs = [...m.cities, ...m.wilds, ...m.seas];
    const sel = allLocs.find((l) => l.id === state.selectedLocId) || cur;
    const monStr = sel.monsters.length ? sel.monsters.map((x) => `${esc(x.name_ru)} (ст.${x.toughness_left})`).join(", ") : "нет";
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
      ? `<div class="rumor-alert danger"><strong>Здесь активен слух «${esc(sel.rumor_name_ru)}»!</strong><div>${esc(sel.rumor_how_to_solve_ru || "")}</div></div>`
      : "";
    const actMyst = state.game && state.game.active_mystery;
    const mystInfo = sel.is_mystery_target && actMyst
      ? `<div class="mystery-card"><strong>Цель активной тайны «${esc(actMyst.title_ru)}»!</strong><div>${esc(actMyst.how_to_solve_ru || "")}</div></div>`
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
    if (sel && sel.id) {
      const targetTile = $("mapBody").querySelector(`[data-loc-id="${sel.id}"]`);
      if (targetTile) {
        setTimeout(() => targetTile.scrollIntoView({ behavior: "smooth", block: "center" }), 30);
      }
    }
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

    document.querySelectorAll("[data-close]").forEach((b) => {
      b.addEventListener("click", () => $(b.dataset.close).classList.add("hidden"));
    });
    document.querySelectorAll(".modal").forEach((m) => {
      m.addEventListener("click", (ev) => {
        if (ev.target === m) m.classList.add("hidden");
      });
    });
    $("mapTabs").querySelectorAll("[data-space]").forEach((b) => {
      b.addEventListener("click", () => {
        state.mapFilter = b.dataset.space;
        $("mapTabs").querySelectorAll("[data-space]").forEach((x) => x.classList.toggle("active", x === b));
        renderMapModal();
      });
    });
  }

  async function init() {
    wireEvents();
    try {
      const catRes = await api("/api/catalog");
      state.catalog = catRes.catalog;
      await refreshState(true);
    } catch (e) {
      $("actionBody").innerHTML = `<p class="muted">Ошибка загрузки: ${esc(e.message)}</p>`;
    }
  }

  init();
})();
