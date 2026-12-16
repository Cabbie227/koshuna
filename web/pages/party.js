// Пати — главная фишка. Лобби с подиумами (как в играх), приглашения/заявки, ИИ-совместимость,
// «кого позвать», и жильё для всей пати с голосованием.
"use strict";

function partyCard(p, { action = true } = {}) {
  const free = p.size_max - p.size;
  return `<article class="card party-card">
    <div class="party-top"><div><h3>${esc(p.name)} ${p.is_demo ? `<span class="badge b-src">${t("демо")}</span>` : ""}</h3>
      <div class="muted small"><i class='ti ti-school' aria-hidden='true'></i> ${esc(p.university || "—")} · ${p.size}/${p.size_max} · ${p.is_open ? t("открытая") : t("закрытая")}${p.budget_pp ? ` · ~${som(p.budget_pp)}` : ""}</div></div>
      ${p.my_fit != null ? `<div class="fit" style="color:${compatColor(p.my_fit)}">${pct(p.my_fit)}<small>${t("с тобой")}</small></div>` : ""}</div>
    ${p.description ? `<p class="muted small">${esc(p.description)}</p>` : ""}
    <div class="mini-lobby">${p.members.map((m) => `<a href="#/u/${m.id}" title="${esc(m.name)}">${avatarSVG(m.avatar, { size: 40 })}</a>`).join("")}
      ${Array.from({ length: Math.min(free, 6) }, () => `<span class="slot-mini">+</span>`).join("")}</div>
    ${action ? `<div class="actions-row"><button class="btn btn-small" data-request="${p.id}" ${p.is_demo || !free ? "disabled" : ""}>${t("Попроситься")}</button>
      <button class="btn btn-small btn-ghost" data-share-party="${p.id}">${t("Отправить в чат")}</button></div>` : ""}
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
  const ic = (n) => `<i class='ti ti-${n}' aria-hidden='true'></i>`;
  const seats = slots.map((m) => m && { id: m.id, name: m.name, avatar: m.avatar, leader: m.is_leader, href: `#/u/${m.id}`,
    note: `${LBL.transportIcon[m.transport] || ""} ${som(m.budget)}` });
  const pairs = [...(compat.pairs || [])].sort((x, y) => y.p - x.p);
  const pairColor = (q) => q === pairs[pairs.length - 1] && pairs.length > 1 || q.p < 0.45 ? "var(--red)" : q.p >= 0.7 ? "var(--green)" : "#C08425";
  const next = nextStep(p, members, requests, iAmLeader);
  view.innerHTML = `
  <div class="next-step">
    <div class="ns-icon">${ic(next.icon)}</div>
    <div class="grow"><div class="ns-label">${t("Что дальше")}</div><b>${next.text}</b>${next.hint ? `<div class="muted small">${next.hint}</div>` : ""}</div>
    ${next.btn ? `<a class="btn" href="${next.href}" ${next.id ? `id="${next.id}"` : ""}>${next.btn}</a>` : ""}
  </div>
  <div class="actions-row lobby-actions top">
    <a class="btn btn-ghost" href="#/party/homes">${ic("home")} ${t("Жильё для пати")}</a>
    <a class="btn btn-ghost" href="#/chat/${encodeURIComponent("party:" + p.id)}">${ic("message-circle")} ${t("Чат пати")}</a>
    <button class="btn btn-ghost" id="suggest-btn">${ic("sparkles")} ${t("Кого позвать")}</button>
    ${iAmLeader ? `<button class="btn btn-ghost" id="edit-party">${ic("settings")} ${t("Настройки")}</button>` : ""}
  </div>
  <div class="lobby">
    <section class="lobby-intro">
      <h1 class="party-name">${esc(p.name)}</h1>
      ${p.description ? `<p>${esc(p.description)}</p>` : ""}
      <dl class="party-facts">
        <div><dt>${t("Мест")}</dt><dd>${members.length} / ${p.size_max}</dd></div>
        ${p.budget_pp ? `<div><dt>${t("Бюджет")}</dt><dd>${t("до {x} на человека", { x: som(p.budget_pp) })}</dd></div>` : ""}
        <div><dt>${t("Вуз")}</dt><dd>${esc(p.university || "—")}</dd></div>
        <div><dt>${t("Кто живёт")}</dt><dd>${t(GENDER_ONLY[p.gender] || "Девушки и парни")}</dd></div>
        <div><dt>${t("Вход")}</dt><dd>${p.is_open ? ic("lock-open") + " " + t("открытая") : ic("lock") + " " + t("закрытая")}</dd></div>
      </dl>
    </section>
    ${tunduk(seats, compat.pairs || [], compat.score, { animate: true })}
    <aside class="pairs">
      <h2>${t("Кто с кем уживётся")}</h2>
      ${pairs.length ? pairs.slice(0, 6).map((q) => {
        const isWeak = weak && q.a === weak.a && q.b === weak.b && pairs.length > 1;
        return `<div class="pair ${isWeak ? "weak" : ""}"><div class="who"><span><i class="swatch" style="background:${pairColor(q)}"></i>${esc(byId[q.a]?.name)} ${t("и")} ${esc(byId[q.b]?.name)}</span><span>${pct(q.p)}</span></div>
          ${isWeak ? `<p><b>${t("Слабое звено")}: ${t("где могут быть споры")}</b><br>${(weak.why.weak?.length ? weak.why.weak : weak.why.cons).map((k) => `<span class="tag con">${t(LBL.cons[k])}</span>`).join("") || `<span class="muted small">${t("серьёзных расхождений нет")}</span>`}</p>` : ""}</div>`; }).join("")
        + (pairs.length > 6 ? `<p class="muted small">${t("и ещё {x} пар", { x: pairs.length - 6 })}</p>` : "")
        : `<p class="muted">${t("Позови хотя бы одного человека — ИИ посчитает, насколько вы уживётесь.")}</p>`}
      <p class="muted small" style="margin-top:12px">${t("Совместимость пати = половина от средней по всем парам + половина от самой слабой пары: одна конфликтная пара портит жизнь всем.")}</p>
    </aside>
  </div>
  ${mountains("lobby-mtn")}
  ${stageBlock(p, members, iAmLeader)}
  ${p.chosen_lid ? `<div class="notice green">${ic("home")} ${t("Пати выбрала квартиру")}: <a href="#/party/homes">${t("смотреть")}</a></div>` : ""}
  <div class="grid-2 section">
    <div class="card" id="requests"><h3>${t("Заявки в пати")}${requests.length ? ` <span class="count-pill">${requests.length}</span>` : ""}</h3>${requests.length ? requests.map((r) => `
      <div class="req">${avatarSVG(r.user.avatar, { size: 40 })}<div class="grow"><a href="#/u/${r.user.id}"><b>${esc(r.user.name)}</b></a><div class="muted small">${esc(r.user.university)}</div></div>
        ${iAmLeader ? `<button class="btn btn-small" data-ans="${r.id}/accept">${t("Принять")}</button><button class="btn btn-small btn-ghost" data-ans="${r.id}/decline">${t("Отклонить")}</button>` : `<span class="muted small">${t("решает лидер")}</span>`}</div>`).join("")
      : `<p class="muted small">${t("Пока никто не просился.")} ${p.is_open ? "" : t("Пати закрытая — в неё попадают только по приглашению.")}</p>`}
      ${invited.length ? `<h3 class="small" style="margin-top:12px">${t("Приглашены")}</h3>${invited.map((r) => `<div class="req">${avatarSVG(r.user.avatar, { size: 32 })}<span class="grow">${esc(r.user.name)}</span><span class="muted small">${t("ждём ответа")}</span></div>`).join("")}` : ""}
    </div>
    <div class="card" id="suggest-box"><h3><i class='ti ti-sparkles' aria-hidden='true'></i> ${t("Кого позвать")}</h3><p class="muted small">${t("ИИ перебирает людей без пати и считает, как изменится совместимость всей пати, если человек вступит.")}</p>
      <button class="btn btn-small" id="suggest-btn2">${t("Подобрать")}</button></div>
  </div>
  <div class="leave-row"><button class="btn btn-quiet" id="leave">${ic("door-exit")} ${t("Выйти из пати")}</button></div>`;

  runTunduk(view);
  wireStage(view, p);
  const loadSuggest = async () => {
    const box = $("#suggest-box");
    box.innerHTML = `<h3><i class='ti ti-sparkles' aria-hidden='true'></i> ${t("Кого позвать")}</h3><div class="spinner"></div>`;
    const s = await api("/api/party/suggest");
    box.innerHTML = `<h3><i class='ti ti-sparkles' aria-hidden='true'></i> ${t("Кого позвать")}</h3><p class="muted small">${t("Сейчас")}: ${s.base != null ? pct(s.base) : "—"}. ${t("Сортировка по тому, насколько вырастет совместимость.")}</p>
      ${s.items.map((u) => `<div class="req">${avatarSVG(u.avatar, { size: 40 })}<div class="grow"><a href="#/u/${u.id}"><b>${nameLine(u)}</b></a>
        <div class="muted small">${esc(u.university)} · ${som(u.budget)}</div></div>
        <div class="delta" style="color:${compatColor(u.new_score)}">${pct(u.new_score)}${s.base != null ? `<small>${u.delta >= 0 ? "+" : ""}${Math.round(u.delta * 100)}</small>` : ""}</div>
        <button class="btn btn-small" data-invite="${u.id}">${t("Позвать")}</button></div>`).join("")}`;
    $$("[data-invite]", box).forEach((b) => b.addEventListener("click", () => invite(+b.dataset.invite)));
  };
  const invite = async (uid) => {
    const r = await act(() => post("/api/party/invite", { user_id: uid }));
    if (r) { toast(r.status === "joined" ? t("Человек вступил в пати") : t("Приглашение отправлено")); router(); }
  };
  const openSuggest = (e) => { e?.preventDefault(); loadSuggest(); $("#suggest-box").scrollIntoView({ behavior: "smooth" }); };
  $("#suggest-btn").addEventListener("click", openSuggest);
  $("#ns-suggest")?.addEventListener("click", openSuggest);
  $("#ns-requests")?.addEventListener("click", (e) => { e.preventDefault(); $("#requests").scrollIntoView({ behavior: "smooth", block: "center" }); });
  $("#ns-stage")?.addEventListener("click", (e) => { e.preventDefault(); $(".stage-block")?.scrollIntoView({ behavior: "smooth", block: "center" }); });
  $("#suggest-btn2").addEventListener("click", loadSuggest);
  $$("[data-invite-slot]").forEach((b) => b.addEventListener("click", () => { loadSuggest(); $("#suggest-box").scrollIntoView({ behavior: "smooth" }); }));
  $$("[data-ans]").forEach((b) => b.addEventListener("click", async () => {
    await act(() => post(`/api/party-invites/${b.dataset.ans}`)); router();
  }));
  $("#leave").addEventListener("click", async () => {
    if (!confirm(t("Выйти из пати?"))) return;
    await act(() => post("/api/party/leave")); router();
  });
  $("#edit-party")?.addEventListener("click", () => partyForm(p, members));
};

