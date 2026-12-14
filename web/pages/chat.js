// Чаты: чат пати и личка. Новые сообщения забираем раз в 2.5 секунды (polling).
// Сообщения, которые ИИ-фильтр счёл мошенничеством/рекламой/уводом в другой мессенджер, скрыты под предупреждением.
"use strict";

PAGES.chat = async function (channel) {
  const { items: chans } = await api("/api/chats");
  if (!chans.length && !channel) {
    view.innerHTML = `<h1>${t("Чаты")}</h1>` + emptyState(t("Здесь будут чат твоей пати и личные сообщения. Найди соседей в разделе «Люди» и напиши первым."),
      `<a class="btn" href="#/people">${t("Найти людей")}</a>`);
    return;
  }
  channel = channel || chans[0].channel;
  const titleOf = (c) => c.kind === "party" ? `<i class='ti ti-users-group' aria-hidden='true'></i> ${esc(c.title)}` : esc(c.title);
  const current = chans.find((c) => c.channel === channel) || { channel, kind: "dm", title: t("Личные сообщения") };
  view.innerHTML = `
  <div class="chat-layout">
    <aside class="card chat-list">${chans.map((c) => `
      <a class="chat-item ${c.channel === channel ? "on" : ""}" href="#/chat/${encodeURIComponent(c.channel)}">
        <span class="chat-ic">${c.kind === "dm" ? avatarSVG(c.user.avatar, { size: 36 }) : "<i class='ti ti-users-group' aria-hidden='true'></i>"}</span>
        <span class="grow"><b>${esc(c.title)}</b>
          <span class="muted small one-line">${c.last ? (c.last.hidden ? `<i class='ti ti-shield-check' aria-hidden='true'></i> ${t("скрыто ИИ-фильтром")}` : `${esc(c.last.name)}: ${(c.last.body ? esc(c.last.body) : t("вложение"))}`) : t("нет сообщений")}</span></span></a>`).join("")}
      <a class="chat-item" href="#/people"><span class="chat-ic"><i class='ti ti-plus' aria-hidden='true'></i></span><span class="grow muted">${t("Написать человеку")}</span></a>
    </aside>
    <section class="card chat-box">
      <header class="chat-head"><b>${titleOf(current)}</b>
        <span class="muted small">${current.kind === "party" ? t("видят только участники пати") : t("видите только вы двое")} · ${t("ИИ-фильтр скрывает мошенников и рекламу")}</span></header>
      <div class="safety small"><i class='ti ti-shield-check' aria-hidden='true'></i> ${t("Никогда не переводите предоплату незнакомцам и не уходите в WhatsApp по просьбе «хозяина» — это частая схема.")}</div>
      <div class="msgs" id="msgs"><div class="spinner"></div></div>
      <form class="chat-form" id="send">
        <input id="msg" type="text" maxlength="1000" placeholder="${t("Сообщение…")}" autocomplete="off">
        <button class="btn" aria-label="${t("Отправить")}"><i class='ti ti-send' aria-hidden='true'></i></button>
      </form>
    </section>
  </div>`;

  let last = 0;
  const box = $("#msgs");
  const render = (m) => {
    const hidden = m.hidden && !m.mine;
    const att = m.attachment;
    return `<div class="msg ${m.mine ? "mine" : ""}" data-id="${m.id}">
      ${m.mine ? "" : `<a href="#/u/${m.user.id}" class="msg-av">${avatarSVG(m.user.avatar, { size: 34 })}</a>`}
      <div class="bubble-msg ${m.flag ? "flagged" : ""}">
        ${m.mine ? "" : `<div class="msg-name">${esc(m.user.name)}${m.user.verified ? " <i class='ti ti-rosette-discount-check' aria-hidden='true'></i>" : ""}${m.user.is_moderator ? " <i class='ti ti-shield-check' aria-hidden='true'></i>" : ""}${m.user.is_demo ? ` <span class="muted">· ${t("демо")}</span>` : ""}</div>`}
        ${m.deleted ? `<i class="muted">${t("сообщение удалено")}</i>` : hidden
          ? `<div class="flag-note"><i class='ti ti-alert-triangle' aria-hidden='true'></i> ${t("Скрыто ИИ-фильтром")}: ${t(LBL.flag[m.flag] || m.flag)} <button class="linklike" data-show="${m.id}">${t("показать")}</button></div><div class="hidden-body" hidden>${esc(m.body)}</div>`
          : `${m.flag ? `<div class="flag-note"><i class='ti ti-alert-triangle' aria-hidden='true'></i> ${t(LBL.flag[m.flag] || m.flag)}${m.mine && m.hidden ? ` — ${t("другие видят это сообщение скрытым")}` : ""}</div>` : ""}${esc(m.body)}`}
        ${att && !m.deleted ? attachmentHTML(att) : ""}
        <div class="msg-meta">${(m.created_at || "").slice(11, 16)}
          ${!m.mine && !m.deleted ? `<button class="linklike" data-report="${m.id}" title="${t("Пожаловаться")}"><i class='ti ti-flag' aria-hidden='true'></i></button>` : ""}
          ${(m.mine || S.me.is_moderator) && !m.deleted ? `<button class="linklike" data-del="${m.id}" title="${t("Удалить")}"><i class='ti ti-trash' aria-hidden='true'></i></button>` : ""}</div>
      </div></div>`;
  };
  const poll = async () => {
    let data;
    try { data = await api(`/api/chat?channel=${encodeURIComponent(channel)}&after=${last}`); } catch (e) { if (!last) box.innerHTML = `<div class="empty">${esc(e.message)}</div>`; return; }
    if (!last) box.innerHTML = data.items.length ? "" : emptyState(t("Здесь пока тихо — напишите первым!"));
    if (!data.items.length) return;
    if (last === 0) box.innerHTML = "";
    const atBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 80;
    box.insertAdjacentHTML("beforeend", data.items.map(render).join(""));
    last = data.items[data.items.length - 1].id;
    if (atBottom || data.items.some((m) => m.mine)) box.scrollTop = box.scrollHeight;
  };
  box.addEventListener("click", async (e) => {
    const b = e.target.closest("button"); if (!b) return;
    if (b.dataset.show) { b.closest(".bubble-msg").querySelector(".hidden-body").hidden = false; b.remove(); }
    if (b.dataset.report) { const r = await act(() => post(`/api/messages/${b.dataset.report}/report`), t("Жалоба отправлена модератору")); if (r) b.disabled = true; }
    if (b.dataset.del) { if (await act(() => api(`/api/messages/${b.dataset.del}`, { method: "DELETE" }))) b.closest(".bubble-msg").innerHTML = `<i class="muted">${t("сообщение удалено")}</i>`; }
    if (b.dataset.join) { await act(() => post(`/api/parties/${b.dataset.join}/request`), t("Заявка отправлена — решает лидер")); }
    if (b.dataset.add) { await act(() => post("/api/party/options", { lid: b.dataset.add }), t("Добавлено в варианты пати")); }
  });
  $("#send").addEventListener("submit", async (e) => {
    e.preventDefault();
    const input = $("#msg"), body = input.value.trim();
    if (!body) return;
    const r = await act(() => post(`/api/chat?channel=${encodeURIComponent(channel)}`, { body }));
    if (r) {
      input.value = "";
      if (r.flag) toast(t("ИИ-фильтр пометил сообщение: {x}", { x: t(LBL.flag[r.flag]) }), true);
      poll();
    }
  });
  await poll();
  box.scrollTop = box.scrollHeight;
  S.timers.push(setInterval(poll, 2500));
  $("#msg").focus();
};

function attachmentHTML(att) {
  if (att.type === "listing") {
    const l = att.listing;
    return `<div class="attach"><i class='ti ti-home' aria-hidden='true'></i> <b>${l.kind === "house" ? t("Дом") : t("Квартира")} ${l.rooms}${t("к")} · ${esc(l.district)}</b> — ${som(l.price)}
      ${listingBadges(l)}<button class="btn btn-small btn-ghost" data-add="${l.lid}"><i class='ti ti-plus' aria-hidden='true'></i> ${t("Предложить пати")}</button></div>`;
  }
  const p = att.party;
  return `<div class="attach"><i class='ti ti-users-group' aria-hidden='true'></i> <b>${esc(p.name)}</b> · ${p.size}/${p.size_max}${p.compat != null ? ` · <i class='ti ti-heart-handshake' aria-hidden='true'></i> ${pct(p.compat)}` : ""}
    <div class="mini-lobby">${p.members.map((m) => avatarSVG(m.avatar, { size: 28 })).join("")}</div>
    ${p.is_open && !p.is_demo ? `<button class="btn btn-small" data-join="${p.id}">${t("Попроситься")}</button>` : ""}</div>`;
}
