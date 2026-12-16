// Главная для гостей, вход, пошаговая регистрация с конструктором аватара, профиль и его редактирование.
"use strict";

// демо-вход: сервер создаёт аккаунт-песочницу с готовой пати и сразу пускает в лобби
function wireDemo() {
  $$("[data-demo]").forEach((b) => b.addEventListener("click", async () => {
    b.disabled = true;
    const ok = await act(async () => { await post("/api/auth/demo"); await loadMe(); go("#/party"); return true; });
    if (!ok) b.disabled = false;
  }));
}

PAGES.landing = function () {
  const st = S.meta.stats;
  view.innerHTML = `
  <section class="hero">
    <div>
            <h1>${t("Собери пати —<br>найди дом вместе")}</h1>
      <p class="lead">${t("Как лобби в игре: зови друзей и совместимых людей, ИИ покажет, насколько вы уживётесь, и подберёт квартиру, которая подходит всем — по бюджету и дороге до вуза.")}</p>
      <div class="cta">
        <button class="btn btn-big" data-demo><i class='ti ti-player-play' aria-hidden='true'></i> ${t("Попробовать за 1 клик")}</button>
        <a class="btn btn-ghost" href="#/register"><i class='ti ti-users-group' aria-hidden='true'></i> ${t("Создать аккаунт")}</a>
      </div>
      <p class="muted small" style="margin-top:10px">${t("Демо-вход без регистрации: сразу попадёшь в готовую пати на троих.")}
        <a href="#/homes">${t("Или посмотри жильё на карте")}</a></p>
      <div class="stats">
        <div><b>${S.meta.universities.length}</b><span class="muted">${t("вузов на карте")}</span></div>
        <div><b>${fmt(Object.values(st.listings).reduce((a, b) => a + b, 0))}</b><span class="muted">${t("объявлений на карте")}</span></div>
        <div><b>6</b><span class="muted">${t("ИИ-моделей")}</span></div>
      </div>
    </div>
    <div class="hero-ring">${tunduk([
        { id: 1, name: t("Айгерим"), avatar: { skin: 1, hair: 2, hairColor: 0, eyes: 1, mouth: 0, acc: 0, bg: 1 }, leader: true },
        { id: 2, name: t("Бекзат"), avatar: { skin: 2, hair: 0, hairColor: 0, eyes: 1, mouth: 0, acc: 3, bg: 0 } },
        { id: 3, name: t("Элиза"), avatar: { skin: 0, hair: 3, hairColor: 2, eyes: 2, mouth: 1, acc: 1, bg: 2 } }, null],
        [{ a: 1, b: 2, p: 0.91 }, { a: 1, b: 3, p: 0.84 }, { a: 2, b: 3, p: 0.72 }], 0.79, { label: "пример пати", animate: true })}</div>
  </section>
  ${mountains("after-hero")}
  <section class="section how">
    <h2>${t("Как это работает")}</h2>
    <ol class="how-steps">
      ${[["clipboard-list", "Ответь на 8 вопросов", "Режим сна, чистота, гости, курение, языки. Две минуты — и ИИ знает, с кем тебе будет спокойно."],
         ["users-group", "Собери пати", "Позови друзей или нажми «Кого позвать»: ИИ покажет, как изменится совместимость с каждым новым человеком."],
         ["alert-triangle", "Посмотри на слабое звено", "ИИ находит пару, где вероятнее всего будут споры, и объясняет почему. Договоритесь до переезда, а не после."],
         ["home-check", "Выберите квартиру вместе", "Подбор под бюджет и дорогу каждого. Мошенников и посредников ИИ помечает, а вы голосуете."]]
        .map(([ic, h, p]) => `<li><span class="how-ic"><i class='ti ti-${ic}' aria-hidden='true'></i></span><h3>${t(h)}</h3><p class="muted">${t(p)}</p></li>`).join("")}
    </ol>
  </section>
  <section class="section ai-checks">
    <div><h2>${t("Что проверяет ИИ")}</h2>
      <p class="muted">${t("Шесть моделей, у каждой — метрики на тестовых данных и сравнение с простым правилом.")} <a href="#/ai">${t("Как это считается")}</a></p></div>
    <ul class="checks-list">
      ${[["heart-handshake", "Совместимость соседей", "по анкете, а не по фото"], ["scale", "Честная цена", "сколько квартира стоит на самом деле"],
         ["shield-x", "Мошенники", "предоплата, чужие фото, цена слишком низкая"], ["receipt", "Посредники", "комиссия и один номер во многих объявлениях"],
         ["message-off", "Фильтр чата", "прячет схемы и увод в WhatsApp"], ["map-pin", "Дорога до вуза", "для каждого с его транспортом"]]
        .map(([ic, h, p]) => `<li><i class='ti ti-${ic}' aria-hidden='true'></i><div><b>${t(h)}</b><span class="muted small">${t(p)}</span></div></li>`).join("")}
    </ul>
  </section>
  <section class="section final-cta card">
    <h2>${t("Посмотри, как это выглядит изнутри")}</h2>
    <p class="muted">${t("Без регистрации: готовая пати на троих, заявка, чат и подбор квартир.")}</p>
    <button class="btn btn-big" data-demo><i class='ti ti-player-play' aria-hidden='true'></i> ${t("Попробовать за 1 клик")}</button>
  </section>`;
  runTunduk(view);
  wireDemo();
  $$("[data-invite-slot]").forEach((b) => b.addEventListener("click", () => go("#/register")));
};