// «Что дальше»: одна понятная подсказка и одна кнопка — в зависимости от того, где сейчас пати
function nextStep(p, members, requests, iAmLeader) {
  const free = p.size_max - members.length;
  const stage = p.stage || "people";
  if (requests.length && iAmLeader)
    return { icon: "user-plus", text: t("{x} хочет в пати — прими или отклони заявку", { x: esc(requests[0].user.name) }),
      hint: t("Сначала посмотри профиль и совместимость."), btn: t("К заявкам"), href: "#/party", id: "ns-requests" };
  if (stage === "living") {
    const d = p.days_together || 0;
    return { icon: "home-heart", text: t("Вы живёте вместе {x}", { x: daysWord(d) }),
      hint: p.reviews_open ? t("Оставьте друг другу отзывы — они помогут следующим соседям.") : t("Отзывы соседям откроются через 2 недели после отметки «Живём вместе» на сайте."),
      btn: p.reviews_open ? t("К отзывам") : "", href: "#/party", id: "ns-stage" };
  }
  if (p.chosen_lid)
    return { icon: "trophy", text: t("Квартира выбрана"), hint: iAmLeader ? t("Когда заедете — нажми «Живём вместе» и укажи дату.") : t("Когда заедете, лидер отметит «Живём вместе»."),
      btn: iAmLeader ? t("Отметить заезд") : t("Смотреть квартиру"), href: iAmLeader ? "#/party" : "#/party/homes", id: iAmLeader ? "ns-stage" : "" };
  if (stage === "home" || free <= 0)
    return { icon: "home-search", text: free <= 0 ? t("Пати собрана — пора искать квартиру") : t("Ищете квартиру"),
      hint: t("ИИ подберёт варианты под бюджет и дорогу каждого. Голосуйте — лидер выбирает."),
      btn: t("Жильё для пати"), href: "#/party/homes" };
  return { icon: "users-plus", text: free === 1 ? t("Осталось 1 свободное место — позови соседа") : t("Свободно мест: {x} — позови соседей", { x: free }),
    hint: t("ИИ подскажет, с кем совместимость пати вырастет. Можно и сразу смотреть квартиры."),
    btn: t("Кого позвать"), href: "#/party", id: "ns-suggest" };
}

