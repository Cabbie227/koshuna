// Соседи: лента запросов, анкеты с совместимостью, открытые пати; профиль другого человека; модерация.
"use strict";

// «Соседи» — где искать людей: лента запросов, анкеты с совместимостью и открытые пати.
const PEOPLE_TABS = [["feed", "Лента", "message-2"], ["all", "Анкеты", "id-badge-2"], ["parties", "Пати", "users-group"]];

PAGES.people = async function (sub = "feed") {
  const tab = ["all", "uni", "no_party", "friends"].includes(sub) ? "all" : sub === "parties" ? "parties" : "feed";
  view.innerHTML = `
  <header class="page-head"><div><h1>${t("Соседи")}</h1><p>${t({
    feed: "Напиши, кого ищешь, или ответь тем, кто уже ищет. Рядом с каждым — насколько вы уживётесь по мнению ИИ.",
    all: "Все анкеты, самые совместимые с тобой сверху.",
    parties: "Пати, где есть свободные места. Процент — какой станет совместимость пати, если ты вступишь.",
  }[tab])}</p></div>
    <nav class="seg" aria-label="${t("Соседи")}">${PEOPLE_TABS.map(([k, l, ic]) =>
      `<a class="${k === tab ? "on" : ""}" href="#/people/${k}"><i class='ti ti-${ic}' aria-hidden='true'></i> ${t(l)}</a>`).join("")}</nav>
  </header>
  <div id="tab"></div>`;
  return { feed: feedTab, all: () => peopleTab(sub === "feed" ? "all" : sub), parties: partiesTab }[tab]();
};

const ageUni = (u) => `${u.age}, ${esc(u.university)}`;
// «совпадаете: …; спорно: …» — обычным текстом, без плашек
function whyLine(why) {
  if (!why) return "";
  // одно живое предложение: «Совпадают по курению, похожий режим сна, но разный бюджет»
  const pros = why.pros.slice(0, 2).map((k) => t(LBL.pros[k])), cons = why.cons.slice(0, 1).map((k) => t(LBL.cons[k]));
  if (!pros.length && !cons.length) return "";
  const line = [pros.join(", "), cons.length ? (pros.length ? `${t("но")} ` : "") + cons[0] : ""].filter(Boolean).join(", ");
  return `<div class="why">${esc(line.charAt(0).toUpperCase() + line.slice(1))}</div>`;
}
const scoreCol = (p) => (p == null ? "<span></span>" : `<div class="score-col" style="color:${compatColor(p)}"><b>${pct(p)}</b><small>${t("с тобой")}</small></div>`);
const exampleTag = (u) => (u.is_demo ? `<span class="example-tag" title="${t("Демо-профиль: показывает, как это выглядит. Написать ему нельзя.")}">${t("пример")}</span>` : "");