PAGES.login = function (next) {
  view.innerHTML = `
  <div class="auth card">
    <h2>${t("Вход")}</h2>
    ${next ? `<p class="muted">${t("Войдите, чтобы открыть этот раздел.")}</p>` : ""}
    <form id="login">
      <div class="field"><label for="l-email">${t("Почта")}</label><input id="l-email" type="email" required autocomplete="email"></div>
      <div class="field"><label for="l-pass">${t("Пароль")}</label><input id="l-pass" type="password" required autocomplete="current-password"></div>
      <button class="btn" style="width:100%">${t("Войти")}</button>
    </form>
    <p class="muted small" style="text-align:center;margin-top:14px">${t("Нет аккаунта?")} <a href="#/register">${t("Регистрация")}</a></p>
    <hr><button class="btn btn-ghost" data-demo style="width:100%"><i class='ti ti-player-play' aria-hidden='true'></i> ${t("Войти как демо-студент")}</button>
  </div>`;
  wireDemo();
  $("#login").addEventListener("submit", async (e) => {
    e.preventDefault();
    await act(async () => {
      await post("/api/auth/login", { email: $("#l-email").value, password: $("#l-pass").value });
      await loadMe();
      go(next && next !== "login" ? `#/${next}` : "#/party");
    });
  });
};

// ---------- поля анкеты (общие для регистрации и редактирования профиля) ----------
const unis = () => S.meta.universities.map((u) => u.university);
function sel(id, label, options, value, hint = "") {
  return `<div class="field"><label for="${id}">${t(label)}</label><select id="${id}">${options.map(([v, l]) =>
    `<option value="${esc(v)}" ${String(v) === String(value) ? "selected" : ""}>${esc(t(l))}</option>`).join("")}</select>${hint ? `<div class="hint">${t(hint)}</div>` : ""}</div>`;
}
function rng(id, label, min, max, step, value, show) {
  return `<div class="field"><label for="${id}">${t(label)} <span class="range-value" data-for="${id}"></span></label>
    <input id="${id}" type="range" min="${min}" max="${max}" step="${step}" value="${value}" data-show="${show}"></div>`;
}
function chips(id, label, options, selected) {
  return `<div class="field"><label>${t(label)}</label><div class="chips" id="${id}">${options.map((o) =>
    `<button type="button" class="chip ${selected.includes(o) ? "on" : ""}" data-v="${esc(o)}">${esc(tv(o))}</button>`).join("")}</div></div>`;
}
const SHOW = {
  som: (v) => som(v), hour: (v) => hour(+v), five: (v) => `${v}/5`,
  clean: (v) => [t("не важна"), t("не очень"), t("средне"), t("важна"), t("очень важна")][v - 1],
  guests: (v) => [t("почти никогда"), t("редко"), t("иногда"), t("часто"), t("постоянно")][v - 1],
  noise: (v) => [t("очень тихий"), t("тихий"), t("средний"), t("шумный"), t("очень шумный")][v - 1],
  share: (v) => ({ 1: t("один в комнате"), 2: t("вдвоём"), 3: t("втроём") })[v],
};
function wireForm(root) {
  $$("input[type=range]", root).forEach((r) => {
    const out = $(`.range-value[data-for="${r.id}"]`, root);
    const upd = () => (out.textContent = SHOW[r.dataset.show](r.value));
    r.addEventListener("input", upd); upd();
  });
  $$(".chips .chip", root).forEach((c) => c.addEventListener("click", () => c.classList.toggle("on")));
}
const chipVals = (id) => $$(`#${id} .chip.on`).map((c) => c.dataset.v);