async function kickMember(uid, name) {
  if (!confirm(t("Удалить {x} из пати? Человек получит уведомление.", { x: name }))) return false;
  return !!(await act(() => post("/api/party/kick", { user_id: uid }), t("{x} больше не в пати", { x: name })));
}

const GENDER_ONLY = { ж: "Только девушки", м: "Только парни" };

// окно создания и настроек пати; members — для лидера: список, из которого можно удалить человека
function partyForm(p, members = []) {
  const editing = !!p;
  // по умолчанию новая пати — только для своего пола: так чаще всего и снимают жильё
  p = p || { name: "", description: "", size_max: 4, budget_pp: S.me.budget, university: S.me.university, district: S.me.district, is_open: true, gender: S.me.gender };
  let gender = p.gender || "any";
  const others = members.filter((m) => m.id !== S.me.id);
  modal(`<h2>${editing ? t("Настройки пати") : t("Новая пати")}</h2>
    <form id="pf">
      <div class="field"><label for="p-name">${t("Название")}</label><input id="p-name" type="text" minlength="2" maxlength="40" required value="${esc(p.name)}" placeholder="${t("например: Ала-Тоо Squad")}"></div>
      <div class="field"><label>${t("Кто будет жить")}</label>
        <div class="seg seg-wide" id="p-gender" role="radiogroup">${[[S.me.gender, GENDER_ONLY[S.me.gender]], ["any", "Девушки и парни"]].map(([v, l]) =>
          `<button type="button" role="radio" data-g="${v}" class="${v === gender ? "on" : ""}" aria-checked="${v === gender}">${t(l)}</button>`).join("")}</div>
        <div class="hint">${t("В пати «только девушки» парней не позовут и не покажут её им — и наоборот.")}</div></div>
      <div class="field"><label for="p-desc">${t("Описание")}</label><input id="p-desc" type="text" maxlength="300" value="${esc(p.description || "")}" placeholder="${t("кого ищем, какой район")}"></div>
      ${rng("p-size", "Сколько человек будет жить", 2, 10, 1, p.size_max, "people")}
      ${rng("p-budget", "Бюджет на человека", 4000, 50000, 500, p.budget_pp || S.me.budget, "som")}
      <div class="row">${sel("p-uni", "Вуз", unis().map((u) => [u, u]), p.university)}${sel("p-district", "Район", S.meta.districts.map((d) => [d, d]), p.district)}</div>
      <div class="field"><label class="check"><input type="checkbox" id="p-open" ${p.is_open ? "checked" : ""}>${t("Открытая — в неё можно попроситься")}</label></div>
      ${others.length ? `<div class="field"><label>${t("Участники")}</label><div class="member-list">${others.map((m) => `
        <div class="req">${avatarSVG(m.avatar, { size: 36 })}<span class="grow">${esc(m.name)}</span>
          <button type="button" class="btn btn-small btn-danger" data-kick="${m.id}" data-name="${esc(m.name)}"><i class='ti ti-user-minus' aria-hidden='true'></i> ${t("Удалить из пати")}</button></div>`).join("")}</div></div>` : ""}
      <button class="btn" style="width:100%">${editing ? t("Сохранить") : "<i class='ti ti-users-group' aria-hidden='true'></i> " + t("Создать пати")}</button>
    </form>`, (root, close) => {
    SHOW.people = (v) => `${v} ${t("чел.")}`;
    wireForm(root);
    $$("#p-gender button", root).forEach((b) => b.addEventListener("click", () => {
      gender = b.dataset.g;
      $$("#p-gender button", root).forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-checked", x === b); });
    }));
    $$("[data-kick]", root).forEach((b) => b.addEventListener("click", async () => {
      if (await kickMember(+b.dataset.kick, b.dataset.name)) { close(); router(); }
    }));
    $("#pf", root).addEventListener("submit", async (e) => {
      e.preventDefault();
      const body = { name: $("#p-name").value.trim(), description: $("#p-desc").value.trim(), size_max: +$("#p-size").value,
        budget_pp: +$("#p-budget").value, university: $("#p-uni").value, district: $("#p-district").value, is_open: $("#p-open").checked, gender };
      const r = await act(() => api(editing ? "/api/parties/mine" : "/api/parties", { method: editing ? "PUT" : "POST", body }));
      if (r) { close(); toast(editing ? t("Сохранено") : t("Пати создана — зови людей!")); router(); }
    });
  });
}

