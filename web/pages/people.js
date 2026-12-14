// Люди с процентом совместимости, друзья, профиль другого человека, модерация.
"use strict";

PAGES.people = async function (scope = "all") {
  view.innerHTML = `
  <div class="section-head"><div><h2>${t("Люди")}</h2><p class="muted small">${t("Процент — совместимость с тобой по анкете (ИИ). Учитываются и твои фильтры пола и возраста, если ты их включил.")}</p></div>
    <input id="q" type="search" placeholder="${t("Поиск по имени")}" style="max-width:260px"></div>
  <div class="seg">${[["all", "Все"], ["uni", "Мой вуз"], ["no_party", "Без пати"], ["friends", "Друзья"]].map(([s, l]) =>
    `<a class="${s === scope ? "on" : ""}" href="#/people/${s}">${t(l)}</a>`).join("")}</div>
  <div id="friend-reqs"></div>
  <div class="mates" id="people"><div class="spinner"></div></div>`;
  const fr = await api("/api/friends");
  if (fr.incoming.length) {
    $("#friend-reqs").innerHTML = `<div class="card" style="margin:14px 0"><h3>${t("Заявки в друзья")}</h3>${fr.incoming.map((r) => `
      <div class="req">${avatarSVG(r.user.avatar, { size: 40 })}<a class="grow" href="#/u/${r.user.id}"><b>${esc(r.user.name)}</b></a>
        <button class="btn btn-small" data-fr="${r.request_id}/accept">${t("Принять")}</button><button class="btn btn-small btn-ghost" data-fr="${r.request_id}/decline">${t("Отклонить")}</button></div>`).join("")}</div>`;
    $$("[data-fr]").forEach((b) => b.addEventListener("click", async () => { await act(() => post(`/api/friends/${b.dataset.fr}`)); router(); }));
  }
  const load = async () => {
    const q = new URLSearchParams({ scope, search: $("#q").value });
    const { items } = await api(`/api/people?${q}`);
    $("#people").innerHTML = items.length ? items.map(personCard).join("") : emptyState(scope === "friends" ? t("Пока нет друзей — добавляйте людей из списка «Все».") : t("Никого не нашли."));
    wirePersonButtons($("#people"));
  };
  let timer;
  $("#q").addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(load, 300); });
  await load();
};

function personCard(u) {
  return `<article class="card mate">
    <div class="head"><a href="#/u/${u.id}">${avatarSVG(u.avatar, { size: 56 })}</a>
      <div><a href="#/u/${u.id}"><b>${nameLine(u)}</b></a><div class="muted small">${u.gender === "ж" ? "<i class='ti ti-gender-female' aria-hidden='true'></i>" : "<i class='ti ti-gender-male' aria-hidden='true'></i>"} ${u.age} · ${esc(u.university)}</div></div>
      <div class="pct" style="color:${compatColor(u.compatibility)}">${pct(u.compatibility)}</div></div>
    <div class="facts"><i class='ti ti-briefcase' aria-hidden='true'></i> ${t(LBL.occupation[u.occupation])} · <i class='ti ti-credit-card' aria-hidden='true'></i> ${t(LBL.payment[u.payment])} · <i class='ti ti-coin' aria-hidden='true'></i> ${som(u.budget)} · <i class='ti ti-moon' aria-hidden='true'></i> ${hour(u.bedtime)}</div>
    <div>${whyText(u.why)}</div>
    ${u.party ? `<div class="small muted" style="margin-top:6px"><i class='ti ti-users-group' aria-hidden='true'></i> ${t("в пати")} «${esc(u.party.name)}»</div>` : ""}
    <div class="actions-row">${personButtons(u)}</div>
  </article>`;
}
function personButtons(u) {
  if (u.is_demo) return `<span class="muted small">${t("демо-профиль: написать и пригласить нельзя")}</span>`;
  return `<button class="btn btn-small" data-dm="${u.id}"><i class='ti ti-message-circle' aria-hidden='true'></i> ${t("Написать")}</button>
    ${u.is_friend ? "" : `<button class="btn btn-small btn-ghost" data-friend="${u.id}"><i class='ti ti-heart-handshake' aria-hidden='true'></i> ${t("В друзья")}</button>`}
    ${!u.party ? `<button class="btn btn-small btn-ghost" data-pinvite="${u.id}"><i class='ti ti-users-group' aria-hidden='true'></i> ${t("В пати")}</button>` : ""}`;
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