const STEPS = [
  // short = регистрация: только то, без чего не посчитать подбор. Остальное — в «Редактировать профиль».
  { title: "Учёба и жизнь", regTitle: "Вуз и бюджет", html: (p, short) => `
    ${sel("f-uni", "Университет", unis().map((u) => [u, u]), p.university)}
    ${short ? "" : `${sel("f-district", "Район, где живёшь или хочешь жить", S.meta.districts.map((d) => [d, d]), p.district)}
    <div class="row">${sel("f-occ", "Чем занимаешься", Object.entries(LBL.occupation), p.occupation)}
      ${sel("f-pay", "Как платишь за жильё", Object.entries(LBL.payment), p.payment)}</div>
    <div class="field"><label class="check"><input type="checkbox" id="f-deposit" ${p.deposit_ok ? "checked" : ""}>${t("Готов(а) внести залог")}</label></div>`}
    ${rng("f-budget", "Мой бюджет в месяц (моя доля)", 4000, 50000, 500, p.budget, "som")}
    <div class="row">${sel("f-transport", "Как добираюсь до вуза", Object.entries(LBL.transport), p.transport, p.transport === "ecar" ? "" : "Электрокар — бонус: дешёвое обслуживание, можно вместе ездить за продуктами")}
      ${rng("f-share", "Со сколькими готов делить комнату", 1, 3, 1, p.room_share_max, "share")}</div>
    ${short ? "" : `<div class="field"><label for="f-hobbies">${t("Хобби, работа, чем живёшь")}</label><input id="f-hobbies" type="text" maxlength="200" value="${esc(p.hobbies)}" placeholder="${t("например: бариста по выходным, футбол, гитара")}"></div>`}` },
  { title: "Анкета совместимости", html: (p) => `
    <p class="muted small">${t("Эти ответы ИИ сравнивает с другими людьми. Чем честнее — тем точнее подбор.")}</p>
    ${rng("f-bed", "Во сколько ложусь спать", 21, 28, 1, p.bedtime, "hour")}
    <div class="row">${rng("f-clean", "Насколько важна чистота", 1, 5, 1, p.cleanliness, "clean")}
      ${rng("f-guests", "Как часто зову гостей", 1, 5, 1, p.guests, "guests")}</div>
    ${rng("f-noise", "Насколько шумный образ жизни", 1, 5, 1, p.noise, "noise")}
    <div class="row"><div class="field"><label class="check"><input type="checkbox" id="f-smoke" ${p.smoking ? "checked" : ""}>${t("Я курю")}</label></div>
      <div class="field"><label class="check"><input type="checkbox" id="f-oksmoke" ${p.ok_with_smoking ? "checked" : ""}>${t("Нормально, если сосед курит")}</label></div></div>
    ${chips("f-langs", "Языки", S.meta.languages, p.languages)}
    ${chips("f-ints", "Интересы", S.meta.interests, p.interests)}` },
  { title: "Аватар и о себе", html: (p) => `
    <div class="avatar-builder">
      <div class="av-preview" id="av-preview"></div>
      <div class="av-controls" id="av-controls"></div>
    </div>
    <div class="row"><div class="field"><label for="f-tg">Telegram</label><input id="f-tg" type="text" maxlength="33" value="${esc(p.telegram)}" placeholder="@username"><div class="hint">${t("Видят только друзья и соседи по пати")}</div></div></div>
    <div class="field"><label for="f-about">${t("О себе")}</label><textarea id="f-about" rows="2" maxlength="500">${esc(p.about)}</textarea></div>
    <h3 class="small">${t("Фильтры соседей (по желанию)")}</h3>
    <div class="row">${sel("f-pgender", "Пол соседей", [["any", "любой"], ["same", "только мой пол"]], p.pref_gender)}
      <div class="row"><div class="field"><label for="f-amin">${t("Возраст от")}</label><input id="f-amin" type="number" min="16" max="60" value="${p.pref_age_min ?? ""}"></div>
        <div class="field"><label for="f-amax">${t("до")}</label><input id="f-amax" type="number" min="16" max="60" value="${p.pref_age_max ?? ""}"></div></div></div>
    ${sel("f-privacy", "Кто видит мою пати и дом", Object.entries(LBL.privacy), p.privacy_home)}` },
];