async function noParty(L0) {
  view.innerHTML = `
  <div class="lobby">
    <section class="lobby-intro"><h1 class="party-name">${t("Лобби")}</h1>
      <p>${t("Ты пока не в пати. Создай свою или вступи в открытую — ИИ покажет, насколько ты впишешься.")}</p>
      <div class="actions-row" style="margin-top:18px"><button class="btn btn-big" id="create"><i class='ti ti-users-group' aria-hidden='true'></i> ${t("Создать пати")}</button>
        <a class="btn btn-big btn-ghost" href="#open-parties" id="to-open"><i class='ti ti-search' aria-hidden='true'></i> ${t("Найти открытую пати")}</a></div></section>
    ${tunduk([{ id: S.me.id, name: S.me.name, avatar: S.me.avatar, note: t("ждёт команду") }, null, null, null], [], null)}
    <div></div>
  </div>
  ${mountains("lobby-mtn")}
  ${L0.invites.length ? `<h2>${t("Тебя зовут")}</h2><div class="parties">${L0.invites.map((inv) => `
    <div>${partyCard(inv.party, { action: false })}<div class="actions-row" style="margin-top:-6px">
      <button class="btn btn-small" data-ans="${inv.id}/accept">${t("Принять")}</button><button class="btn btn-small btn-ghost" data-ans="${inv.id}/decline">${t("Отклонить")}</button></div></div>`).join("")}</div>` : ""}
  <div class="section-head" id="open-parties"><h2>${t("Открытые пати")}</h2>
    <div class="seg"><button class="on" data-scope="open">${t("Все")}</button><button data-scope="uni">${t("Мой вуз")}</button></div></div>
  <div class="parties" id="parties"><div class="spinner"></div></div>`;
  $("#create").addEventListener("click", () => partyForm(null));
  $("#to-open").addEventListener("click", (e) => { e.preventDefault(); $("#open-parties").scrollIntoView({ behavior: "smooth" }); });
  $$("[data-invite-slot]").forEach((b) => b.addEventListener("click", () => partyForm(null)));
  $$("[data-ans]").forEach((b) => b.addEventListener("click", async () => { await act(() => post(`/api/party-invites/${b.dataset.ans}`)); router(); }));
  const load = async (scope) => {
    const { items } = await api(`/api/parties?scope=${scope}`);
    $("#parties").innerHTML = items.length ? items.map((p) => partyCard(p)).join("") : emptyState(t("Открытых пати пока нет — создай первую!"));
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
  // «чем хорош вариант» — короткие причины из ИИ-оценки, чтобы баллы не были просто числом
  const pros = (f) => [
    f.headroom_pct >= 15 && ["wallet", t("дешевле предела каждого на {x}%", { x: f.headroom_pct })],
    f.max_commute <= 20 && ["clock", t("всем до вуза не больше {x} мин", { x: f.max_commute })],
    f.area_pp >= 20 && ["ruler-2", t("по {x} м² на человека", { x: f.area_pp })],
    f.below_market_pct >= 5 && ["trending-down", t("ниже рынка на {x}%", { x: f.below_market_pct })],
  ].filter(Boolean);
  const homeCard = (it, opt, rank) => {
    const l = it.listing || opt.listing;
    const fit = opt ? opt.fit : it;
    const voteBtns = opt ? `<div class="votes"><button class="vote ${opt.my_vote > 0 ? "on" : ""}" data-vote="${opt.lid}" data-v="${opt.my_vote > 0 ? 0 : 1}"><i class='ti ti-thumb-up' aria-hidden='true'></i> ${opt.likes}</button>
      <button class="vote ${opt.my_vote < 0 ? "on neg" : ""}" data-vote="${opt.lid}" data-v="${opt.my_vote < 0 ? 0 : -1}"><i class='ti ti-thumb-down' aria-hidden='true'></i> ${opt.dislikes}</button></div>` : "";
    const why = rank && fit ? pros(fit) : [];
    return `<article class="card listing ${H.chosen_lid === l.lid ? "chosen" : ""} ${rank ? "ranked" : ""}" data-lid="${l.lid}">
      ${H.chosen_lid === l.lid ? `<div class="chosen-tag"><i class='ti ti-trophy' aria-hidden='true'></i> ${t("Выбор пати")}</div>` : rank ? `<div class="rank-tag">${t("{x} место", { x: rank })}</div>` : ""}
      <div class="top"><div><b>${l.kind === "house" ? "<i class='ti ti-home-2' aria-hidden='true'></i> " + t("Дом") : "<i class='ti ti-building' aria-hidden='true'></i> " + t("Квартира")} · ${l.rooms}${t("к")}, ${Math.round(l.area)} м² · ${esc(l.district)}</b>
        ${opt?.added_by ? `<div class="muted small">${t("предложил(а)")} ${esc(opt.added_by)}</div>` : ""}</div>
        ${fit ? `<div class="score">${Math.round(fit.score)}<small>/100</small></div>` : ""}</div>
      <div style="margin-top:6px"><span class="price">${som(l.price)}</span> <span class="muted small">· ${fit ? t("по {x} на человека", { x: som(fit.per_person) }) : ""}</span></div>
      ${listingTerms(l)}
      ${why.length ? `<ul class="pros">${why.map(([ic, x]) => `<li><i class='ti ti-${ic}' aria-hidden='true'></i> ${x}</li>`).join("")}</ul>` : ""}
      ${listingBadges(l)}
      ${fit ? `${!fit.fits_all || fit.crowded ? `<div class="badges">${fit.fits_all ? "" : `<span class="badge b-high">${t("дорого для")}: ${fit.over_budget.map((u) => esc(names[u]?.name)).join(", ")}</span>`}
        ${fit.crowded ? `<span class="badge b-medium">${t("тесно: {x} чел. на комнату", { x: fit.people_per_room })}</span>` : ""}</div>` : ""}
        <div class="commutes">${commuteRow(fit)}</div>` : ""}
      <div class="actions-row">${voteBtns || `<button class="btn btn-small" data-add="${l.lid}"><i class='ti ti-plus' aria-hidden='true'></i> ${t("Предложить пати")}</button>`}
        ${iAmLeader ? `<button class="btn btn-small ${H.chosen_lid === l.lid ? "btn-ghost" : "btn-amber"}" data-choose="${H.chosen_lid === l.lid ? "" : l.lid}">${H.chosen_lid === l.lid ? t("Отменить выбор") : "<i class='ti ti-trophy' aria-hidden='true'></i> " + t("Выбрать")}</button>` : ""}
        ${l.url ? `<a class="btn btn-small btn-ghost" href="${esc(l.url)}" target="_blank" rel="noopener noreferrer"><i class='ti ti-external-link' aria-hidden='true'></i></a>` : ""}</div>
    </article>`;
  };
  view.innerHTML = `
  <div class="section-head"><div><a href="#/party" class="muted small"><i class='ti ti-arrow-left' aria-hidden='true'></i> ${t("в лобби")}</a><h2>${t("Жильё для пати")}</h2>
    <ol class="how-steps">
      <li><b>${t("ИИ подобрал")}</b> ${t("квартиры под бюджет и дорогу каждого — смотри ниже")}</li>
      <li><b>${t("Предложи пати")}</b> ${t("понравившийся вариант")}</li>
      <li><b>${t("Голосуйте")}</b> <i class='ti ti-thumb-up' aria-hidden='true'></i> / <i class='ti ti-thumb-down' aria-hidden='true'></i></li>
      <li><b>${t("Лидер выбирает")}</b> ${t("квартиру пати")}</li>
    </ol></div></div>
  <div class="split">
    <div class="sticky"><div id="map" class="map"></div></div>
    <div class="list">
      <h3><i class='ti ti-checkbox' aria-hidden='true'></i> ${t("Варианты пати")} (${H.options.length})</h3>
      ${H.options.length ? H.options.map((o) => homeCard({}, o)).join("") : `<p class="muted small">${t("Пока пусто — нажмите «Предложить пати» на любом варианте ниже или в разделе «Жильё».")}</p>`}
      <h3><i class='ti ti-sparkles' aria-hidden='true'></i> ${t("ИИ-подбор для всей пати")}</h3>
      ${H.picks.length ? H.picks.slice(0, 3).map((it, i) => homeCard(it, null, i + 1)).join("")
        + (H.picks.length > 3 ? `<details class="more-picks"><summary>${t("Ещё {x} вариантов", { x: H.picks.length - 3 })}</summary>${H.picks.slice(3).map((it) => homeCard(it)).join("")}</details>` : "")
        : emptyState(t("Не нашли вариантов: попробуйте поднять бюджет или разрешить больше людей в комнате."))}
    </div>
  </div>`;
  const map = makeMap("map");
  const pts = [];
  H.unis.forEach((u) => { L.marker([u.lat, u.lon], { icon: uniIcon(), zIndexOffset: 1000 }).bindTooltip(u.university).addTo(map); pts.push([u.lat, u.lon]); });
  const seen = new Set();
  [...H.options.map((o) => o.listing), ...H.picks.map((p) => p.listing)].forEach((l) => {
    if (seen.has(l.lid)) return; seen.add(l.lid);
    const color = l.lid === H.chosen_lid ? "#E2A03F" : l.is_broker ? "#5B4FA8" : "#2F7D5B";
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

// Плашки показываем только когда есть что сказать: проблемы с ценой, риск, посредник, реальный источник.
// Если всё чисто — одна зелёная плашка вместо четырёх.
function listingBadges(l) {
  const out = [];
  if (l.verdict !== "fair") out.push(`<span class="badge b-${l.verdict}">${t({ cheap: "подозрительно дёшево", over: "дороже рынка" }[l.verdict])}</span>`);
  if (l.risk_level !== "low") out.push(`<span class="badge b-${l.risk_level}">${t({ medium: "средний риск", high: "высокий риск" }[l.risk_level])} · ${pct(l.fraud_risk)}</span>`);
  if (l.is_broker) out.push(`<span class="badge b-broker" title="${esc(reasons(l.broker_reasons, LBL.broker))}"><i class='ti ti-receipt' aria-hidden='true'></i> ${t("посредник")}</span>`);
  if (!out.length) out.push(`<span class="badge b-low"><i class='ti ti-shield-check' aria-hidden='true'></i> ${t("честная цена, риска нет")}</span>`);
  if (l.source !== "synthetic") out.push(`<span class="badge b-real">${t(l.source === "real" ? (/lalafo\.kg/.test(l.url || "") ? "с lalafo" : "реальное") : "от пользователя")}</span>`);
  return `<div class="badges">${out.join("")}</div>${l.risk_level !== "low" && l.risk_reasons.length ? `<div class="reasons">${t("почему")}: ${esc(reasons(l.risk_reasons, LBL.risk))}</div>` : ""}`;
}

// «Отправить» квартиру или пати в чат пати или другу в личку
async function shareTo(type, id) {
  const [chats, fr] = await Promise.all([api("/api/chats"), api("/api/friends")]);
  const targets = chats.items.filter((c) => c.kind === "party" || c.kind === "dm").map((c) => ({ channel: c.channel, title: c.title, kind: c.kind }));
  for (const f of fr.friends) if (!targets.some((x) => x.title === f.user.name && x.kind === "dm")) targets.push({ user: f.user.id, title: f.user.name, kind: "dm" });
  modal(`<h3>${t("Отправить в чат")}</h3>${targets.length ? targets.map((x, i) => `<button class="share-target" data-i="${i}">${x.kind === "party" ? "<i class='ti ti-users-group' aria-hidden='true'></i>" : "<i class='ti ti-message-circle' aria-hidden='true'></i>"} ${esc(x.title)}</button>`).join("")
    : `<p class="muted">${t("Пока некому отправить: добавьте друзей или вступите в пати.")}</p>`}`, (root, close) => {
    $$("[data-i]", root).forEach((b) => b.addEventListener("click", async () => {
      const x = targets[+b.dataset.i];
      const channel = x.channel || (await api("/api/dm", { method: "POST", body: { user_id: x.user } })).channel;
      if (await act(() => post(`/api/chat?channel=${encodeURIComponent(channel)}`, { body: "", attach_type: type, attach_id: String(id) }), t("Отправлено"))) close();
    }));
  });
}
