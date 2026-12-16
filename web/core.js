// koshuna — ядро сайта: состояние, перевод, запросы к API, роутер, мультяшные аватары.
// Страницы лежат в pages/*.js и регистрируются в PAGES. Без фреймворков — проще объяснить жюри.
"use strict";

const S = {
  lang: ["ru", "ky", "en"].includes(localStorage.getItem("lang")) ? localStorage.getItem("lang") : "ru",
  meta: null, me: null, maps: [], timers: [], nav: 0,
};
const PAGES = {};
const view = document.getElementById("view");

// ---------- перевод: ключ — русский текст; английский в i18n.js, кыргызский в ky.js ----------
const LANGS = [["ru", "РУ", "Русский"], ["ky", "КЫ", "Кыргызча"], ["en", "EN", "English"]];
const dict = () => ({ en: window.EN, ky: window.KY }[S.lang]);
function t(s, vars = {}) {
  let out = dict()?.[s] ?? s;
  for (const [k, v] of Object.entries(vars)) out = out.replaceAll(`{${k}}`, v);
  return out;
}
const tv = (v) => dict()?.[v] || v;
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => Math.round(n).toLocaleString("ru-RU").replace(/ | /g, " ");
const som = (n) => `${fmt(n)} ${t("сом")}`;
const pct = (x) => `${Math.round(x * 100)}%`;
const hour = (h) => `${String(h % 24).padStart(2, "0")}:00`;
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

async function api(path, opts = {}) {
  const nav = S.nav, method = opts.method || (opts.body ? "POST" : "GET");
  const res = await fetch(path, {
    credentials: "same-origin",
    method,
    headers: opts.body ? { "Content-Type": "application/json" } : {},
    body: opts.body ? JSON.stringify(opts.body) : undefined,
  });
  const data = await res.json().catch(() => ({}));
  // пользователь уже ушёл на другую страницу — старый ответ не должен её перерисовать
  if (method === "GET" && nav !== S.nav) throw Object.assign(new Error("stale"), { stale: true });
  if (!res.ok) {
    let msg = data.detail;
    if (Array.isArray(msg)) msg = msg.map((d) => {
      const f = d.loc?.slice(-1)[0];
      if (f === "email") return t("Проверь адрес почты — похоже, в нём ошибка");
      if (f === "password") return t("Пароль должен быть не короче 8 символов");
      return `${t(FIELD_NAMES[f] || f)}: ${t("проверь значение")}`;
    }).join("; ");
    const err = new Error(t(msg || "Что-то пошло не так"));
    err.status = res.status;
    throw err;
  }
  return data;
}
const post = (path, body = {}) => api(path, { method: "POST", body });

let toastTimer;
function toast(msg, isError = false) {
  const el = $("#toast");
  el.textContent = msg;
  el.className = `toast show${isError ? " error" : ""}`;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (el.className = "toast"), 3800);
}
// обёртка для кнопок: выполнить действие, показать ошибку, если что-то не так
async function act(fn, okMsg) {
  try { const r = await fn(); if (okMsg) toast(okMsg); return r; } catch (e) { if (!e.stale) toast(e.message, true); }
}

function modal(html, onMount) {
  const wrap = document.createElement("div");
  wrap.className = "modal-wrap";
  wrap.innerHTML = `<div class="modal card" role="dialog" aria-modal="true"><button class="modal-x" aria-label="${t("Закрыть")}">×</button>${html}</div>`;
  const close = () => wrap.remove();
  wrap.addEventListener("click", (e) => { if (e.target === wrap || e.target.classList.contains("modal-x")) close(); });
  document.body.appendChild(wrap);
  onMount?.(wrap.querySelector(".modal"), close);
  return close;
}