const AV_PARTS = [["skin", "Кожа"], ["hair", "Причёска"], ["hairColor", "Волосы"], ["eyes", "Глаза"], ["mouth", "Рот"], ["acc", "Аксессуар"], ["bg", "Цвет"]];
function avatarBuilder(state) {
  const draw = () => { $("#av-preview").innerHTML = avatarSVG(state, { size: 150 }); };
  $("#av-controls").innerHTML = AV_PARTS.map(([k, l]) => `
    <div class="av-row"><span>${t(l)}</span><button type="button" class="btn btn-small btn-ghost" data-k="${k}" data-d="-1">‹</button>
      <b data-v="${k}">${(state[k] ?? 0) + 1}/${AV.counts[k]}</b><button type="button" class="btn btn-small btn-ghost" data-k="${k}" data-d="1">›</button></div>`).join("")
    + `<button type="button" class="btn btn-small btn-amber" id="av-rand"><i class='ti ti-dice-5' aria-hidden='true'></i> ${t("Случайный")}</button>`;
  $$("#av-controls [data-k]").forEach((b) => b.addEventListener("click", () => {
    const k = b.dataset.k, n = AV.counts[k];
    state[k] = ((state[k] ?? 0) + +b.dataset.d + n) % n;
    $(`[data-v="${k}"]`).textContent = `${state[k] + 1}/${n}`;
    draw();
  }));
  $("#av-rand").addEventListener("click", () => { Object.assign(state, randomAvatar()); avatarBuilder(state); });
  draw();
}

function collectProfile(p) {
  const v = (id) => $(id)?.value;
  const num = (id) => (v(id) === "" || v(id) == null ? null : +v(id));
  const out = { ...p };
  if ($("#f-uni")) Object.assign(out, {
    university: v("#f-uni"), budget: +v("#f-budget"), transport: v("#f-transport"), room_share_max: +v("#f-share"),
  });
  if ($("#f-district")) Object.assign(out, {
    district: v("#f-district"), occupation: v("#f-occ"), payment: v("#f-pay"), deposit_ok: $("#f-deposit").checked, hobbies: v("#f-hobbies"),
  });
  if ($("#f-bed")) Object.assign(out, {
    bedtime: +v("#f-bed"), cleanliness: +v("#f-clean"), guests: +v("#f-guests"), noise: +v("#f-noise"),
    smoking: $("#f-smoke").checked, ok_with_smoking: $("#f-oksmoke").checked,
    languages: chipVals("f-langs"), interests: chipVals("f-ints"),
  });
  if ($("#f-tg")) Object.assign(out, {
    telegram: v("#f-tg").trim(), about: v("#f-about"), pref_gender: v("#f-pgender"),
    pref_age_min: num("#f-amin"), pref_age_max: num("#f-amax"), privacy_home: v("#f-privacy"),
  });
  return out;
}

const DEFAULT_PROFILE = () => ({
  name: "", gender: "м", age: 19, origin: "", university: unis()[0], district: S.meta.districts[0], occupation: "study",
  payment: "parents", deposit_ok: false, budget: 15000, transport: "transit", room_share_max: 2, hobbies: "", bedtime: 24,
  cleanliness: 3, guests: 3, noise: 3, smoking: false, ok_with_smoking: false, languages: ["русский"], interests: [],
  zodiac: "", telegram: "", about: "", pref_gender: "same", pref_age_min: null, pref_age_max: null, privacy_home: "friends",
  avatar: randomAvatar(),
});

