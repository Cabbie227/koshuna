// Пати — главная фишка. Лобби с подиумами (как в играх), приглашения/заявки, ИИ-совместимость,
// «кого позвать», и жильё для всей пати с голосованием.
"use strict";

function compatRing(score, label) {
  if (score == null) return `<div class="ring empty"><b>—</b><span>${t(label)}</span></div>`;
  const deg = Math.round(score * 360);
  return `<div class="ring" style="--deg:${deg}deg;--c:${compatColor(score)}"><b>${pct(score)}</b><span>${t(label)}</span></div>`;
}

function partyCard(p, { action = true } = {}) {
  const free = p.size_max - p.size;
  return `<article class="card party-card">
    <div class="party-top"><div><h3>${esc(p.name)} ${p.is_demo ? `<span class="badge b-src">${t("демо")}</span>` : ""}</h3>
      <div class="muted small">🎓 ${esc(p.university || "—")} · ${p.size}/${p.size_max} · ${p.is_open ? t("открытая") : t("закрытая")}${p.budget_pp ? ` · ~${som(p.budget_pp)}` : ""}</div></div>
      ${p.my_fit != null ? `<div class="fit" style="color:${compatColor(p.my_fit)}">${pct(p.my_fit)}<small>${t("с тобой")}</small></div>` : ""}</div>
    ${p.description ? `<p class="muted small">${esc(p.description)}</p>` : ""}
    <div class="mini-lobby">${p.members.map((m) => `<a href="#/u/${m.id}" title="${esc(m.name)}">${avatarSVG(m.avatar, { size: 40 })}</a>`).join("")}
      ${Array.from({ length: Math.min(free, 6) }, () => `<span class="slot-mini">+</span>`).join("")}</div>
    ${action ? `<div class="actions-row"><button class="btn btn-small" data-request="${p.id}" ${p.is_demo || !free ? "disabled" : ""}>${t("Попроситься")}</button>
      <button class="btn btn-small btn-ghost" data-share-party="${p.id}">${t("Отправить")}</button></div>` : ""}
  </article>`;
}

