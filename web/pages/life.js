// Жизнь после сбора пати: статус (ищем соседей → ищем квартиру → живём вместе), счётчик дней, ачивки,
// отзывы о соседях (пишут только те, кто жил вместе) и предложения квартир от хозяев.
"use strict";

const STAGES = [
  ["people", "Ищем соседей", "users-plus"],
  ["home", "Ищем квартиру", "home-search"],
  ["living", "Живём вместе", "home-heart"],
];
const stageOf = (k) => STAGES.find((s) => s[0] === k) || STAGES[0];
const ic = (n) => `<i class='ti ti-${n}' aria-hidden='true'></i>`;

function daysWord(n) {
  if (S.lang !== "ru") return t("{x} дн.", { x: n });
  const m10 = n % 10, m100 = n % 100;
  return `${n} ${m10 === 1 && m100 !== 11 ? "день" : m10 >= 2 && m10 <= 4 && (m100 < 12 || m100 > 14) ? "дня" : "дней"}`;
}

// плашка статуса для списков: «Живут вместе, 47 дней» (о чужой пати — в третьем лице)
const STAGE_THEY = { people: "Ищут соседей", home: "Ищут квартиру", living: "Живут вместе" };
function stageChip(p) {
  const [k, , icon] = stageOf(p.stage);
  return `<span class="stage-chip st-${k}">${ic(icon)} ${t(STAGE_THEY[k])}${k === "living" && p.days_together != null ? `, ${daysWord(p.days_together)}` : ""}</span>`;
}

// ачивки: в списке — только полученные (иконками), в лобби и профиле — все, неполученные бледные с подсказкой
function badgesRow(badges, { all = false } = {}) {
  const list = all ? badges : badges.filter((b) => b.earned);
  if (!list.length) return "";
  if (!all) return `<div class="badges">${list.map((b) => `<span class="badge-mini">${ic(b.icon)} ${t(b.title)}</span>`).join("")}</div>`;
  return `<div class="badges${all ? " all" : ""}">${list.map((b) => `<span class="badge-ach${b.earned ? " on" : ""}" title="${esc(b.earned ? t(b.title) : t("Как получить") + ": " + t(b.hint))}">
    <span class="ba-ic">${ic(b.icon)}</span>${all ? `<span><b>${t(b.title)}</b><small>${b.earned ? t("получено") : t(b.hint)}</small></span>` : ""}</span>`).join("")}</div>`;
}

// ---------- статус пати в лобби ----------
function stageBlock(p, members, iAmLeader) {
  const cur = STAGES.findIndex((s) => s[0] === (p.stage || "people"));
  return `<section class="stage-block">
    <ol class="stage-steps">${STAGES.map(([k, label, icon], i) => `<li class="${i < cur ? "done" : i === cur ? "on" : ""}">
      ${iAmLeader ? `<button type="button" data-stage="${k}" ${i === cur ? 'aria-current="step"' : ""}>` : "<span>"}
        <span class="ss-ic">${ic(i < cur ? "check" : icon)}</span>${t(label)}
      ${iAmLeader ? "</button>" : "</span>"}</li>`).join("")}</ol>
    ${p.stage === "living" && p.days_together != null
      ? `<p class="together"><b>${daysWord(p.days_together)}</b> ${t("живёте вместе")}<small>${t("с {x}", { x: new Date(p.moved_in).toLocaleDateString(S.lang, { day: "numeric", month: "long", year: "numeric" }) })}</small></p>`
      : `<p class="muted small">${iAmLeader ? t("Нажми на следующий шаг, когда пати к нему готова. Статус видят все — пати, которая ищет квартиру, видят хозяева и могут предложить жильё.")
        : t("Статус меняет лидер. Его видят все.")}</p>`}
    ${badgesRow(p.badges, { all: true })}
    ${p.stage === "living" && members.length > 1 ? `<div class="mates-review">${members.filter((m) => m.id !== S.me.id).map((m) => `
      <a class="btn btn-small btn-ghost" href="#/u/${m.id}/review">${avatarSVG(m.avatar, { size: 22 })} ${t("Отзыв о {x}", { x: esc(m.name) })}</a>`).join("")}
      ${p.reviews_open ? "" : `<span class="muted small">${t("Отзывы откроются через 14 дней после отметки «Живём вместе» на сайте.")}</span>`}</div>` : ""}
  </section>`;
}