PAGES.register = function () {
  if (S.me) return go("#/party");
  const p = DEFAULT_PROFILE();
  let step = 0;
  const REG = STEPS.slice(0, 2);  // аватар, о себе и фильтры — потом в профиле
  const titles = ["Аккаунт", ...REG.map((s) => s.regTitle || s.title)];
  const draw = () => {
    view.innerHTML = `
    <div class="auth card wide">
      <div class="steps">${titles.map((x, i) => `<span class="${i === step ? "on" : i < step ? "done" : ""}">${i + 1}. ${t(x)}</span>`).join("")}</div>
      <form id="reg">${step === 0 ? `
        <div class="row"><div class="field"><label for="r-email">${t("Почта")}</label><input id="r-email" type="email" required value="${esc(p.email || "")}"></div>
          <div class="field"><label for="r-pass">${t("Пароль")}</label><input id="r-pass" type="password" minlength="8" required value="${esc(p.password || "")}"><div class="hint">${t("минимум 8 символов")}</div></div></div>
        <div class="field"><label for="r-name">${t("Имя")}</label><input id="r-name" type="text" minlength="2" maxlength="40" required value="${esc(p.name)}"></div>
        <div class="row">${sel("r-gender", "Пол", [["м", "мужской"], ["ж", "женский"]], p.gender)}
          <div class="field"><label for="r-age">${t("Возраст")}</label><input id="r-age" type="number" min="16" max="60" required value="${p.age}"></div></div>
        <div class="field"><label>${t("С кем готов жить")}</label>
          <div class="seg seg-wide" id="r-pgender" role="radiogroup">${[["same", ""], ["any", "Неважно"]].map(([v, l]) =>
            `<button type="button" role="radio" data-v="${v}" class="${p.pref_gender === v ? "on" : ""}" aria-checked="${p.pref_gender === v}">${l ? t(l) : ""}</button>`).join("")}</div>
          <div class="hint">${t("Людей другого пола не будем предлагать в соседи. Поменять можно в профиле.")}</div></div>
        <p class="notice green small"><i class='ti ti-lock' aria-hidden='true'></i> ${t("Пароль хранится так, что его не видим даже мы. Пол и возраст нужны только для подбора соседей.")}</p>`
        : REG[step - 1].html(p, true)}
        <div class="wizard-nav">
          ${step ? `<button type="button" class="btn btn-ghost" id="back"><i class='ti ti-arrow-left' aria-hidden='true'></i> ${t("Назад")}</button>` : `<a href="#/login" class="muted small">${t("Уже есть аккаунт? Войти")}</a>`}
          <button class="btn">${step === titles.length - 1 ? `<i class='ti ti-users-group' aria-hidden='true'></i> ${t("Готово — в лобби")}` : t("Дальше")}</button>
        </div>
      </form>
    </div>`;
    wireForm(view);
    window.scrollTo(0, 0);
    // «Только с девушками / парнями» — подпись зависит от выбранного пола
    const sameLabel = () => { const b = $('#r-pgender [data-v="same"]'); if (b) b.textContent = t($("#r-gender").value === "ж" ? "Только с девушками" : "Только с парнями"); };
    if (step === 0) {
      sameLabel();
      $("#r-gender").addEventListener("change", sameLabel);
      $$("#r-pgender button").forEach((b) => b.addEventListener("click", () => {
        p.pref_gender = b.dataset.v;
        $$("#r-pgender button").forEach((x) => { x.classList.toggle("on", x === b); x.setAttribute("aria-checked", x === b); });
      }));
    }
    $("#back")?.addEventListener("click", () => { Object.assign(p, collectProfile(p)); step--; draw(); });
    $("#reg").addEventListener("submit", async (e) => {
      e.preventDefault();
      if (step === 0) Object.assign(p, { email: $("#r-email").value.trim(), password: $("#r-pass").value, name: $("#r-name").value.trim(),
        gender: $("#r-gender").value, age: +$("#r-age").value });
      else Object.assign(p, collectProfile(p));
      if (step === 2 && !p.languages.length) return toast(t("Выберите хотя бы один язык"), true);
      if (step === 0) {  // почту проверяем сразу, а не на последнем шаге
        try { await post("/api/auth/check-email", { email: p.email }); }
        catch (err) { toast(err.message, true); $("#r-email").focus(); return; }
      }
      if (step < titles.length - 1) { step++; draw(); return; }
      await act(async () => {
        try { await post("/api/auth/register", p); }
        catch (err) {  // ошибка в почте или пароле — вернуть на первый шаг, где их можно исправить
          if (/почт|Пароль|email|password/i.test(err.message)) { step = 0; draw(); }
          throw err;
        }
        await loadMe();
        toast(t("Добро пожаловать! Аватар и «о себе» можно настроить в профиле."));
        go("#/party");
      });
    });
  };
  draw();
};

