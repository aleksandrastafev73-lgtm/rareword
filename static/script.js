/* Клиентская логика: синхронизация через REST polling. */
(() => {
  const $ = id => document.getElementById(id);
  const page = document.body.dataset.page;
  const roomId = document.body.dataset.room;
  let polling = null, lastPhase = "", lastState = null, busy = false;

  async function api(url, body) {
    const options = body === undefined ? {} : {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)};
    const response = await fetch(url, options);
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || "Ошибка запроса");
    return data;
  }
  function showMessage(id, text) { if ($(id)) $(id).textContent = text || ""; }
  function navigate(url) { location.href = url; }

  async function loadLeaderboard() {
    if (!$("leaderboard")) return;
    try {
      const data = await api("/api/leaderboard");
      $("leaderboard").innerHTML = data.scores.slice(0,10).map((s,i) =>
        `<div class="leader-row"><span class="rank">#${i+1}</span><span>${escapeHtml((s.players||[]).join(" + "))} <small class="muted">· ${escapeHtml(s.mode)}</small></span><b>${s.score}</b></div>`
      ).join("") || '<p class="muted">Пока нет рекордов. Сыграйте первую партию!</p>';
    } catch { $("leaderboard").textContent = "Не удалось загрузить рекорды."; }
  }
  function escapeHtml(s) { return String(s).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])); }

  if (page === "lobby") {
    loadLeaderboard();
    $("create-btn").onclick = async () => {
      try {
        const d = await api("/api/create", {name:$("create-name").value, mode:$("mode").value, max_players:Number($("max-players").value)});
        navigate("/room/" + d.room_id);
      } catch(e) { showMessage("message", e.message); }
    };
    $("join-btn").onclick = async () => {
      try {
        const d = await api("/api/join", {name:$("join-name").value, room_id:$("room-code").value});
        navigate("/room/" + d.room_id);
      } catch(e) { showMessage("message", e.message); }
    };
  }

  function renderPlayers(players) {
    $("players").innerHTML = players.map(p => `<span class="player-chip"><span class="${p.online?"online-dot":"bad"}">●</span> ${escapeHtml(p.name)}${p.me?" (вы)":""}</span>`).join("");
  }
  function modeName(mode) { return ({team:"КОМАНДНЫЙ ЗАЧЁТ",duel:"ДУЭЛЬ",chain:"ЦЕПОЧКА"})[mode] || mode; }
  function renderResult(state) {
    const result = state.result || {};
    $("round-points").textContent = result.total ?? state.score;
    $("result-total").textContent = state.score;
    let html = "";
    if (state.mode === "team") {
      Object.values(state.answers || {}).forEach(a => {
        html += `<div class="result-answer"><span>${escapeHtml(a.answer || "—")} ${a.rarity?`<small class="good">${escapeHtml(a.rarity)}</small>`:""} ${a.rare?'<small class="good">новый ответ</small>':""} ${a.timeout?'<small class="bad">время вышло</small>':""}</span><b>${a.score || 0}</b></div>`;
      });
      if (result.poison) html += '<p class="bad">Ядовитый ответ: слишком популярный вариант. Раунд обнулён.</p>';
      else html += `<p class="${result.same?"bad":"good"}">${result.same?"Совпадение: множитель ×0,5":"Разные ответы: бонус ×1,2"}</p>`;
    } else if (state.mode === "duel") {
      const all = Object.values(state.answers || {});
      const a = all.find(x => x.role !== "guess" && x.answer);
      const guesses = all.filter(x => x.role === "guess");
      html += `<div class="result-answer"><span>Загаданный ответ: ${escapeHtml(a?.answer || "—")} ${a?.rarity?`· ${escapeHtml(a.rarity)}`:""}</span><b>${a?.score || 0}</b></div>`;
      guesses.forEach((g,i) => html += `<div class="result-answer"><span>Угадывание ${i+1}: ${escapeHtml(g.answer || "—")} ${g.guessed?'<small class="good">угадано</small>':""}</span><b>${g.score || 0}</b></div>`);
      html += `<p class="${result.guessed?"good":"bad"}">${result.guessed?"Угадано! Бонус +25":"Не угадано — бонуса нет."}</p>`;
      if (result.poison) html += '<p class="bad">Ядовитый ответ: раунд обнулён.</p>';
    } else {
      html = (state.chain || []).map((a,i)=>`<div class="chain-line">${i+1}. ${escapeHtml(a.answer)} — ${a.score} очков ${a.failed?'<span class="bad">· ход не засчитан</span>':""}</div>`).join("");
      if (result.failed) html += '<p class="bad">Игрок не смог назвать более редкий ответ — раунд завершён.</p>';
    }
    $("round-details").innerHTML = html;
    $("next-btn").classList.toggle("hidden", !state.is_host || state.finished);
    $("next-wait").classList.toggle("hidden", state.is_host || state.finished);
  }
  function renderFinal(state) {
    $("final-score").textContent = state.score;
    $("final-table").innerHTML = `<div class="leader-row"><span class="rank">#1</span><span>${state.players.map(p=>escapeHtml(p.name)).join(" + ")}</span><b>${state.score}</b></div>` +
      (state.history || []).map(h=>`<div class="result-answer"><span>${h.round}. ${escapeHtml(h.question)}</span><b>+${h.round_score}</b></div>`).join("");
  }
  function renderGame(state) {
    lastState = state;
    $("waiting").classList.toggle("hidden", state.phase !== "waiting");
    $("game-area").classList.toggle("hidden", state.phase !== "playing");
    $("results-area").classList.toggle("hidden", state.phase !== "results");
    $("final-area").classList.toggle("hidden", state.phase !== "finished");
    $("disconnect").classList.toggle("hidden", state.phase !== "disconnected");
    if (state.phase === "waiting") {
      renderPlayers(state.players);
      $("waiting-count").textContent = `Подключено ${state.players.length} из ${state.max_players || 2} игроков.`;
      $("waiting-players").innerHTML = state.players.map(p => `<span class="player-chip">${escapeHtml(p.name)}</span>`).join("");
      return;
    }
    $("round-label").textContent = `РАУНД ${state.round} / ${state.total_rounds}`;
    $("mode-label").textContent = modeName(state.mode);
    $("score").textContent = state.score;
    renderPlayers(state.players);
    if (state.phase === "playing") {
      $("category").textContent = state.category.toUpperCase();
      $("question").textContent = state.question;
      $("timer").textContent = state.seconds_left;
      $("timer-bar").style.width = `${Math.max(0,state.seconds_left/15*100)}%`;
      const canAnswer = !state.submitted && (state.mode !== "chain" || state.my_turn);
      $("answer").disabled = !canAnswer;
      $("send").disabled = !canAnswer || busy;
      $("instruction").textContent = state.mode === "duel" ? (state.answer_count===0 ? "Создатель комнаты: придумайте редкий ответ. Остальные пока не видят его." : "Остальные игроки: угадайте точный ответ создателя комнаты.") :
        state.mode === "chain" ? (state.my_turn ? "Ваш ход: назовите более редкий ответ." : "Ход соперника. Подождите…") :
        (state.submitted ? "Ответ принят. Ждём остальных игроков…" : "Все игроки отвечают одновременно — чужие ответы скрыты.");
      if (state.submitted) showMessage("game-message", "Ответ принят. Ожидаем…");
      else if (state.mode === "chain" && !state.my_turn) showMessage("game-message", "Сейчас отвечает соперник.");
      else showMessage("game-message", "");
    }
    if (state.phase === "results") renderResult(state);
    if (state.phase === "finished") renderFinal(state);
    if (state.phase === "disconnected") showMessage("game-message", "Соперник отключился. Ожидаем переподключения в течение 30 секунд.");
  }
  async function refresh() {
    if (!roomId) return;
    try {
      const d = await api("/api/state/" + roomId);
      renderGame(d.state);
      if (d.state.phase === "finished") clearInterval(polling);
    } catch(e) { showMessage("game-message", e.message); }
  }
  async function sendAnswer(value) {
    if (busy) return;
    busy = true;
    try {
      const d = await api("/api/submit/" + roomId, {answer:value});
      if (d.hint) showMessage("game-message", d.hint);
      if (d.state) renderGame(d.state);
      $("answer").value = "";
      await refresh();
    } catch(e) { showMessage("game-message", e.message); }
    finally { busy = false; if (lastState) renderGame(lastState); }
  }
  if (page === "game") {
    $("send").onclick = () => sendAnswer($("answer").value);
    $("answer").addEventListener("keydown", e => { if (e.key === "Enter") sendAnswer($("answer").value); });
    document.querySelectorAll("[data-command]").forEach(b => b.onclick = () => sendAnswer(b.dataset.command));
    $("copy-code").onclick = async () => { try { await navigator.clipboard.writeText(roomId); $("copy-code").textContent="Скопировано"; } catch { showMessage("game-message","Код комнаты: "+roomId); } };
    $("next-btn").onclick = async () => { try { await api("/api/next/"+roomId,{}); await refresh(); } catch(e) { showMessage("game-message",e.message); } };
    $("again").onclick = async () => { try { await api("/api/restart/"+roomId,{}); await refresh(); } catch(e) { showMessage("game-message",e.message); } };
    refresh(); polling = setInterval(refresh, 700);
  }
  if (page === "results") {
    api("/api/state/"+roomId).then(d => {
      const s=d.state;
      $("standalone-history").innerHTML=(s.history||[]).map(h=>`<div class="result-answer"><span>${h.round}. ${escapeHtml(h.question)}</span><b>+${h.round_score}</b></div>`).join("") || "Раундов пока нет.";
    }).catch(e => $("standalone-history").textContent=e.message);
  }
})();