// ---------- лента «Ищу соседей» ----------
async function feedTab() {
  const box = $("#tab");
  const L = await api("/api/party").catch(() => ({}));
  const leader = L.party && L.party.leader_id === S.me.id;
  box.innerHTML = `
  <form class="sheet composer" id="post-form">
    ${avatarSVG(S.me.avatar, { size: 44 })}
    <div>
      <label for="post-body" class="sr-only">${t("Кого ищешь")}</label>
      <textarea id="post-body" maxlength="400" placeholder="${t("Кого ищешь? Например: ищу соседку рядом с КГМА, до 15 000 сом, с февраля. Не курю, ложусь до 23.")}"></textarea>
      <div class="bar-row">
        ${leader ? `<label class="check small"><input type="checkbox" id="post-party" checked> ${t("от имени пати «{x}»", { x: esc(L.party.name) })}</label>` : ""}
        <span class="count" id="post-count">0 / 400</span>
        <button class="btn btn-small" id="post-send" disabled>${t("Опубликовать")}</button>
      </div>
    </div>
  </form>
  <p class="feed-note">${t("У каждого один запрос: новый заменяет старый, через 14 дней он исчезает. ИИ-фильтр прячет мошенников и рекламу.")}</p>
  <div class="section-head"><h2>${t("Кто ищет соседей")}</h2>
    <div class="seg"><button class="on" data-scope="all">${t("Все")}</button><button data-scope="uni">${t("Мой вуз")}</button></div></div>
  <div class="sheet" id="feed"><div class="spinner"></div></div>`;
  const ta = $("#post-body"), send = $("#post-send");
  ta.addEventListener("input", () => { $("#post-count").textContent = `${ta.value.length} / 400`; send.disabled = ta.value.trim().length < 10; });
  let scope = "all";
  const load = async () => {
    const { items } = await api(`/api/posts?scope=${scope}`);
    const real = items.filter((x) => !x.author.is_demo), demo = items.filter((x) => x.author.is_demo);
    $("#feed").innerHTML = items.length
      ? real.map(postRow).join("") + (demo.length ? (real.length ? `<div class="feed-divider">${t("Примеры от демо-профилей — так выглядят запросы")}</div>` : "") + demo.map(postRow).join("") : "")
      : emptyState(t("Пока никто не написал. Будь первым — расскажи, кого ищешь."));
    wirePersonButtons($("#feed"));
    $$("[data-del-post]").forEach((b) => b.addEventListener("click", async () => { if (await act(() => api(`/api/posts/${b.dataset.delPost}`, { method: "DELETE" }), t("Запрос удалён"))) load(); }));
    $$("[data-request]").forEach((b) => b.addEventListener("click", async () => {
      if (await act(() => post(`/api/parties/${b.dataset.request}/request`), t("Заявка отправлена — решает лидер"))) b.disabled = true;
    }));
  };
  $("#post-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    send.disabled = true;
    const r = await act(() => post("/api/posts", { body: ta.value.trim(), as_party: !!$("#post-party")?.checked }));
    if (r) { toast(r.hidden ? t("ИИ-фильтр скрыл запрос: похоже на мошенничество или рекламу") : t("Опубликовано")); ta.value = ""; $("#post-count").textContent = "0 / 400"; load(); }
    else send.disabled = false;
  });
  $$(".section-head .seg button").forEach((b) => b.addEventListener("click", () => {
    $$(".section-head .seg button").forEach((x) => x.classList.toggle("on", x === b)); scope = b.dataset.scope; load();
  }));
  await load();
}

function postRow(x) {
  const u = x.author, p = x.party;
  const free = p ? p.size_max - p.size : 0;
  const actions = x.mine
    ? `<button class="btn btn-small btn-danger" data-del-post="${x.id}">${t("Удалить")}</button>`
    : u.is_demo ? ""
    : p && !x.in_my_party ? `<button class="btn btn-small" data-request="${p.id}">${t("Попроситься в пати")}</button>
        <button class="btn btn-small btn-ghost" data-dm="${u.id}"><i class='ti ti-message-circle' aria-hidden='true'></i> ${t("Написать")}</button>`
    : `<button class="btn btn-small btn-ghost" data-dm="${u.id}"><i class='ti ti-message-circle' aria-hidden='true'></i> ${t("Написать")}</button>
        ${!u.party ? `<button class="btn btn-small btn-ghost" data-pinvite="${u.id}"><i class='ti ti-users-group' aria-hidden='true'></i> ${t("Позвать в пати")}</button>` : ""}`;
  return `<article class="row-item${x.mine ? " mine" : ""}">
    <a href="#/u/${u.id}" aria-hidden="true" tabindex="-1">${avatarSVG(u.avatar, { size: 44 })}</a>
    <div>
      <div class="who"><a href="#/u/${u.id}">${nameLine(u)}</a>${exampleTag(u)}<span class="meta">${ageUni(u)}</span><span class="meta">${ago(x.created_at)}</span></div>
      ${x.hidden ? `<div class="reasons"><i class='ti ti-eye-off' aria-hidden='true'></i> ${t("ИИ-фильтр скрыл этот запрос — другие его не видят. Перепиши без предоплаты, ссылок и номеров.")}</div>` : ""}
      <p class="text">${esc(x.body)}</p>
      ${p ? `<div class="party-inset"><span class="stack">${p.members.map((m) => avatarSVG(m.avatar, { size: 30 })).join("")}${Array.from({ length: Math.min(free, 4) }, () => `<span class="seat-free"></span>`).join("")}</span>
        <span class="small"><b>«${esc(p.name)}»</b> ${t("{a} из {b}", { a: p.size, b: p.size_max })}${p.budget_pp ? `, ${t("до {x} на человека", { x: som(p.budget_pp) })}` : ""}</span></div>` : ""}
      ${x.mine ? "" : whyLine(x.why)}
      ${actions ? `<div class="actions-row">${actions}</div>` : ""}
    </div>
    ${x.compat_kind === "party" && x.compatibility != null
      ? `<div class="score-col" style="color:${compatColor(x.compatibility)}"><b>${pct(x.compatibility)}</b><small>${t("пати с тобой")}</small></div>`
      : scoreCol(x.compatibility)}
  </article>`;
}