// ---------- мой профиль ----------
function profileFacts(u) {
  const items = [
    `<i class='ti ti-school' aria-hidden='true'></i> ${esc(u.university)}`, u.district ? `<i class='ti ti-map-pin' aria-hidden='true'></i> ${esc(u.district)}` : "",
    `<i class='ti ti-briefcase' aria-hidden='true'></i> ${t(LBL.occupation[u.occupation] || "")}`, `<i class='ti ti-credit-card' aria-hidden='true'></i> ${t(LBL.payment[u.payment] || "")}${u.deposit_ok ? ` · ${t("готов к залогу")}` : ""}`,
    `<i class='ti ti-coin' aria-hidden='true'></i> ${som(u.budget)}`, `${LBL.transportIcon[u.transport] || ""} ${t(LBL.transport[u.transport] || "")}`,
    `<i class='ti ti-moon' aria-hidden='true'></i> ${t("сон в {x}", { x: hour(u.bedtime) })}`, `<i class='ti ti-spray' aria-hidden='true'></i> ${t("чистота {x}/5", { x: u.cleanliness })}`,
    u.smoking ? `<i class='ti ti-smoking' aria-hidden='true'></i> ${t("курит")}` : `<i class='ti ti-smoking-no' aria-hidden='true'></i> ${t("не курит")}`,
    `<i class='ti ti-bed' aria-hidden='true'></i> ${t("в комнате до {x}", { x: u.room_share_max })}`,
  ].filter(Boolean);
  return `<div class="facts-grid">${items.map((x) => `<span>${x}</span>`).join("")}</div>
    ${u.hobbies ? `<p><b>${t("Хобби и работа")}:</b> ${esc(u.hobbies)}</p>` : ""}
    ${u.about ? `<p class="muted">${esc(u.about)}</p>` : ""}
    <div>${u.languages.map((l) => `<span class="tag pro">${esc(tv(l))}</span>`).join("")}${u.interests.map((l) => `<span class="tag b-src">${esc(tv(l))}</span>`).join("")}</div>`;
}
function nameLine(u) {
  return `${esc(u.name)}${u.verified ? ` <span class="verified" title="${t("Проверен модератором")}"><i class='ti ti-rosette-discount-check' aria-hidden='true'></i></span>` : ""}`;
}

// Telegram-уведомления: блок в профиле. Показываем, только если на сервере настроен бот.
async function telegramBox() {
  const box = $("#tg-box"), tg = await api("/api/telegram");
  if (!box || !tg.enabled) return;
  box.innerHTML = `<h3><i class='ti ti-brand-telegram' aria-hidden='true'></i> ${t("Уведомления в Telegram")}</h3>
    ${tg.linked ? `<p class="small"><span class="badge b-low"><i class='ti ti-check' aria-hidden='true'></i> ${t("подключено")}</span> ${t("Приглашения, заявки и сообщения приходят в Telegram.")}</p>
      <button class="btn btn-small btn-ghost" id="tg-off">${t("Отключить")}</button>`
    : `<p class="muted small">${t("Приглашения в пати, заявки и новые сообщения будут приходить в Telegram. Откроется бот — нажми «Start».")}</p>
      <a class="btn btn-small" href="${esc(tg.link)}" target="_blank" rel="noopener noreferrer" id="tg-on"><i class='ti ti-brand-telegram' aria-hidden='true'></i> ${t("Подключить Telegram")}</a>`}<hr>`;
  $("#tg-off")?.addEventListener("click", async () => { await act(() => api("/api/telegram", { method: "DELETE" })); telegramBox(); });
  // после возврата из Telegram обновляем статус, чтобы сразу увидеть «подключено»
  $("#tg-on")?.addEventListener("click", () => window.addEventListener("focus", () => setTimeout(telegramBox, 800), { once: true }));
}