// ---------- мультяшный аватар (SVG): кожа, причёска, цвет волос, глаза, рот, аксессуар, фон ----------
const AV = {
  skin: ["#FBD9BE", "#EDB98A", "#D08B5B", "#AE5D29", "#6E4A35"],
  hairColor: ["#2A1B17", "#5A3A2C", "#A55728", "#D9B36C", "#B9B9C0", "#E0563F"],
  bg: ["#CFE7D9", "#FBE3B5", "#DDD8F3", "#F8D2CF", "#CFE3F3", "#F3DCC6"],   // светлый фон кружка
  shirt: ["#2F7D5B", "#E2A03F", "#5B4FA8", "#C4343E", "#3E7CB1", "#C0703A"], // одежда, кепка, платок
  counts: { skin: 5, hair: 7, hairColor: 6, eyes: 4, mouth: 4, acc: 5, bg: 6 },
};
function randomAvatar() {
  return Object.fromEntries(Object.entries(AV.counts).map(([k, n]) => [k, Math.floor(Math.random() * n)]));
}
// осветлить (k > 0) или затемнить (k < 0) цвет
function shade(hex, k) {
  const n = parseInt(hex.slice(1), 16), c = [n >> 16, (n >> 8) & 255, n & 255];
  return "#" + c.map((v) => Math.round(k < 0 ? v * (1 + k) : v + (255 - v) * k).toString(16).padStart(2, "0")).join("");
}
let AV_UID = 0;
function avatarSVG(a = {}, { size = 48, framed = true } = {}) {
  const g = (k) => Math.min(a[k] ?? 0, AV.counts[k] - 1);
  const skin = AV.skin[g("skin")], skinD = shade(skin, -0.14), skinDD = shade(skin, -0.28);
  const hc = AV.hairColor[g("hairColor")], hcL = shade(hc, 0.35);
  const bg = AV.bg[g("bg")], shirt = AV.shirt[g("bg")], shirtD = shade(shirt, -0.22);
  const hair = g("hair"), scarf = hair === 6, id = "av" + (++AV_UID);
  const ink = "#1B2238";
  const back = {
    2: `<path d="M29 56 Q26 16 60 17 Q94 16 91 56 L95 100 Q80 106 74 86 L46 86 Q40 106 25 100 Z" fill="${hc}"/>`,
    4: `<circle cx="60" cy="15" r="11" fill="${hc}"/><path d="M53 11 Q60 7 66 11" stroke="${hcL}" stroke-width="2" fill="none" stroke-linecap="round" opacity=".7"/>`,
    6: `<path d="M25 62 Q22 13 60 12 Q98 13 95 62 Q98 100 60 104 Q22 100 25 62Z" fill="${shirt}"/><path d="M33 34 Q60 12 87 34" stroke="${shade(shirt, 0.25)}" stroke-width="3" fill="none" stroke-linecap="round"/>`,
  }[hair] || "";
  const front = {
    0: `<path d="M33 54 Q31 19 60 20 Q89 19 87 54 Q83 37 66 35 Q60 40 54 35 Q37 37 33 54Z" fill="${hc}"/>`,
    1: `<path d="M35 47 Q36 24 60 23 Q84 24 85 47 Q73 32 60 32 Q47 32 35 47Z" fill="${hc}" opacity=".9"/>`,
    2: `<path d="M32 54 Q33 20 60 20 Q87 20 88 54 Q78 32 56 38 Q42 43 32 54Z" fill="${hc}"/>`,
    3: [[36, 44], [42, 32], [52, 25], [64, 24], [75, 28], [83, 37], [86, 48], [34, 54], [86, 56]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="9.5" fill="${hc}"/>`).join(""),
    4: `<path d="M33 54 Q31 21 60 22 Q89 21 87 54 Q82 35 60 34 Q38 35 33 54Z" fill="${hc}"/>`,
    5: `<path d="M31 56 Q28 18 63 20 Q92 22 89 56 Q86 38 76 32 Q58 42 39 37 Q34 45 31 56Z" fill="${hc}"/>`,
    6: "",
  }[hair];
  const shine = hair === 6 || hair === 3 ? "" : `<path d="M44 29 Q56 23 70 26" stroke="${hcL}" stroke-width="3" fill="none" stroke-linecap="round" opacity=".55"/>`;
  const brows = scarf ? `<path d="M44 47 Q50 44 55 46 M65 46 Q70 44 76 47" stroke="${ink}" stroke-width="2.4" fill="none" stroke-linecap="round" opacity=".8"/>`
    : `<path d="M43 47 Q49 43 55 45.5 M65 45.5 Q71 43 77 47" stroke="${hair === 4 || hair === 0 || hair === 5 || hair === 2 ? hc : shade(hc, -0.2)}" stroke-width="3" fill="none" stroke-linecap="round"/>`;
  const eye = (x) => [
    `<ellipse cx="${x}" cy="56" rx="3.6" ry="4.2" fill="${ink}"/><circle cx="${x + 1.3}" cy="54.4" r="1.3" fill="#fff"/>`,
    `<path d="M${x - 5} 57 Q${x} 51.5 ${x + 5} 57" stroke="${ink}" stroke-width="2.8" fill="none" stroke-linecap="round"/>`,
    `<ellipse cx="${x}" cy="56" rx="6" ry="6.4" fill="#fff"/><circle cx="${x + 0.8}" cy="57" r="3.6" fill="${ink}"/><circle cx="${x + 2}" cy="55.6" r="1.2" fill="#fff"/>`,
    `<path d="M${x - 5} 57.5 Q${x} 59.5 ${x + 5} 57.5" stroke="${ink}" stroke-width="2.8" fill="none" stroke-linecap="round"/>`,
  ][g("eyes")];
  const mouth = [
    `<path d="M51 70 Q60 78 69 70" stroke="${ink}" stroke-width="2.8" fill="none" stroke-linecap="round"/>`,
    `<path d="M49 68 Q60 84 71 68 Z" fill="#6B2430"/><path d="M53 76 Q60 80 67 76 Q60 73 53 76Z" fill="#E7727C"/><path d="M50 68.5 H70" stroke="#fff" stroke-width="2.4" stroke-linecap="round"/>`,
    `<path d="M53 72 Q60 74 67 72" stroke="${ink}" stroke-width="2.8" fill="none" stroke-linecap="round"/>`,
    `<ellipse cx="60" cy="72" rx="4.4" ry="5.4" fill="#6B2430"/><ellipse cx="60" cy="74.5" rx="2.6" ry="2" fill="#E7727C"/>`,
  ][g("mouth")];
  const acc = [
    "",
    `<g fill="#ffffff55" stroke="${ink}" stroke-width="2.6"><rect x="40" y="49" width="17" height="14" rx="6"/><rect x="63" y="49" width="17" height="14" rx="6"/></g><path d="M57 55 Q60 53 63 55" stroke="${ink}" stroke-width="2.4" fill="none"/>`,
    `<g fill="${ink}"><rect x="39" y="49" width="19" height="13" rx="5"/><rect x="62" y="49" width="19" height="13" rx="5"/><rect x="56" y="52" width="8" height="2.6"/></g><path d="M43 52 L48 52" stroke="#fff" stroke-width="2" stroke-linecap="round" opacity=".6"/><path d="M66 52 L71 52" stroke="#fff" stroke-width="2" stroke-linecap="round" opacity=".6"/>`,
    `<path d="M31 42 Q32 14 60 14 Q88 14 89 42 Z" fill="${shirt}"/><path d="M31 42 Q60 36 89 42" stroke="${shirtD}" stroke-width="3" fill="none"/><path d="M60 40 Q92 37 105 45 Q90 49 60 44Z" fill="${shirtD}"/><circle cx="60" cy="15" r="3" fill="${shirtD}"/>`,
    `<path d="M31 60 Q28 15 60 15 Q92 15 89 60" stroke="${ink}" stroke-width="5.5" fill="none" stroke-linecap="round"/><rect x="24" y="50" width="13" height="20" rx="6" fill="${shirt}" stroke="${ink}" stroke-width="2.5"/><rect x="83" y="50" width="13" height="20" rx="6" fill="${shirt}" stroke="${ink}" stroke-width="2.5"/>`,
  ][g("acc")];
  const faceRx = scarf ? 22 : 26, faceRy = scarf ? 25 : 29;
  return `<svg class="av" width="${size}" height="${size}" viewBox="0 0 120 120" aria-hidden="true">
    <defs><clipPath id="${id}"><circle cx="60" cy="60" r="60"/></clipPath><clipPath id="${id}f"><ellipse cx="60" cy="57" rx="${faceRx}" ry="${faceRy}"/></clipPath></defs>
    <g clip-path="${framed ? `url(#${id})` : "none"}">
    ${framed ? `<circle cx="60" cy="60" r="60" fill="${bg}"/><circle cx="60" cy="60" r="44" fill="#fff" opacity=".35"/>` : ""}
    ${back}
    <path d="M18 124 Q19 90 60 87 Q101 90 102 124 Z" fill="${shirt}"/>
    <path d="M60 87 Q101 90 102 124 L80 124 Q84 100 60 92Z" fill="${shirtD}" opacity=".55"/>
    <rect x="51" y="72" width="18" height="20" rx="6" fill="${skinD}"/>
    <path d="M51 86 Q60 95 69 86 L69 92 Q60 99 51 92Z" fill="${skinDD}" opacity=".35"/>
    ${scarf ? "" : `<path d="M50 90 L60 100 L70 90" stroke="${shade(shirt, 0.3)}" stroke-width="3" fill="none" stroke-linejoin="round"/>`}
    ${scarf ? "" : `<ellipse cx="34" cy="59" rx="6" ry="7" fill="${skin}"/><ellipse cx="35" cy="59.5" rx="2.6" ry="3.6" fill="${skinD}"/><ellipse cx="86" cy="59" rx="6" ry="7" fill="${skin}"/><ellipse cx="85" cy="59.5" rx="2.6" ry="3.6" fill="${skinD}"/>`}
    <ellipse cx="60" cy="57" rx="${faceRx}" ry="${faceRy}" fill="${skin}"/>
    <g clip-path="url(#${id}f)"><ellipse cx="${60 + faceRx * 0.9}" cy="62" rx="${faceRx * 0.55}" ry="${faceRy}" fill="${skinD}" opacity=".45"/>
      <ellipse cx="60" cy="${57 + faceRy}" rx="${faceRx}" ry="8" fill="${skinD}" opacity=".5"/></g>
    <ellipse cx="51" cy="43" rx="9" ry="5" fill="#fff" opacity=".22"/>
    ${front}${shine}
    <ellipse cx="44" cy="66" rx="5" ry="3.4" fill="#F26B6B" opacity=".28"/><ellipse cx="76" cy="66" rx="5" ry="3.4" fill="#F26B6B" opacity=".28"/>
    ${brows}${eye(50)}${eye(70)}
    <path d="M60 58 Q57.5 64 60 65.5 Q62 65.5 63 64.5" stroke="${skinDD}" stroke-width="2.2" fill="none" stroke-linecap="round"/>
    ${mouth}${acc}</g>
  </svg>`;
}


// ---------- подписи значений анкеты ----------
const LBL = {
  occupation: { study: "учусь", study_work: "учусь и работаю", work: "работаю" },
  payment: { parents: "платят родители", work: "плачу с работы", scholarship: "стипендия/грант", mixed: "смешанно" },
  transport: { transit: "общественный транспорт", bike: "велосипед", car: "машина", ecar: "электрокар" },
  transportIcon: { transit: "<i class='ti ti-bus' aria-hidden='true'></i>", bike: "<i class='ti ti-bike' aria-hidden='true'></i>", car: "<i class='ti ti-car' aria-hidden='true'></i>", ecar: "<i class='ti ti-bolt' aria-hidden='true'></i>" },
  privacy: { all: "все", friends: "только друзья", nobody: "никто" },
  pros: { sleep: "похожий режим сна", cleanliness: "одинаково про чистоту", smoking: "совпадают по курению",
    guests: "похоже про гостей", noise: "похожий уровень шума", language: "есть общий язык", interests: "общие интересы",
    budget: "близкий бюджет", same_uni: "один университет" },
  cons: { sleep: "разный режим сна", cleanliness: "по-разному про чистоту", smoking: "курение", guests: "разное отношение к гостям",
    noise: "разный уровень шума", language: "нет общего языка", interests: "мало общих интересов", budget: "разный бюджет",
    same_uni: "разные вузы" },
  risk: { below_market: "цена на {x}% ниже рынка", prepay: "просят предоплату/задаток", only_whatsapp: "связь только через WhatsApp",
    dup_photos: "{x} фото есть в других объявлениях", new_account: "аккаунт создан недавно", suspicious_words: "подозрительные слова в тексте" },
  broker: { commission: "просят комиссию", agency_words: "текст как у агентства", same_contact: "этот контакт в {x} объявлениях",
    markup: "цена выше рынка на {x}%" },
  flag: { scam: "похоже на мошенничество", ads: "реклама", offplatform: "зовут в другой мессенджер / контакты", reported: "много жалоб" },
};
const FIELD_NAMES = { email: "Почта", password: "Пароль", name: "Имя", age: "Возраст", budget: "Бюджет", telegram: "Telegram",
  languages: "Языки", title: "Название", body: "Сообщение" };
const whyText = (why) => [  // два главных плюса и один главный минус — больше глаз не читает
  ...why.pros.slice(0, 2).map((k) => `<span class="tag pro">${t(LBL.pros[k])}</span>`),
  ...why.cons.slice(0, 1).map((k) => `<span class="tag con">${t(LBL.cons[k])}</span>`),
].join("");
const reasons = (list, dict) => list.map((r) => t(dict[r.code] || r.code, { x: r.value })).join(", ");
function compatColor(p) { return p >= 0.7 ? "var(--green)" : p >= 0.45 ? "var(--amber-d)" : "var(--red)"; }

// ---------- карта ----------
function makeMap(id, center = [42.8746, 74.6033], zoom = 13) {
  const m = L.map(id).setView(center, zoom);
  L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 19, attribution: "© OpenStreetMap" }).addTo(m);
  S.maps.push(m);
  return m;
}
const uniIcon = () => L.divIcon({ className: "", html: `<img src="/logo.svg" width="36" height="36" alt="">`, iconSize: [36, 36], iconAnchor: [18, 34] });

// ---------- навигация ----------
const NAV = [
  ["party", "Пати", "<i class='ti ti-users-group' aria-hidden='true'></i>"], ["homes", "Жильё", "<i class='ti ti-home' aria-hidden='true'></i>"],
  ["people", "Соседи", "<i class='ti ti-heart-handshake' aria-hidden='true'></i>"], ["chat", "Чаты", "<i class='ti ti-message-circle' aria-hidden='true'></i>"],
];
function renderChrome(route) {
  document.documentElement.lang = S.lang;
  const base = NAV_GROUP[route.split("/")[0]] || route.split("/")[0];
  const nb = (r) => (["party", "chat", "people"].includes(r) ? `<span class="nb" data-nb="${r}"></span>` : "");
  $("#nav").innerHTML = NAV.map(([r, label]) => `<a href="#/${r}" class="${base === r ? "active" : ""}">${t(label)}${nb(r)}</a>`).join("");
  $("#footer").innerHTML = `<div class="foot-in">
    <span class="foot-brand"><img src="/logo.svg" alt="" width="22" height="22"> koshuna · ${t("соседи и жильё для студентов Бишкека")}</span>
    <nav class="foot-links"><a href="#/check">${t("Проверить объявление")}</a><a href="#/ai">${t("Как работает ИИ")}</a>
      <a href="https://github.com/Cabbie227/koshuna" target="_blank" rel="noopener noreferrer"><i class='ti ti-brand-github' aria-hidden='true'></i> GitHub</a></nav></div>`;
  const tabs = [...NAV.slice(0, 4), ["profile", "Профиль", "<i class='ti ti-user' aria-hidden='true'></i>"]];
  $("#tabbar").innerHTML = tabs.map(([r, label, ic]) => `<a href="#/${r}" class="${base === r ? "active" : ""}"><span>${ic}${nb(r)}</span>${t(label)}</a>`).join("");
  const dark = document.documentElement.dataset.theme === "dark";
  $("#theme").innerHTML = `<i class='ti ti-${dark ? "sun" : "moon"}' aria-hidden='true'></i>`;
  $("#theme").setAttribute("aria-label", t(dark ? "Светлая тема" : "Тёмная тема"));
  $("#theme").title = t(dark ? "Светлая тема" : "Тёмная тема");
  $("#lang").innerHTML = LANGS.map(([code, short, full]) =>
    `<button type="button" data-lang="${code}" class="${S.lang === code ? "on" : ""}" aria-pressed="${S.lang === code}" title="${full}">${short}</button>`).join("");
  $("#me-btn").innerHTML = S.me
    ? `<button type="button" class="bell" id="bell" aria-label="${t("Уведомления")}" aria-expanded="false"><i class='ti ti-bell' aria-hidden='true'></i><span class="nb" data-nb="total"></span></button>
       <a href="#/profile" class="me-chip">${avatarSVG(S.me.avatar, { size: 30 })}<span>${esc(S.me.name)}</span></a>`
    : `<a class="btn btn-small btn-ghost" href="#/login">${t("Войти")}</a><a class="btn btn-small reg-btn" href="#/register">${t("Регистрация")}</a>`;
}

const NAV_GROUP = { check: "homes", sell: "homes" };  // «Сдать жильё» и «Проверить объявление» — вкладки «Жилья»
const NEED_LOGIN = new Set(["party", "chat", "people", "u", "profile", "mod"]);
function router() {
  const route = location.hash.replace(/^#\/?/, "");
  const [name, ...rest] = route.split("/");
  S.nav++;
  S.maps.forEach((m) => m.remove()); S.maps = [];
  S.timers.forEach(clearInterval); S.timers = [];
  renderChrome(route);
  updateBadges();
  if (S.me && S.notif.total) post(`/api/notifications/read?link=${encodeURIComponent(location.hash || "#/party")}`).then(pollNotif).catch(() => {});
  if (NEED_LOGIN.has(name) && !S.me) { PAGES.login(name); return; }
  const page = PAGES[name] || (S.me ? PAGES.party : PAGES.landing);
  view.innerHTML = `<div class="spinner"></div>`;
  const nav = S.nav;
  Promise.resolve(page(...rest.map(decodeURIComponent))).catch((e) => {
    if (e.stale || nav !== S.nav) return;
    view.innerHTML = `<div class="card empty">${esc(e.message)}</div>`;
  });
  window.scrollTo(0, 0);
}
function go(hash) { if (location.hash === hash) router(); else location.hash = hash; }

async function loadMe() { S.me = (await api("/api/me")).user; }

window.addEventListener("hashchange", router);
document.addEventListener("DOMContentLoaded", async () => {
  $("#lang").addEventListener("click", (e) => {
    const b = e.target.closest("[data-lang]");
    if (!b || b.dataset.lang === S.lang) return;
    S.lang = b.dataset.lang; localStorage.setItem("lang", S.lang); router();
  });
  $("#theme").addEventListener("click", () => {
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("theme", next);
    renderChrome(location.hash.replace(/^#\/?/, ""));
  });
  view.innerHTML = `<div class="spinner"></div>`;
  try { [S.meta] = await Promise.all([api("/api/meta"), loadMe()]); }
  catch (e) { view.innerHTML = `<div class="card empty">${esc(e.message)}</div>`; return; }
  router();
  setInterval(pollNotif, 15000); pollNotif();
  document.addEventListener("click", (e) => {
    if (e.target.closest("#bell")) return toggleNotif();
    if (!e.target.closest(".notif-panel")) closeNotif();
  });
});

// ---------- круг тундука: участники по кругу, дуги между ними = совместимость пары ----------
// seats: массив { id, name, note, avatar, leader, href } или null (свободное место)
// pairs: [{ a, b, p }] из ИИ-модели; score: совместимость всей пати (или null)
function tunduk(seats, pairs = [], score = null, { label = "совместимость пати", freeLabel = "Свободно", freeNote = "позвать", animate = false } = {}) {
  const W = 600, H = 640, CX = 300, CY = 330, R = 186;
  const n = seats.length, many = n > 6;
  const seatR = many ? 232 : 240, rimR = R - (many ? 20 : 28);
  const ang = (i) => (-90 + i * 360 / n) * Math.PI / 180;
  const rim = {}, html = [];
  seats.forEach((s, i) => {
    const a = ang(i), x = CX + Math.cos(a) * seatR, y = CY + Math.sin(a) * seatR;
    const pos = `left:${(x / W * 100).toFixed(2)}%;top:${(y / H * 100).toFixed(2)}%`;
    const up = Math.sin(a) < -0.5 ? " up" : "";
    if (!s) {
      html.push(`<button type="button" class="t-seat free${up}" style="${pos}" data-invite-slot aria-label="${t("Позвать человека на свободное место")}">
        <span class="t-face"><i class='ti ti-plus' aria-hidden='true'></i></span><b>${t(freeLabel)}</b><small>${t(freeNote)}</small></button>`);
      return;
    }
    rim[s.id] = [CX + Math.cos(a) * rimR, CY + Math.sin(a) * rimR];
    const tag = s.href ? "a" : "div";
    html.push(`<${tag} class="t-seat${up}" style="${pos}" ${s.href ? `href="${s.href}"` : ""}>
      ${s.leader ? `<span class="t-crown" title="${t("Лидер")}"><i class='ti ti-crown' aria-hidden='true'></i></span>` : ""}
      <span class="t-face">${avatarSVG(s.avatar, { size: 120 })}</span>
      <b>${esc(s.name)}</b>${s.note ? `<small>${s.note}</small>` : ""}</${tag}>`);
  });
  const freeIdx = seats.indexOf(null);
  const live = pairs.filter((q) => rim[q.a] && rim[q.b]);
  const weakest = live.length ? Math.min(...live.map((q) => q.p)) : null;
  const showLabels = Object.keys(rim).length <= 5;
  const links = live.map(({ a, b, p }, li) => {
    const [x1, y1] = rim[a], [x2, y2] = rim[b];
    let dx = (x1 + x2) / 2 - CX, dy = (y1 + y2) / 2 - CY, d = Math.hypot(dx, dy);
    if (d < 1) { // пара напротив друг друга: изгибаем дугу в сторону свободного места (или вбок)
      const fa = freeIdx >= 0 ? ang(freeIdx) : Math.atan2(y2 - y1, x2 - x1) + Math.PI / 2;
      dx = Math.cos(fa); dy = Math.sin(fa); d = 1;
    }
    const k = Math.max(d * 1.25, 150) + (many ? 0 : 20);
    const cx = CX + dx / d * k, cy = CY + dy / d * k;
    const weak = p === weakest && live.length > 1 || p < 0.45;
    const color = weak ? "#C4343E" : p >= 0.7 ? "#2F7D5B" : "#C08425";
    const w = Math.max(2.5, (many ? 2 : 4) + (p - 0.5) * (many ? 10 : 24));
    const tx = .25 * x1 + .5 * cx + .25 * x2, ty = .25 * y1 + .5 * cy + .25 * y2;
    const dl = `style="--d:${(0.25 + li * 0.22).toFixed(2)}s"`;
    return `<path class="t-arc${weak ? " weak" : ""}" ${dl} pathLength="1" d="M${x1} ${y1} Q${cx} ${cy} ${x2} ${y2}" fill="none" stroke="${color}" stroke-width="${w.toFixed(1)}" stroke-linecap="round" ${weak ? 'stroke-dasharray="0.004 0.025"' : ""}/>`
      + (showLabels ? `<g class="t-lbl" ${dl}><g transform="translate(${tx.toFixed(1)} ${ty.toFixed(1)})"><rect x="-27" y="-15" width="54" height="30" rx="15" fill="${color}" style="stroke:var(--sheet)" stroke-width="3"/>
        <text text-anchor="middle" dy="5" fill="#fff" font-family="Golos Text, sans-serif" font-weight="700" font-size="14">${Math.round(p * 100)}%</text></g></g>` : "");
  }).join("");
  const slats = [-64, 0, 64].map((o) => `<path d="M${CX - 160} ${CY + o} Q${CX} ${CY + o * 0.2} ${CX + 160} ${CY + o}"/><path d="M${CX + o} ${CY - 160} Q${CX + o * 0.2} ${CY} ${CX + o} ${CY + 160}"/>`).join("");
  return `<div class="tunduk${many ? " many" : ""}${animate ? " t-anim" : ""}">
    <svg viewBox="0 0 ${W} ${H}" aria-hidden="true">
      <circle cx="${CX}" cy="${CY}" r="${R}" style="fill:var(--sheet);stroke:var(--ink)" stroke-width="4"/>
      <circle cx="${CX}" cy="${CY}" r="${R - 16}" fill="none" stroke="#E2A03F" stroke-width="10" stroke-dasharray="2 14"/>
      <g fill="none" style="stroke:var(--line-2)" stroke-width="5" stroke-linecap="round">${slats}</g>${links}</svg>
    <div class="t-score"><b ${animate && score != null ? `data-count="${Math.round(score * 100)}"` : ""}>${score == null ? "—" : Math.round(score * 100) + "%"}</b><small>${t(label)}</small></div>
    ${html.join("")}</div>`;
}

// счётчик в центре круга: от 0 до итоговой совместимости (один раз при открытии лобби)
function runTunduk(root = document) {
  const b = root.querySelector(".t-anim [data-count]");
  if (!b || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const target = +b.dataset.count, t0 = performance.now() + 250, dur = 1100;
  const step = (now) => {
    const k = Math.min(1, Math.max(0, (now - t0) / dur)), e = 1 - Math.pow(1 - k, 3);
    b.textContent = Math.round(target * e) + "%";
    if (k < 1 && b.isConnected) requestAnimationFrame(step);
  };
  b.textContent = "0%"; requestAnimationFrame(step);
}

// силуэт хребта Ала-Тоо: дальние снежные пики, средние склоны, ближние предгорья
function mountains(cls = "") {
  return `<svg class="mountains ${cls}" viewBox="0 0 1440 170" preserveAspectRatio="xMidYMax slice" aria-hidden="true">
    <path class="m-far" fill="#C6DAE8" d="M0 120 L90 78 L150 96 L250 40 L330 84 L410 58 L470 80 L560 22 L650 74 L720 50 L800 88 L880 30 L960 70 L1040 46 L1120 86 L1210 36 L1290 74 L1370 54 L1440 72 V170 H0Z"/>
    <path class="m-snow" fill="#fff" d="M250 40 L222 56 L240 54 L252 62 L266 52 L280 58Z M560 22 L528 42 L548 40 L560 50 L574 38 L592 44Z M880 30 L850 48 L870 46 L882 56 L896 44 L912 50Z M1210 36 L1182 52 L1200 50 L1212 60 L1226 48 L1240 54Z"/>
    <path class="m-mid" fill="#9CC2AE" d="M0 138 Q120 100 230 118 T470 110 T720 122 T980 104 T1230 118 T1440 108 V170 H0Z"/>
    <path class="m-near" fill="#5E9C7E" d="M0 156 Q180 132 360 148 T720 144 T1080 150 T1440 140 V170 H0Z"/>
  </svg>`;
}

// пустое состояние: маленькая юрта и подсказка, что делать
function emptyState(text, action = "") {
  return `<div class="empty-state"><svg viewBox="0 0 140 96" aria-hidden="true">
      <ellipse cx="70" cy="90" rx="62" ry="5" fill="#D3E0E8"/>
      <path d="M22 88 V56 Q70 40 118 56 V88Z" fill="#fff" stroke="#14213D" stroke-width="3" stroke-linejoin="round"/>
      <path d="M22 60 Q70 46 118 60" stroke="#C4343E" stroke-width="5" fill="none"/>
      <path d="M16 58 Q70 4 124 58 Q70 38 16 58Z" fill="#E2A03F" stroke="#14213D" stroke-width="3" stroke-linejoin="round"/>
      <circle cx="70" cy="26" r="7" fill="#fff" stroke="#14213D" stroke-width="3"/>
      <path d="M60 88 V68 Q70 62 80 68 V88" fill="#14213D"/></svg>
    <p>${text}</p>${action}</div>`;
}

// ---------- уведомления: колокольчик и счётчики на вкладках ----------
S.notif = { total: 0, party: 0, chat: 0, people: 0 };
const NOTIF = {
  party_invite: ["users-group", "{who} зовёт тебя в пати «{party}»"],
  party_request: ["user-plus", "{who} просится в твою пати «{party}»"],
  party_accepted: ["circle-check", "Тебя приняли в пати «{party}»"],
  party_kicked: ["user-minus", "Лидер убрал тебя из пати «{party}»"],
  party_stage: ["flag", "Пати «{party}» теперь: {stage}"],
  home_offer: ["home-share", "{who} предлагает квартиру пати «{party}»"],
  review_new: ["star", "{who} оставил(а) тебе отзыв как соседу"],
  party_joined: ["users-group", "{who} вступил(а) в пати «{party}»"],
  friend_request: ["heart-handshake", "{who} хочет добавить тебя в друзья"],
  friend_accepted: ["heart-handshake", "{who} теперь твой друг"],
  message: ["message-circle", "Новое сообщение от {who} в чате «{chat}»"],
  home_chosen: ["home", "Пати «{party}» выбрала квартиру"],
};
function updateBadges() {
  $$("[data-nb]").forEach((el) => { const n = S.notif[el.dataset.nb] || 0; el.textContent = n ? (n > 9 ? "9+" : n) : ""; el.hidden = !n; });
}
async function pollNotif() {
  if (!S.me || document.hidden) return;
  try { S.notif = await fetch("/api/notifications/count").then((r) => (r.ok ? r.json() : S.notif)); updateBadges(); } catch { /* сеть — попробуем позже */ }
}
function ago(ts) {
  const d = new Date(ts.replace(" ", "T") + "Z"), m = Math.round((Date.now() - d) / 60000);
  if (m < 1) return t("только что");
  if (m < 60) return t("{x} мин назад", { x: m });
  if (m < 60 * 24) return t("{x} ч назад", { x: Math.round(m / 60) });
  return d.toLocaleDateString(S.lang, { day: "numeric", month: "short" });
}
function closeNotif() { $(".notif-panel")?.remove(); $("#bell")?.setAttribute("aria-expanded", "false"); }
async function toggleNotif() {
  if ($(".notif-panel")) return closeNotif();
  const panel = document.createElement("div");
  panel.className = "notif-panel";
  panel.innerHTML = `<div class="spinner"></div>`;
  $(".top-actions").appendChild(panel);
  $("#bell").setAttribute("aria-expanded", "true");
  const { items } = await fetch("/api/notifications").then((r) => r.json());
  panel.innerHTML = `<h3>${t("Уведомления")}</h3>` + (items.length ? items.map((n) => {
    const [ic, text] = NOTIF[n.kind] || ["bell", n.kind];
    const vars = Object.fromEntries(Object.entries(n.params).map(([k, v]) => [k, esc(k === "stage" ? t(v) : v)]));
    return `<a class="notif ${n.read ? "" : "new"}" href="${esc(n.link)}"><span class="notif-ic"><i class='ti ti-${ic}' aria-hidden='true'></i></span>
      <span class="grow">${t(text, vars)}<small>${ago(n.created_at)}</small></span></a>`;
  }).join("") : `<p class="muted small">${t("Пока тихо. Здесь появятся приглашения, заявки и новые сообщения.")}</p>`);
  $$(".notif", panel).forEach((a) => a.addEventListener("click", closeNotif));
  if (S.notif.total) { await post("/api/notifications/read"); S.notif = { total: 0, party: 0, chat: 0, people: 0 }; updateBadges(); }
}