function wireStage(root, p) {
  $$("[data-stage]", root).forEach((b) => b.addEventListener("click", async () => {
    const stage = b.dataset.stage;
    if (stage === p.stage) return;
    if (stage !== "living") {
      if (await act(() => post("/api/party/stage", { stage }), t("Статус обновлён"))) router();
      return;
    }
    const today = new Date().toISOString().slice(0, 10);
    modal(`<h2>${t("Живёте вместе?")}</h2>
      <p class="muted">${t("Укажи дату заезда — с неё пойдёт счётчик дней и ачивки. Отзывы друг о друге откроются через 2 недели после этой отметки.")}</p>
      <form id="mv"><div class="field"><label for="mv-date">${t("Дата заезда")}</label><input id="mv-date" type="date" max="${today}" value="${p.moved_in || today}" required></div>
      <button class="btn" style="width:100%">${ic("home-heart")} ${t("Мы заехали")}</button></form>`, (m, close) => {
      $("#mv", m).addEventListener("submit", async (e) => {
        e.preventDefault();
        if (await act(() => post("/api/party/stage", { stage: "living", moved_in: $("#mv-date", m).value }), t("Поздравляем с новосельем!"))) { close(); router(); }
      });
    });
  }));
}

// ---------- отзывы и история соседства в профиле ----------
const stars = (n) => `<span class="stars" aria-label="${t("{x} из 5", { x: n })}">${[1, 2, 3, 4, 5].map((i) => ic(i <= Math.round(n) ? "star-filled" : "star")).join("")}</span>`;

async function storyBlock(box, u, openReview = false) {
  const s = await api(`/api/users/${u.id}/story`);
  const mine = u.id === S.me.id, rv = s.reviews, my = rv.items.find((x) => x.mine);
  const period = (x) => `${new Date(x.since).toLocaleDateString(S.lang, { month: "short", year: "numeric" })} — ${x.until ? new Date(x.until).toLocaleDateString(S.lang, { month: "short", year: "numeric" }) : t("сейчас")}`;
  box.innerHTML = `
  <section class="card story" id="review">
    <div class="story-head"><div><h3>${t("Отзывы соседей")}</h3>
      <p class="muted small">${t("Пишут только те, кто прожил с человеком хотя бы {x} дней.", { x: s.min_days })}</p></div>
      ${rv.count ? `<div class="rating-big"><b>${String(rv.avg).replace(".", ",")}</b>${stars(rv.avg)}<small>${t("отзывов: {x}", { x: rv.count })}</small></div>` : ""}</div>
    ${rv.tags.length ? `<div class="tags">${rv.tags.map(([tag, n]) => `<span class="tag ${s.tags.minus.includes(tag) ? "con" : "pro"}">${t(tag)}${n > 1 ? ` · ${n}` : ""}</span>`).join("")}</div>` : ""}
    ${mine ? "" : s.can_review
      ? `<div class="review-cta"><span>${t("Вы прожили вместе {x}. Как {y} в роли соседа?", { x: daysWord(s.lived_with_me), y: esc(u.name) })}</span>
          <button class="btn btn-small" id="write-review">${ic("star")} ${my ? t("Изменить отзыв") : t("Оставить отзыв")}</button></div>`
      : `<p class="muted small">${ic("lock")} ${s.review_opens ? t("Отзыв откроется {x}: 14 дней считаем с того дня, когда статус «Живём вместе» отметили на сайте.", { x: new Date(s.review_opens).toLocaleDateString(S.lang, { day: "numeric", month: "long" }) })
        : s.lived_with_me ? t("Вы жили вместе {x} — отзыв можно оставить с {y} дней.", { x: daysWord(s.lived_with_me), y: s.min_days })
        : t("Оставить отзыв может только тот, кто жил с {x} в одной квартире.", { x: esc(u.name) })}</p>`}
    ${rv.items.length ? `<div class="reviews">${rv.items.map((r) => `<article class="review">
        <a href="#/u/${r.author.id}">${avatarSVG(r.author.avatar, { size: 36 })}</a>
        <div><div class="who"><a href="#/u/${r.author.id}"><b>${esc(r.author.name)}</b></a>${stars(r.rating)}<span class="muted small">${t("жили вместе {x}", { x: daysWord(r.days) })}</span></div>
          ${r.body ? `<p>${esc(r.body)}</p>` : ""}
          ${r.tags.length ? `<div class="tags">${r.tags.map((tag) => `<span class="tag ${s.tags.minus.includes(tag) ? "con" : "pro"}">${t(tag)}</span>`).join("")}</div>` : ""}</div>
      </article>`).join("")}</div>`
      : `<p class="muted">${mine ? t("Пока отзывов нет. Они появятся, когда поживёшь с соседями из пати.") : t("Пока отзывов нет.")}</p>`}
  </section>
  <section class="card">
    <h3>${t("Ачивки")}</h3>
    ${badgesRow(s.badges, { all: true })}
    ${s.stays.length ? `<h3 style="margin-top:18px">${t("История соседства")}</h3><ul class="stays">${s.stays.map((x) => `<li>
      <span class="ss-ic">${ic(x.until ? "home" : "home-heart")}</span><div><b>${esc(x.party_name)}</b>
      <div class="muted small">${period(x)}, ${daysWord(x.days)}, ${t("соседей: {x}", { x: x.mates })}</div></div></li>`).join("")}</ul>` : ""}
  </section>`;
  $("#write-review", box)?.addEventListener("click", () => reviewForm(u, my, s.tags, () => storyBlock(box, u)));
  if (openReview && s.can_review) { box.scrollIntoView({ behavior: "smooth" }); reviewForm(u, my, s.tags, () => storyBlock(box, u)); }
}