PAGES.party = async function (sub) {
  if (sub === "homes") return partyHomes();
  const L0 = await api("/api/party");
  if (!L0.party) return noParty(L0);
  const { party: p, members, compat, pending } = L0;
  const iAmLeader = p.leader_id === S.me.id;
  const byId = Object.fromEntries(members.map((m) => [m.id, m]));
  const slots = Array.from({ length: p.size_max }, (_, i) => members[i] || null);
  const requests = pending.filter((x) => x.kind === "request"), invited = pending.filter((x) => x.kind === "invite");
  const weak = compat.weak;
  view.innerHTML = `
  <div class="lobby-head">
    <div><div class="muted small">${p.is_open ? "🔓 " + t("открытая пати") : "🔒 " + t("закрытая пати")} · 🎓 ${esc(p.university || "")}</div>
      <h1 class="party-name">${esc(p.name)}</h1>
      ${p.description ? `<p class="muted">${esc(p.description)}</p>` : ""}</div>
    ${compatRing(compat.score, "совместимость пати")}
  </div>
  <section class="stage">
    ${slots.map((m, i) => m ? `
      <a class="podium-slot" href="#/u/${m.id}" style="--i:${i}">
        ${m.is_leader ? `<div class="crown" title="${t("Лидер")}">👑</div>` : ""}
        <div class="podium-av">${avatarSVG(m.avatar, { size: 120, framed: false })}</div>
        <div class="stand"><b>${esc(m.name)}${m.verified ? " ✔" : ""}</b>
          <span>${LBL.transportIcon[m.transport] || ""} ${som(m.budget)}</span>
          ${m.avg_compat != null ? `<span style="color:${compatColor(m.avg_compat)}">🤝 ${pct(m.avg_compat)}</span>` : `<span class="muted">${t("ждём соседей")}</span>`}</div>
      </a>` : `
      <button class="podium-slot empty" data-invite-slot style="--i:${i}"><div class="plus">+</div><div class="stand"><b>${t("Пригласить")}</b><span>${t("свободно")}</span></div></button>`).join("")}
  </section>
  ${weak ? `<div class="notice ${weak.p >= 0.6 ? "green" : ""}">
    ${weak.p >= 0.6 ? "✅ " + t("Все пары совместимы") : "⚠️ " + t("Слабое звено")}: <b>${esc(byId[weak.a]?.name)}</b> + <b>${esc(byId[weak.b]?.name)}</b> — ${pct(weak.p)}.
    ${whyText(weak.why)}
    <div class="small">${t("Совместимость пати = половина от средней по всем парам + половина от самой слабой пары: одна конфликтная пара портит жизнь всем.")}</div></div>` : ""}
  <div class="actions-row lobby-actions">
    <a class="btn" href="#/party/homes">🏠 ${t("Жильё для пати")}</a>
    <a class="btn btn-ghost" href="#/chat/${encodeURIComponent("party:" + p.id)}">💬 ${t("Чат пати")}</a>
    <button class="btn btn-ghost" id="suggest-btn">🧠 ${t("Кого позвать")}</button>
    ${iAmLeader ? `<button class="btn btn-ghost" id="edit-party">⚙️ ${t("Настройки")}</button>` : ""}
    <button class="btn btn-danger" id="leave">${t("Выйти из пати")}</button>
  </div>
  ${p.chosen_lid ? `<div class="notice green">🏠 ${t("Пати выбрала квартиру")} — <a href="#/party/homes">${t("смотреть")}</a></div>` : ""}
  <div class="grid-2 section">
    <div class="card"><h3>${t("Заявки в пати")}</h3>${requests.length ? requests.map((r) => `
      <div class="req">${avatarSVG(r.user.avatar, { size: 40 })}<div class="grow"><a href="#/u/${r.user.id}"><b>${esc(r.user.name)}</b></a><div class="muted small">${esc(r.user.university)}</div></div>
        ${iAmLeader ? `<button class="btn btn-small" data-ans="${r.id}/accept">${t("Принять")}</button><button class="btn btn-small btn-ghost" data-ans="${r.id}/decline">${t("Отклонить")}</button>` : `<span class="muted small">${t("решает лидер")}</span>`}</div>`).join("")
      : `<p class="muted small">${t("Пока никто не просился.")} ${p.is_open ? "" : t("Пати закрытая — в неё попадают только по приглашению.")}</p>`}
      ${invited.length ? `<h3 class="small" style="margin-top:12px">${t("Приглашены")}</h3>${invited.map((r) => `<div class="req">${avatarSVG(r.user.avatar, { size: 32 })}<span class="grow">${esc(r.user.name)}</span><span class="muted small">${t("ждём ответа")}</span></div>`).join("")}` : ""}
    </div>
    <div class="card" id="suggest-box"><h3>🧠 ${t("Кого позвать")}</h3><p class="muted small">${t("ИИ перебирает людей без пати и считает, как изменится совместимость всей пати, если человек вступит.")}</p>
      <button class="btn btn-small" id="suggest-btn2">${t("Подобрать")}</button></div>
  </div>`;

  const loadSuggest = async () => {
    const box = $("#suggest-box");
    box.innerHTML = `<h3>🧠 ${t("Кого позвать")}</h3><div class="spinner"></div>`;
    const s = await api("/api/party/suggest");
    box.innerHTML = `<h3>🧠 ${t("Кого позвать")}</h3><p class="muted small">${t("Сейчас")}: ${s.base != null ? pct(s.base) : "—"}. ${t("Сортировка по тому, насколько вырастет совместимость.")}</p>
      ${s.items.map((u) => `<div class="req">${avatarSVG(u.avatar, { size: 40 })}<div class="grow"><a href="#/u/${u.id}"><b>${nameLine(u)}</b></a>
        <div class="muted small">${esc(u.university)} · ${som(u.budget)}</div></div>
        <div class="delta" style="color:${compatColor(u.new_score)}">${pct(u.new_score)}${s.base != null ? `<small>${u.delta >= 0 ? "+" : ""}${Math.round(u.delta * 100)}</small>` : ""}</div>
        <button class="btn btn-small" data-invite="${u.id}" ${u.is_demo ? `disabled title="${t("демо-профиль")}"` : ""}>${t("Позвать")}</button></div>`).join("")}`;
    $$("[data-invite]", box).forEach((b) => b.addEventListener("click", () => invite(+b.dataset.invite)));
  };
  const invite = async (uid) => {
    const r = await act(() => post("/api/party/invite", { user_id: uid }));
    if (r) { toast(r.status === "joined" ? t("Человек вступил в пати") : t("Приглашение отправлено")); router(); }
  };
  $("#suggest-btn").addEventListener("click", () => { loadSuggest(); $("#suggest-box").scrollIntoView({ behavior: "smooth" }); });
  $("#suggest-btn2").addEventListener("click", loadSuggest);
  $$("[data-invite-slot]").forEach((b) => b.addEventListener("click", () => { loadSuggest(); $("#suggest-box").scrollIntoView({ behavior: "smooth" }); }));
  $$("[data-ans]").forEach((b) => b.addEventListener("click", async () => {
    await act(() => post(`/api/party-invites/${b.dataset.ans}`)); router();
  }));
  $("#leave").addEventListener("click", async () => {
    if (!confirm(t("Выйти из пати?"))) return;
    await act(() => post("/api/party/leave")); router();
  });
  $("#edit-party")?.addEventListener("click", () => partyForm(p));
};

