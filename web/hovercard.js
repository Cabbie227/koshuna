// Карточка человека при наведении на аватар или имя: «В друзья», «Написать», «Позвать в пати»,
// а лидеру — «Удалить из пати». Всё под рукой, без перехода в профиль.
// На телефоне наведения нет — там те же кнопки в профиле человека (тап по аватару).
"use strict";

const HC = { cache: {}, show: 0, hide: 0, el: null, anchor: null, lobby: null, lobbyAt: 0 };
const canHover = window.matchMedia("(hover: hover) and (pointer: fine)").matches;

async function hcLobby() {
  if (!HC.lobby || Date.now() - HC.lobbyAt > 15000) {
    HC.lobby = await api("/api/party").catch(() => ({}));
    HC.lobbyAt = Date.now();
  }
  return HC.lobby;
}
function hcForget(id) { delete HC.cache[id]; HC.lobby = null; }
function hcHide() { HC.el?.remove(); HC.el = null; HC.anchor = null; }

function hcHTML(u, L) {
  const ic = (n) => `<i class='ti ti-${n}' aria-hidden='true'></i>`;
  const myP = L.party, lead = myP && myP.leader_id === S.me.id;
  const inMine = !!(myP && L.members?.some((m) => m.id === u.id));
  const fs = u.friend_status;
  const kick = lead && inMine ? `<button class="btn btn-small btn-danger" data-hc="kick">${ic("user-minus")} ${t("Удалить из пати")}</button>` : "";
  const btns = [
    fs === "accepted" ? `<span class="hc-state">${ic("heart-handshake")} ${t("вы друзья")}</span>`
      : fs === "sent" ? `<span class="hc-state">${ic("clock")} ${t("заявка в друзья отправлена")}</span>`
      : fs === "incoming" ? `<button class="btn btn-small" data-hc="accept">${ic("user-check")} ${t("Принять в друзья")}</button>`
      : `<button class="btn btn-small" data-hc="friend">${ic("user-plus")} ${t("В друзья")}</button>`,
    `<button class="btn btn-small btn-ghost" data-hc="dm">${ic("message-circle")} ${t("Написать")}</button>`,
    myP && !u.party && !inMine ? `<button class="btn btn-small btn-ghost" data-hc="invite">${ic("users-group")} ${t("Позвать в пати")}</button>` : "",
    kick,
  ];
  return `<div class="hc-top">${avatarSVG(u.avatar, { size: 56 })}
      <div class="grow"><b>${nameLine(u)}</b><div class="muted small">${u.age}, ${esc(u.university)}</div>
        ${u.party ? `<div class="muted small">${ic("users-group")} ${inMine ? t("в твоей пати") : `«${esc(u.party.name)}»`}</div>` : ""}</div>
      ${u.compatibility != null ? `<div class="score-col" style="color:${compatColor(u.compatibility)}"><b>${pct(u.compatibility)}</b><small>${t("с тобой")}</small></div>` : ""}</div>
    ${u.why ? `<div class="hc-why">${whyText(u.why)}</div>` : ""}
    <div class="hc-actions">${btns.filter(Boolean).join("")}</div>
    <a class="hc-link small" href="#/u/${u.id}">${t("Открыть профиль")}</a>`;
}

function hcPlace(el, a) {
  const r = a.getBoundingClientRect(), w = el.offsetWidth, h = el.offsetHeight, gap = 10;
  const below = r.bottom + gap + h < innerHeight || r.top - gap - h < 0;
  el.style.top = `${below ? r.bottom + gap : r.top - gap - h}px`;
  el.style.left = `${Math.max(12, Math.min(innerWidth - w - 12, r.left + r.width / 2 - w / 2))}px`;
}

async function hcOpen(a, force = false) {
  const id = +a.getAttribute("href").split("/").pop();
  if (!S.me || !id || id === S.me.id) return;
  HC.anchor = a;
  let u, L;
  try { [u, L] = await Promise.all([HC.cache[id] || api(`/api/users/${id}`), hcLobby()]); } catch { return; }
  HC.cache[id] = u;
  if (HC.anchor !== a || !a.isConnected) return;
  if (!HC.el || force) {
    HC.el?.remove();
    HC.el = document.createElement("div");
    HC.el.className = "hovercard";
    HC.el.setAttribute("role", "dialog");
    HC.el.setAttribute("aria-label", u.name);
    document.body.appendChild(HC.el);
    HC.el.addEventListener("mouseenter", () => clearTimeout(HC.hide));
    HC.el.addEventListener("mouseleave", () => { HC.hide = setTimeout(hcHide, 250); });
  }
  HC.el.innerHTML = hcHTML(u, L);
  hcPlace(HC.el, a);
  $$("[data-hc]", HC.el).forEach((b) => b.addEventListener("click", () => hcAct(b.dataset.hc, u, a)));
  $(".hc-link", HC.el).addEventListener("click", hcHide);
}

async function hcAct(what, u, a) {
  if (what === "dm") {
    const r = await act(() => post("/api/dm", { user_id: u.id }));
    if (r) { hcHide(); go(`#/chat/${encodeURIComponent(r.channel)}`); }
    return;
  }
  if (what === "kick") {
    hcHide();
    if (await kickMember(u.id, u.name)) { hcForget(u.id); router(); }
    return;
  }
  const calls = {
    friend: () => post("/api/friends", { user_id: u.id }),
    accept: () => post(`/api/friends/${u.friend_request_id}/accept`),
    invite: () => post("/api/party/invite", { user_id: u.id }),
  };
  const r = await act(calls[what]);
  if (!r) return;
  toast(what === "invite" ? (r.status === "joined" ? t("Человек вступил в пати") : t("Приглашение отправлено"))
    : what === "accept" || r.status === "accepted" ? t("Теперь вы друзья") : t("Заявка в друзья отправлена"));
  hcForget(u.id);
  if (what === "invite" && r.status === "joined") { hcHide(); return router(); }
  hcOpen(a, true);  // перерисовать карточку с новым состоянием («заявка отправлена»)
}

if (canHover) {
  document.addEventListener("mouseover", (e) => {
    if (e.target.closest(".hovercard")) return;
    const a = e.target.closest('a[href^="#/u/"]');
    if (!a) return;
    clearTimeout(HC.hide);
    if (a === HC.anchor) return;
    clearTimeout(HC.show);
    HC.show = setTimeout(() => hcOpen(a, true), 350);
  });
  document.addEventListener("mouseout", (e) => {
    const a = e.target.closest('a[href^="#/u/"]');
    if (!a || a.contains(e.relatedTarget)) return;
    clearTimeout(HC.show);
    if (a === HC.anchor) HC.hide = setTimeout(hcHide, 250);
  });
  window.addEventListener("scroll", hcHide, { passive: true });
  window.addEventListener("hashchange", hcHide);
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") hcHide(); });
}