function reviewForm(u, existing, tags, done) {
  let rating = existing?.rating || 0;
  const picked = new Set(existing?.tags || []);
  modal(`<h2>${t("Отзыв о {x}", { x: esc(u.name) })}</h2>
    <form id="rv">
      <div class="field"><label>${t("Как сосед в целом")}</label><div class="star-pick" role="radiogroup">${[1, 2, 3, 4, 5].map((i) =>
        `<button type="button" role="radio" data-r="${i}" aria-label="${t("{x} из 5", { x: i })}">${ic("star-filled")}</button>`).join("")}</div></div>
      <div class="field"><label>${t("Что было хорошо")}</label><div class="chips">${tags.plus.map((x) => `<button type="button" class="chip" data-tag="${esc(x)}">${t(x)}</button>`).join("")}</div></div>
      <div class="field"><label>${t("Что мешало")}</label><div class="chips">${tags.minus.map((x) => `<button type="button" class="chip con" data-tag="${esc(x)}">${t(x)}</button>`).join("")}</div></div>
      <div class="field"><label for="rv-body">${t("Пара слов (по желанию)")}</label><textarea id="rv-body" maxlength="500" rows="3" placeholder="${t("Например: жили полгода, по деньгам и уборке без споров")}">${esc(existing?.body || "")}</textarea></div>
      <div class="actions-row"><button class="btn" id="rv-save" disabled>${t("Сохранить отзыв")}</button>
        ${existing ? `<button type="button" class="btn btn-danger" id="rv-del">${t("Удалить отзыв")}</button>` : ""}</div>
    </form>`, (m, close) => {
    const paint = () => {
      $$("[data-r]", m).forEach((b) => { b.classList.toggle("on", +b.dataset.r <= rating); b.setAttribute("aria-checked", +b.dataset.r === rating); });
      $$("[data-tag]", m).forEach((b) => b.classList.toggle("on", picked.has(b.dataset.tag)));
      $("#rv-save", m).disabled = !rating;
    };
    $$("[data-r]", m).forEach((b) => b.addEventListener("click", () => { rating = +b.dataset.r; paint(); }));
    $$("[data-tag]", m).forEach((b) => b.addEventListener("click", () => { picked.has(b.dataset.tag) ? picked.delete(b.dataset.tag) : picked.add(b.dataset.tag); paint(); }));
    $("#rv", m).addEventListener("submit", async (e) => {
      e.preventDefault();
      const r = await act(() => post(`/api/users/${u.id}/review`, { rating, tags: [...picked], body: $("#rv-body", m).value.trim() }), t("Отзыв сохранён"));
      if (r) { close(); done(); }
    });
    $("#rv-del", m)?.addEventListener("click", async () => {
      if (await act(() => api(`/api/users/${u.id}/review`, { method: "DELETE" }), t("Отзыв удалён"))) { close(); done(); }
    });
    paint();
  });
}