// ---------- анкеты ----------
async function peopleTab(scope) {
  const box = $("#tab");
  box.innerHTML = `
  <div class="section-head"><div class="seg">${[["all", "Все"], ["uni", "Мой вуз"], ["no_party", "Без пати"], ["friends", "Друзья"]].map(([s, l]) =>
    `<a class="${s === scope ? "on" : ""}" href="#/people/${s}">${t(l)}</a>`).join("")}</div>
    <input id="q" type="search" placeholder="${t("Поиск по имени")}" style="max-width:260px"></div>
  <div id="friend-reqs"></div>
  <div class="sheet" id="people"><div class="spinner"></div></div>`;
  const fr = await api("/api/friends");
  if (fr.incoming.length) {
    $("#friend-reqs").innerHTML = `<div class="card" style="margin-bottom:16px"><h3>${t("Заявки в друзья")}</h3>${fr.incoming.map((r) => `
      <div class="req">${avatarSVG(r.user.avatar, { size: 40 })}<a class="grow" href="#/u/${r.user.id}"><b>${esc(r.user.name)}</b></a>
        <button class="btn btn-small" data-fr="${r.request_id}/accept">${t("Принять")}</button><button class="btn btn-small btn-ghost" data-fr="${r.request_id}/decline">${t("Отклонить")}</button></div>`).join("")}</div>`;
    $$("[data-fr]").forEach((b) => b.addEventListener("click", async () => { await act(() => post(`/api/friends/${b.dataset.fr}`)); router(); }));
  }
  const load = async () => {
    const q = new URLSearchParams({ scope, search: $("#q").value });
    const { items } = await api(`/api/people?${q}`);
    $("#people").innerHTML = items.length ? items.map(personRow).join("") : emptyState(scope === "friends" ? t("Пока нет друзей — добавляйте людей из списка «Все».") : t("Никого не нашли."));
    wirePersonButtons($("#people"));
  };
  let timer;
  $("#q").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(load, 300); });
  await load();
}

function personRow(u) {
  const buttons = personButtons(u);
  return `<article class="row-item">
    <a href="#/u/${u.id}" aria-hidden="true" tabindex="-1">${avatarSVG(u.avatar, { size: 48 })}</a>
    <div>
      <div class="who"><a href="#/u/${u.id}">${nameLine(u)}</a>${exampleTag(u)}<span class="meta">${ageUni(u)}</span></div>
      <div class="meta">${t(LBL.occupation[u.occupation])}, ${t("до {x}", { x: som(u.budget) })}, ${t("ложится в {x}", { x: hour(u.bedtime) })}${u.party ? `. ${t("В пати")} «${esc(u.party.name)}»` : ""}</div>
      ${whyLine(u.why)}
      ${buttons ? `<div class="actions-row">${buttons}</div>` : ""}
    </div>
    ${scoreCol(u.compatibility)}
  </article>`;
}
// карточка для подбора и других мест, где нужна плитка
function personCard(u) { return `<div class="sheet">${personRow(u)}</div>`; }
function personButtons(u) {
  if (u.is_demo) return "";
  return `<button class="btn btn-small btn-ghost" data-dm="${u.id}"><i class='ti ti-message-circle' aria-hidden='true'></i> ${t("Написать")}</button>
    ${u.is_friend ? "" : `<button class="btn btn-small btn-ghost" data-friend="${u.id}"><i class='ti ti-heart-handshake' aria-hidden='true'></i> ${t("В друзья")}</button>`}
    ${!u.party ? `<button class="btn btn-small btn-ghost" data-pinvite="${u.id}"><i class='ti ti-users-group' aria-hidden='true'></i> ${t("Позвать в пати")}</button>` : ""}`;
}