function partyForm(p) {
  const editing = !!p;
  p = p || { name: "", description: "", size_max: 4, budget_pp: S.me.budget, university: S.me.university, district: S.me.district, is_open: true };
  modal(`<h2>${editing ? t("Настройки пати") : t("Новая пати")}</h2>
    <form id="pf">
      <div class="field"><label for="p-name">${t("Название")}</label><input id="p-name" type="text" minlength="2" maxlength="40" required value="${esc(p.name)}" placeholder="${t("например: Ала-Тоо Squad")}"></div>
      <div class="field"><label for="p-desc">${t("Описание")}</label><input id="p-desc" type="text" maxlength="300" value="${esc(p.description || "")}" placeholder="${t("кого ищем, какой район")}"></div>
      ${rng("p-size", "Сколько человек будет жить", 2, 10, 1, p.size_max, "people")}
      ${rng("p-budget", "Бюджет на человека", 4000, 50000, 500, p.budget_pp || S.me.budget, "som")}
      <div class="row">${sel("p-uni", "Вуз", unis().map((u) => [u, u]), p.university)}${sel("p-district", "Район", S.meta.districts.map((d) => [d, d]), p.district)}</div>
      <div class="field"><label class="check"><input type="checkbox" id="p-open" ${p.is_open ? "checked" : ""}>${t("Открытая — в неё можно попроситься")}</label></div>
      <button class="btn" style="width:100%">${editing ? t("Сохранить") : "🎮 " + t("Создать пати")}</button>
    </form>`, (root, close) => {
    SHOW.people = (v) => `${v} ${t("чел.")}`;
    wireForm(root);
    $("#pf", root).addEventListener("submit", async (e) => {
      e.preventDefault();
      const body = { name: $("#p-name").value.trim(), description: $("#p-desc").value.trim(), size_max: +$("#p-size").value,
        budget_pp: +$("#p-budget").value, university: $("#p-uni").value, district: $("#p-district").value, is_open: $("#p-open").checked };
      const r = await act(() => api(editing ? "/api/parties/mine" : "/api/parties", { method: editing ? "PUT" : "POST", body }));
      if (r) { close(); toast(editing ? t("Сохранено") : t("Пати создана — зови людей!")); router(); }
    });
  });
}

async function noParty(L0) {
  view.innerHTML = `
  <div class="lobby-head"><div><h1 class="party-name">${t("Лобби")}</h1><p class="muted">${t("Ты пока не в пати. Создай свою или вступи в открытую — ИИ покажет, насколько ты впишешься.")}</p></div>
    <button class="btn btn-big" id="create">🎮 ${t("Создать пати")}</button></div>
  <section class="stage solo"><div class="podium-slot"><div class="podium-av">${avatarSVG(S.me.avatar, { size: 140, framed: false })}</div>
    <div class="stand"><b>${esc(S.me.name)}</b><span>${t("ждёт команду")}</span></div></div></section>
  ${L0.invites.length ? `<h2>${t("Тебя зовут")}</h2><div class="parties">${L0.invites.map((inv) => `
    <div>${partyCard(inv.party, { action: false })}<div class="actions-row" style="margin-top:-6px">
      <button class="btn btn-small" data-ans="${inv.id}/accept">${t("Принять")}</button><button class="btn btn-small btn-ghost" data-ans="${inv.id}/decline">${t("Отклонить")}</button></div></div>`).join("")}</div>` : ""}
  <div class="section-head"><h2>${t("Открытые пати")}</h2>
    <div class="seg"><button class="on" data-scope="open">${t("Все")}</button><button data-scope="uni">${t("Мой вуз")}</button></div></div>
  <div class="parties" id="parties"><div class="spinner"></div></div>`;
  $("#create").addEventListener("click", () => partyForm(null));
  $$("[data-ans]").forEach((b) => b.addEventListener("click", async () => { await act(() => post(`/api/party-invites/${b.dataset.ans}`)); router(); }));
  const load = async (scope) => {
    const { items } = await api(`/api/parties?scope=${scope}`);
    $("#parties").innerHTML = items.length ? items.map((p) => partyCard(p)).join("") : `<div class="card empty">${t("Открытых пати пока нет — создай первую!")}</div>`;
    $$("[data-request]").forEach((b) => b.addEventListener("click", async () => {
      if (await act(() => post(`/api/parties/${b.dataset.request}/request`), t("Заявка отправлена — решает лидер"))) b.disabled = true;
    }));
    $$("[data-share-party]").forEach((b) => b.addEventListener("click", () => shareTo("party", b.dataset.shareParty)));
  };
  $$(".seg button").forEach((b) => b.addEventListener("click", () => {
    $$(".seg button").forEach((x) => x.classList.toggle("on", x === b)); load(b.dataset.scope);
  }));
  load("open");
}