// ---------- хозяин предлагает квартиру пати ----------
async function lookingBlock(box) {
  if (!S.me) return;
  const [{ items }, mine] = await Promise.all([api("/api/parties/looking"), api("/api/my/listings")]);
  if (!items.length) { box.innerHTML = ""; return; }
  box.innerHTML = `<div class="section-head" style="margin-top:28px"><div><h2>${t("Пати ищут квартиру")}</h2>
      <p class="muted">${t("Эти компании уже собрались и ищут жильё. Предложи свою квартиру — она появится в их вариантах, а лидер получит сообщение.")}</p></div></div>
    <div class="sheet">${items.map((p) => `<article class="row-item">
      <span class="party-inset" style="margin:0;padding:6px 8px"><span class="stack">${p.members.slice(0, 3).map((m) => avatarSVG(m.avatar, { size: 30 })).join("")}</span></span>
      <div><div class="who"><b>${esc(p.name)}</b>${p.is_demo ? `<span class="example-tag">${t("пример")}</span>` : ""}<span class="meta">${t("{x} человек", { x: p.size })}, ${esc(p.university || "—")}</span></div>
        <div class="meta">${p.budget_pp ? t("до {x} на человека", { x: som(p.budget_pp) }) + ", " + t("всего до {x}", { x: som(p.budget_pp * p.size) }) : ""}</div>
        <div class="actions-row">${p.offered.length ? `<span class="hc-state">${ic("check")} ${t("вы предложили квартиру")}</span>`
          : `<button class="btn btn-small" data-offer="${p.id}">${ic("home-share")} ${t("Предложить квартиру")}</button>`}
          ${p.leader_id ? `<button class="btn btn-small btn-ghost" data-dm="${p.leader_id}">${ic("message-circle")} ${t("Написать лидеру")}</button>` : ""}</div></div>
      ${stageChip(p)}
    </article>`).join("")}</div>`;
  wirePersonButtons(box);
  $$("[data-offer]", box).forEach((b) => b.addEventListener("click", () => offerModal(items.find((p) => p.id === +b.dataset.offer), mine.items, () => lookingBlock(box))));
}

function offerModal(p, listings, done) {
  if (!listings.length) {
    toast(t("Сначала добавьте объявление — форма выше"), true);
    $("#sell-form, form")?.scrollIntoView({ behavior: "smooth" });
    return;
  }
  const total = (p.budget_pp || 0) * p.size;
  modal(`<h2>${t("Предложить квартиру пати «{x}»", { x: esc(p.name) })}</h2>
    <p class="muted small">${t("Квартира появится в вариантах пати, лидер получит сообщение с карточкой. Дальше договариваетесь в чате.")}</p>
    <div class="offer-list">${listings.map((l) => {
      const fits = !total || l.price <= total * 1.1, room = !l.max_people || l.max_people >= p.size;
      return `<button type="button" class="offer-item" data-lid="${l.lid}"><b>${l.rooms} ${t("комн.")}, ${Math.round(l.area)} м², ${som(l.price)}</b>
        <span class="small ${fits && room ? "ok" : "warn"}">${fits && room ? ic("check") + " " + t("подходит по бюджету и числу людей")
          : ic("alert-triangle") + " " + (!fits ? t("дороже их бюджета") : t("мест меньше, чем людей в пати"))}</span>
        <span class="muted small">${esc(l.address || l.district || "")}</span></button>`;
    }).join("")}</div>`, (m, close) => {
    $$("[data-lid]", m).forEach((b) => b.addEventListener("click", async () => {
      const r = await act(() => post(`/api/parties/${p.id}/offer`, { lid: b.dataset.lid }), t("Квартира предложена — лидер получил сообщение"));
      if (r) { close(); done(); }
    }));
  });
}