// ---------- открытые пати ----------
async function partiesTab() {
  const box = $("#tab");
  const L = await api("/api/party");
  box.innerHTML = `
  <div class="section-head"><div class="seg"><button class="on" data-scope="open">${t("Все")}</button><button data-scope="uni">${t("Мой вуз")}</button></div>
    ${L.party ? `<a class="btn btn-small btn-ghost" href="#/party">${t("Моя пати")}</a>` : `<button class="btn btn-small" id="create">${t("Создать пати")}</button>`}</div>
  <div class="sheet" id="parties"><div class="spinner"></div></div>`;
  $("#create")?.addEventListener("click", () => partyForm(null));
  const load = async (scope) => {
    const { items } = await api(`/api/parties?scope=${scope}`);
    $("#parties").innerHTML = items.length ? items.map((p) => partyRow(p, !!L.party)).join("") : emptyState(t("Открытых пати пока нет — создай первую!"));
    $$("[data-request]", box).forEach((b) => b.addEventListener("click", async () => {
      if (await act(() => post(`/api/parties/${b.dataset.request}/request`), t("Заявка отправлена — решает лидер"))) b.disabled = true;
    }));
    $$("[data-share-party]", box).forEach((b) => b.addEventListener("click", () => shareTo("party", b.dataset.shareParty)));
  };
  $$(".section-head .seg button", box).forEach((b) => b.addEventListener("click", () => {
    $$(".section-head .seg button", box).forEach((x) => x.classList.toggle("on", x === b)); load(b.dataset.scope);
  }));
  await load("open");
}

function partyRow(p, inParty) {
  const free = p.size_max - p.size;
  return `<article class="row-item">
    <span class="party-inset" style="margin:0;padding:6px 8px"><span class="stack">${p.members.slice(0, 3).map((m) => avatarSVG(m.avatar, { size: 30 })).join("")}</span></span>
    <div>
      <div class="who"><b>${esc(p.name)}</b>${p.is_demo ? `<span class="example-tag">${t("пример")}</span>` : ""}<span class="meta">${t("{a} из {b}", { a: p.size, b: p.size_max })}, ${esc(p.university || "—")}</span></div>
      <div class="meta">${p.budget_pp ? t("до {x} на человека", { x: som(p.budget_pp) }) : ""}${p.budget_pp && free ? ", " : ""}${t("свободно мест: {x}", { x: free })}</div>
      ${p.description ? `<p class="text">${esc(p.description)}</p>` : ""}
      <div class="actions-row">${p.is_demo || inParty ? "" : `<button class="btn btn-small" data-request="${p.id}" ${!free ? "disabled" : ""}>${t("Попроситься")}</button>`}
        <button class="btn btn-small btn-ghost" data-share-party="${p.id}">${t("Отправить")}</button></div>
    </div>
    ${p.my_fit != null ? `<div class="score-col" style="color:${compatColor(p.my_fit)}"><b>${pct(p.my_fit)}</b><small>${t("с тобой")}</small></div>` : "<span></span>"}
  </article>`;
}
function wirePersonButtons(root) {
  $$("[data-dm]", root).forEach((b) => b.addEventListener("click", async () => {
    const r = await act(() => post("/api/dm", { user_id: +b.dataset.dm })); if (r) go(`#/chat/${encodeURIComponent(r.channel)}`);
  }));
  $$("[data-friend]", root).forEach((b) => b.addEventListener("click", async () => {
    const r = await act(() => post("/api/friends", { user_id: +b.dataset.friend }));
    if (r) { toast(r.status === "accepted" ? t("Теперь вы друзья") : t("Заявка в друзья отправлена")); b.disabled = true; }
  }));
  $$("[data-pinvite]", root).forEach((b) => b.addEventListener("click", async () => {
    const r = await act(() => post("/api/party/invite", { user_id: +b.dataset.pinvite }));
    if (r) { toast(r.status === "joined" ? t("Человек вступил в пати") : t("Приглашение отправлено")); b.disabled = true; }
  }));
}