PAGES.profile = function (mode) {
  const me = S.me;
  if (mode !== "edit") {
    view.innerHTML = `
    <div class="split">
      <div class="card profile-card">
        <div class="profile-head">${avatarSVG(me.avatar, { size: 120 })}
          <div><h2>${nameLine(me)}</h2><div class="muted">${me.gender === "ж" ? t("женский") : t("мужской")}, ${me.age} · ${esc(me.origin || "")}</div>
            <div class="muted small">${esc(me.email)}${me.telegram ? ` · @${esc(me.telegram)}` : ""}</div>
            <a class="btn btn-small" href="#/profile/edit" style="margin-top:10px"><i class='ti ti-pencil' aria-hidden='true'></i> ${t("Изменить анкету")}</a></div></div>
        ${profileFacts(me)}
        ${me.verified ? "" : `<p class="notice small"><i class='ti ti-rosette-discount-check' aria-hidden='true'></i> ${t("Галочку «проверен» ставит модератор после проверки студенческого. Документы на сайт не загружаются.")}</p>`}
        <div class="actions-row">
          <a class="btn" href="#/profile/edit"><i class='ti ti-pencil' aria-hidden='true'></i> ${t("Редактировать")}</a>
          ${me.is_moderator ? `<a class="btn btn-amber" href="#/mod"><i class='ti ti-shield-check' aria-hidden='true'></i> ${t("Модерация")}</a>` : ""}
          <button class="btn btn-ghost" id="logout">${t("Выйти")}</button>
        </div>
      </div>
      <div class="card">
        <h3>${t("Приватность")}</h3>
        <p class="muted small">${t("Мою пати и дом видят")}: <b>${t(LBL.privacy[me.privacy_home])}</b>. ${t("Почту не видит никто. Telegram — только друзья и соседи по пати.")}</p>
        <div id="tg-box"></div>
        <h3>${t("Быстрые ссылки")}</h3>
        <div class="actions-row"><a class="btn btn-ghost" href="#/people/friends"><i class='ti ti-heart-handshake' aria-hidden='true'></i> ${t("Друзья")}</a><a class="btn btn-ghost" href="#/check"><i class='ti ti-search' aria-hidden='true'></i> ${t("Проверить объявление")}</a><a class="btn btn-ghost" href="#/ai"><i class='ti ti-sparkles' aria-hidden='true'></i> ${t("Как работает ИИ")}</a></div>
        <hr><button class="btn btn-danger btn-small" id="delete">${t("Удалить аккаунт")}</button>
      </div>
    </div>
    <div class="split" id="story" style="margin-top:20px"></div>`;
    storyBlock($("#story"), me).then(() => $("#story").classList.add("story-split"));
    $("#logout").addEventListener("click", async () => { await post("/api/auth/logout"); S.me = null; go("#/"); });
    telegramBox();
    $("#delete").addEventListener("click", async () => {
      if (!confirm(t("Удалить аккаунт навсегда? Анкета, сообщения и место в пати будут удалены."))) return;
      await act(async () => { await api("/api/me", { method: "DELETE" }); S.me = null; go("#/"); });
    });
    return;
  }
  const p = { ...me, avatar: { ...me.avatar } };
  view.innerHTML = `
  <form class="card wide-form" id="edit">
    <h2>${t("Редактировать профиль")}</h2>
    <div class="row"><div class="field"><label for="e-name">${t("Имя")}</label><input id="e-name" type="text" minlength="2" maxlength="40" value="${esc(p.name)}" required></div>
      <div class="field"><label for="e-origin">${t("Откуда ты")}</label><input id="e-origin" type="text" maxlength="60" value="${esc(p.origin || "")}"></div></div>
    <div class="row">${sel("e-gender", "Пол", [["м", "мужской"], ["ж", "женский"]], p.gender)}
      <div class="field"><label for="e-age">${t("Возраст")}</label><input id="e-age" type="number" min="16" max="60" value="${p.age}"></div></div>
    ${STEPS.map((s) => `<h3 class="section-title">${t(s.title)}</h3>${s.html(p)}`).join("")}
    <div class="wizard-nav"><a href="#/profile" class="btn btn-ghost">${t("Отмена")}</a><button class="btn">${t("Сохранить")}</button></div>
  </form>`;
  wireForm(view);
  avatarBuilder(p.avatar);
  $("#edit").addEventListener("submit", async (e) => {
    e.preventDefault();
    const body = collectProfile(p);
    Object.assign(body, { name: $("#e-name").value.trim(), origin: $("#e-origin").value.trim(), gender: $("#e-gender").value, age: +$("#e-age").value });
    for (const k of ["email", "id", "verified", "is_demo", "is_moderator", "party", "is_friend"]) delete body[k];
    await act(async () => { await api("/api/me", { method: "PUT", body }); await loadMe(); go("#/profile"); }, t("Сохранено"));
  });
};