// ---------- жильё для пати ----------
async function partyHomes() {
  const H = await api("/api/party/homes");
  const names = Object.fromEntries(H.members.map((m) => [m.id, m]));
  const iAmLeader = (await api("/api/party")).party.leader_id === S.me.id;
  const commuteRow = (it) => Object.entries(it.commute).map(([uid, min]) =>
    `<span class="commute ${min > 40 ? "far" : ""}">${LBL.transportIcon[names[uid]?.transport] || ""} ${esc(names[uid]?.name)} ${min} ${t("мин")}</span>`).join("");
  const homeCard = (it, opt) => {
    const l = it.listing || opt.listing;
    const fit = opt ? opt.fit : it;
    const voteBtns = opt ? `<div class="votes"><button class="vote ${opt.my_vote > 0 ? "on" : ""}" data-vote="${opt.lid}" data-v="${opt.my_vote > 0 ? 0 : 1}">👍 ${opt.likes}</button>
      <button class="vote ${opt.my_vote < 0 ? "on neg" : ""}" data-vote="${opt.lid}" data-v="${opt.my_vote < 0 ? 0 : -1}">👎 ${opt.dislikes}</button></div>` : "";
    return `<article class="card listing ${H.chosen_lid === l.lid ? "chosen" : ""}" data-lid="${l.lid}">
      ${H.chosen_lid === l.lid ? `<div class="chosen-tag">🏆 ${t("Выбор пати")}</div>` : ""}
      <div class="top"><div><b>${l.kind === "house" ? "🏡 " + t("Дом") : "🏢 " + t("Квартира")} · ${l.rooms}${t("к")}, ${Math.round(l.area)} м² · ${esc(l.district)}</b>
        ${opt?.added_by ? `<div class="muted small">${t("предложил(а)")} ${esc(opt.added_by)}</div>` : ""}</div>
        ${fit ? `<div class="score">${Math.round(fit.score)}<small>/100</small></div>` : ""}</div>
      <div style="margin-top:6px"><span class="price">${som(l.price)}</span> <span class="muted small">· ${fit ? t("по {x} на человека", { x: som(fit.per_person) }) : ""}</span></div>
      ${listingBadges(l)}
      ${fit ? `<div class="badges">${fit.fits_all ? `<span class="badge b-low">✓ ${t("всем по бюджету")}</span>` : `<span class="badge b-high">${t("дорого для")}: ${fit.over_budget.map((u) => esc(names[u]?.name)).join(", ")}</span>`}
        ${fit.crowded ? `<span class="badge b-medium">${t("тесно: {x} чел. на комнату", { x: fit.people_per_room })}</span>` : ""}</div>
        <div class="commutes">${commuteRow(fit)}</div>` : ""}
      <div class="actions-row">${voteBtns || `<button class="btn btn-small" data-add="${l.lid}">➕ ${t("Предложить пати")}</button>`}
        ${iAmLeader ? `<button class="btn btn-small ${H.chosen_lid === l.lid ? "btn-ghost" : "btn-amber"}" data-choose="${H.chosen_lid === l.lid ? "" : l.lid}">${H.chosen_lid === l.lid ? t("Отменить выбор") : "🏆 " + t("Выбрать")}</button>` : ""}
        ${l.url ? `<a class="btn btn-small btn-ghost" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">↗</a>` : ""}</div>
    </article>`;
  };
  view.innerHTML = `
  <div class="section-head"><div><a href="#/party" class="muted small">← ${t("в лобби")}</a><h2>${t("Жильё для пати")}</h2>
    <p class="muted small" style="max-width:760px">${t("ИИ учитывает бюджет каждого, дорогу до вуза каждого с его транспортом, сколько человек готовы делить комнату, честность цены, риск мошенничества и посредников. Предлагайте варианты и голосуйте — лидер выбирает.")}</p></div></div>
  <div class="split">
    <div class="sticky"><div id="map" class="map"></div></div>
    <div class="list">
      <h3>🗳 ${t("Варианты пати")} (${H.options.length})</h3>
      ${H.options.length ? H.options.map((o) => homeCard({}, o)).join("") : `<p class="muted small">${t("Пока пусто — нажмите «Предложить пати» на любом варианте ниже или в разделе «Жильё».")}</p>`}
      <h3>🧠 ${t("ИИ-подбор для всей пати")}</h3>
      ${H.picks.length ? H.picks.map((it) => homeCard(it)).join("") : `<div class="card empty">${t("Не нашли вариантов: попробуйте поднять бюджет или разрешить больше людей в комнате.")}</div>`}
    </div>
  </div>`;
  const map = makeMap("map");
  const pts = [];
  H.unis.forEach((u) => { L.marker([u.lat, u.lon], { icon: uniIcon(), zIndexOffset: 1000 }).bindTooltip(u.university).addTo(map); pts.push([u.lat, u.lon]); });
  const seen = new Set();
  [...H.options.map((o) => o.listing), ...H.picks.map((p) => p.listing)].forEach((l) => {
    if (seen.has(l.lid)) return; seen.add(l.lid);
    const color = l.lid === H.chosen_lid ? "#FFB547" : l.is_broker ? "#6366F1" : "#0E7C66";
    L.circleMarker([l.lat, l.lon], { radius: 8, color: "#fff", weight: 2, fillColor: color, fillOpacity: 1 })
      .bindTooltip(`${l.rooms}${t("к")} · ${som(l.price)}`).on("click", () => $(`[data-lid="${l.lid}"]`)?.scrollIntoView({ behavior: "smooth", block: "center" }))
      .addTo(map);
    pts.push([l.lat, l.lon]);
  });
  if (pts.length) map.fitBounds(pts, { padding: [30, 30], maxZoom: 14 });
  $$("[data-vote]").forEach((b) => b.addEventListener("click", async () => { await act(() => post("/api/party/vote", { lid: b.dataset.vote, vote: +b.dataset.v })); router(); }));
  $$("[data-add]").forEach((b) => b.addEventListener("click", async () => { await act(() => post("/api/party/options", { lid: b.dataset.add }), t("Добавлено в варианты пати")); router(); }));
  $$("[data-choose]").forEach((b) => b.addEventListener("click", async () => { await act(() => post("/api/party/choose", { lid: b.dataset.choose })); router(); }));
}

// значки объявления: цена, риск, посредник — нужны и в «Жильё», и в чате
function listingBadges(l) {
  return `<div class="badges">
    <span class="badge b-${l.verdict}">${t({ cheap: "подозрительно дёшево", fair: "честная цена", over: "дороже рынка" }[l.verdict])}</span>
    <span class="badge b-${l.risk_level}">${t({ low: "низкий риск", medium: "средний риск", high: "высокий риск" }[l.risk_level])} · ${pct(l.fraud_risk)}</span>
    ${l.is_broker ? `<span class="badge b-broker" title="${esc(reasons(l.broker_reasons, LBL.broker))}">🧾 ${t("посредник")}</span>` : ""}
    ${l.source !== "synthetic" ? `<span class="badge b-real">${t(l.source === "real" ? "реальное" : "от пользователя")}</span>` : `<span class="badge b-src">${t("демо")}</span>`}
  </div>${l.risk_level !== "low" && l.risk_reasons.length ? `<div class="reasons">${t("почему")}: ${esc(reasons(l.risk_reasons, LBL.risk))}</div>` : ""}`;
}

// «Отправить» квартиру или пати в чат пати или другу в личку
async function shareTo(type, id) {
  const [chats, fr] = await Promise.all([api("/api/chats"), api("/api/friends")]);
  const targets = chats.items.filter((c) => c.kind === "party" || c.kind === "dm").map((c) => ({ channel: c.channel, title: c.title, kind: c.kind }));
  for (const f of fr.friends) if (!targets.some((x) => x.title === f.user.name && x.kind === "dm")) targets.push({ user: f.user.id, title: f.user.name, kind: "dm" });
  modal(`<h3>${t("Отправить в чат")}</h3>${targets.length ? targets.map((x, i) => `<button class="share-target" data-i="${i}">${x.kind === "party" ? "🎮" : "💬"} ${esc(x.title)}</button>`).join("")
    : `<p class="muted">${t("Пока некому отправить: добавьте друзей или вступите в пати.")}</p>`}`, (root, close) => {
    $$("[data-i]", root).forEach((b) => b.addEventListener("click", async () => {
      const x = targets[+b.dataset.i];
      const channel = x.channel || (await api("/api/dm", { method: "POST", body: { user_id: x.user } })).channel;
      if (await act(() => post(`/api/chat?channel=${encodeURIComponent(channel)}`, { body: "", attach_type: type, attach_id: String(id) }), t("Отправлено"))) close();
    }));
  });
}