PAGES.u = async function (id) {
  if (+id === S.me.id) return go("#/profile");
  const u = await api(`/api/users/${id}`);
  const fs = u.friend_status;
  view.innerHTML = `
  <div class="split">
    <div class="card profile-card">
      <div class="profile-head">${avatarSVG(u.avatar, { size: 120 })}
        <div><h2>${nameLine(u)}</h2><div class="muted">${u.gender === "ж" ? t("женский") : t("мужской")}, ${u.age}${u.origin ? " · " + esc(u.origin) : ""}</div>
          ${u.telegram ? `<a href="https://t.me/${encodeURIComponent(u.telegram)}" target="_blank" rel="noopener noreferrer"><i class='ti ti-brand-telegram' aria-hidden='true'></i> @${esc(u.telegram)}</a>` : ""}</div>
        <div class="pct" style="color:${compatColor(u.compatibility)}">${pct(u.compatibility)}<small class="muted" style="display:block;font-size:.75rem">${t("совместимость")}</small></div></div>
      <div style="margin:10px 0">${whyText(u.why)}</div>
      ${profileFacts(u)}
      ${u.party ? `<div class="notice green"><i class='ti ti-users-group' aria-hidden='true'></i> ${t("В пати")} <b>«${esc(u.party.name)}»</b>${u.party.home ? ` · <i class='ti ti-home' aria-hidden='true'></i> ${t("выбрали")}: ${u.party.home.rooms}${t("к")}, ${esc(u.party.home.district)}, ${som(u.party.home.price)}` : ""}</div>` : ""}
      <div class="actions-row">${u.is_demo ? `<span class="muted small">${t("демо-профиль: написать и пригласить нельзя")}</span>` : `
        <button class="btn btn-small" data-dm="${u.id}"><i class='ti ti-message-circle' aria-hidden='true'></i> ${t("Написать")}</button>
        ${fs === "accepted" ? `<button class="btn btn-small btn-ghost" id="unfriend">${t("Удалить из друзей")}</button>`
          : fs === "sent" ? `<span class="muted small">${t("заявка в друзья отправлена")}</span>`
          : fs === "incoming" ? `<button class="btn btn-small" id="accept-fr">${t("Принять в друзья")}</button>`
          : `<button class="btn btn-small btn-ghost" data-friend="${u.id}"><i class='ti ti-heart-handshake' aria-hidden='true'></i> ${t("В друзья")}</button>`}
        ${!u.party ? `<button class="btn btn-small btn-ghost" data-pinvite="${u.id}"><i class='ti ti-users-group' aria-hidden='true'></i> ${t("Позвать в пати")}</button>` : ""}`}</div>
    </div>
    ${S.me.is_moderator ? `<div class="card"><h3><i class='ti ti-shield-check' aria-hidden='true'></i> ${t("Модерация")}</h3><div class="actions-row">
      <button class="btn btn-small" data-mod="${u.verified ? "unverify" : "verify"}">${u.verified ? t("Снять галочку") : "<i class='ti ti-rosette-discount-check' aria-hidden='true'></i> " + t("Проверен")}</button>
      <button class="btn btn-small btn-danger" data-mod="ban">${t("Заблокировать")}</button><button class="btn btn-small btn-ghost" data-mod="unban">${t("Разблокировать")}</button></div></div>` : ""}
  </div>`;
  wirePersonButtons(view);
  $("#unfriend")?.addEventListener("click", async () => { await act(() => api(`/api/friends/${u.id}`, { method: "DELETE" })); router(); });
  $("#accept-fr")?.addEventListener("click", async () => { await act(() => post(`/api/friends/${u.friend_request_id}/accept`)); router(); });
  $$("[data-mod]").forEach((b) => b.addEventListener("click", async () => { await act(() => post(`/api/mod/users/${u.id}/${b.dataset.mod}`), t("Готово")); router(); }));
};

PAGES.mod = async function () {
  if (!S.me.is_moderator) return go("#/profile");
  const { items } = await api("/api/mod/queue");
  view.innerHTML = `<h2><i class='ti ti-shield-check' aria-hidden='true'></i> ${t("Модерация")}</h2><p class="muted small">${t("Сообщения, которые ИИ-фильтр пометил, и сообщения с жалобами.")}</p>
    <div class="card">${items.length ? `<table class="t"><tr><th>${t("Автор")}</th><th>${t("Сообщение")}</th><th>${t("Флаг ИИ")}</th><th>${t("Жалобы")}</th><th></th></tr>
      ${items.map((m) => `<tr><td><a href="#/u/${m.user_id}">${esc(m.name)}</a></td><td>${esc(m.body)}<div class="muted small">${esc(m.channel)}</div></td>
        <td>${m.flag ? `<span class="badge b-high">${t(LBL.flag[m.flag] || m.flag)}</span> ${pct(m.flag_score || 0)}` : "—"}</td><td>${m.reports}</td>
        <td><button class="btn btn-small btn-danger" data-del="${m.id}">${t("Удалить")}</button></td></tr>`).join("")}</table>` : `<p class="muted">${t("Очередь пуста.")}</p>`}</div>`;
  $$("[data-del]").forEach((b) => b.addEventListener("click", async () => { await act(() => api(`/api/messages/${b.dataset.del}`, { method: "DELETE" })); router(); }));
};
