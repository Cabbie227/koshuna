// koshuna — ядро сайта: состояние, перевод, запросы к API, роутер, мультяшные аватары.
// Страницы лежат в pages/*.js и регистрируются в PAGES. Без фреймворков — проще объяснить жюри.
"use strict";

const S = {
  lang: localStorage.getItem("lang") || "ru",
  meta: null, me: null, maps: [], timers: [], nav: 0,
};
const PAGES = {};
const view = document.getElementById("view");

// ---------- перевод: ключ — русский текст, в i18n.js лежит английский вариант ----------
function t(s, vars = {}) {
  let out = S.lang === "en" ? (EN[s] ?? s) : s;
  for (const [k, v] of Object.entries(vars)) out = out.replaceAll(`{${k}}`, v);
  return out;
}
const tv = (v) => (S.lang === "en" ? EN[v] || v : v);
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
    if (Array.isArray(msg)) msg = msg.map((d) => `${t(FIELD_NAMES[d.loc?.slice(-1)[0]] || d.loc?.slice(-1)[0])}: ${d.msg}`).join("; ");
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
  skin: ["#F9D5B5", "#EDB98A", "#D08B5B", "#AE5D29", "#694D3D"],
  hairColor: ["#2C1B18", "#4A312C", "#A55728", "#D6B370", "#B7B7B7", "#E8563F"],
  bg: ["#0E7C66", "#FFB547", "#6366F1", "#EC4899", "#0EA5E9", "#84CC16"],
  counts: { skin: 5, hair: 7, hairColor: 6, eyes: 4, mouth: 4, acc: 5, bg: 6 },
};
function randomAvatar() {
  return Object.fromEntries(Object.entries(AV.counts).map(([k, n]) => [k, Math.floor(Math.random() * n)]));
}
function avatarSVG(a = {}, { size = 48, framed = true } = {}) {
  const g = (k) => Math.min(a[k] ?? 0, AV.counts[k] - 1);
  const skin = AV.skin[g("skin")], hc = AV.hairColor[g("hairColor")], bg = AV.bg[g("bg")];
  const hair = g("hair"), scarf = hair === 6;
  const back = {
    2: `<path d="M30 54 Q28 18 60 20 Q92 18 90 54 L93 98 Q78 102 73 82 L47 82 Q42 102 27 98 Z" fill="${hc}"/>`,
    6: `<path d="M27 62 Q24 16 60 15 Q96 16 93 62 Q95 96 60 100 Q25 96 27 62Z" fill="${bg === "#0E7C66" ? "#1E293B" : "#0E7C66"}"/>`,
  }[hair] || "";
  const front = {
    0: `<path d="M33 52 Q32 20 60 21 Q88 20 87 52 Q81 35 60 35 Q39 35 33 52Z" fill="${hc}"/>`,
    1: `<path d="M35 46 Q36 25 60 24 Q84 25 85 46 Q73 33 60 33 Q47 33 35 46Z" fill="${hc}" opacity=".85"/>`,
    2: `<path d="M33 50 Q35 22 60 22 Q85 22 87 50 Q72 30 52 40 Q42 45 33 50Z" fill="${hc}"/>`,
    3: [[37, 42], [44, 31], [56, 26], [68, 27], [78, 33], [84, 44], [35, 52], [86, 54]].map(([x, y]) => `<circle cx="${x}" cy="${y}" r="9" fill="${hc}"/>`).join(""),
    4: `<circle cx="60" cy="17" r="10" fill="${hc}"/><path d="M33 52 Q32 22 60 23 Q88 22 87 52 Q81 36 60 36 Q39 36 33 52Z" fill="${hc}"/>`,
    5: `<path d="M32 54 Q29 19 63 21 Q91 23 88 54 Q85 38 75 33 Q57 41 40 37 Q35 44 32 54Z" fill="${hc}"/>`,
    6: "",
  }[hair];
  const eyes = [
    `<circle cx="50" cy="56" r="3.2" fill="#1E293B"/><circle cx="70" cy="56" r="3.2" fill="#1E293B"/>`,
    `<path d="M45 57 Q50 51 55 57 M65 57 Q70 51 75 57" stroke="#1E293B" stroke-width="2.6" fill="none" stroke-linecap="round"/>`,
    `<circle cx="50" cy="56" r="5.5" fill="#fff"/><circle cx="70" cy="56" r="5.5" fill="#fff"/><circle cx="51" cy="57" r="3" fill="#1E293B"/><circle cx="71" cy="57" r="3" fill="#1E293B"/>`,
    `<path d="M45 57 H55 M65 57 H75" stroke="#1E293B" stroke-width="2.6" stroke-linecap="round"/>`,
  ][g("eyes")];
  const mouth = [
    `<path d="M52 69 Q60 76 68 69" stroke="#1E293B" stroke-width="2.6" fill="none" stroke-linecap="round"/>`,
    `<path d="M50 67 Q60 82 70 67 Z" fill="#7A2E2E"/>`,
    `<path d="M53 71 H67" stroke="#1E293B" stroke-width="2.6" stroke-linecap="round"/>`,
    `<ellipse cx="60" cy="71" rx="4" ry="5" fill="#7A2E2E"/>`,
  ][g("mouth")];
  const acc = [
    "",
    `<g fill="none" stroke="#1E293B" stroke-width="2.4"><circle cx="50" cy="56" r="8"/><circle cx="70" cy="56" r="8"/><path d="M58 56 H62"/></g>`,
    `<g fill="#1E293B"><rect x="41" y="50" width="17" height="11" rx="4"/><rect x="62" y="50" width="17" height="11" rx="4"/><rect x="57" y="53" width="6" height="2.4"/></g>`,
    `<path d="M32 40 Q34 16 60 16 Q86 16 88 40 Z" fill="${bg}"/><path d="M60 38 Q90 36 102 44 Q88 46 60 42Z" fill="${bg}" stroke="#0003"/>`,
    `<path d="M33 58 Q30 18 60 18 Q90 18 87 58" stroke="#1E293B" stroke-width="5" fill="none"/><rect x="26" y="50" width="11" height="18" rx="5" fill="${bg}"/><rect x="83" y="50" width="11" height="18" rx="5" fill="${bg}"/>`,
  ][g("acc")];
  return `<svg class="av" width="${size}" height="${size}" viewBox="0 0 120 120" aria-hidden="true">
    ${framed ? `<circle cx="60" cy="60" r="60" fill="${bg}" opacity=".22"/>` : ""}
    ${back}
    <path d="M22 122 Q22 88 60 86 Q98 88 98 122 Z" fill="${bg}"/>
    <rect x="52" y="72" width="16" height="17" rx="4" fill="${skin}" style="filter:brightness(.9)"/>
    ${scarf ? "" : `<circle cx="34" cy="58" r="6" fill="${skin}"/><circle cx="86" cy="58" r="6" fill="${skin}"/>`}
    <ellipse cx="60" cy="56" rx="${scarf ? 22 : 26}" ry="${scarf ? 25 : 29}" fill="${skin}"/>
    ${front}
    <circle cx="44" cy="66" r="4" fill="#F87171" opacity=".25"/><circle cx="76" cy="66" r="4" fill="#F87171" opacity=".25"/>
    ${eyes}${mouth}${acc}
  </svg>`;
}

const ZODIAC = { aries: "♈", taurus: "♉", gemini: "♊", cancer: "♋", leo: "♌", virgo: "♍", libra: "♎", scorpio: "♏",
  sagittarius: "♐", capricorn: "♑", aquarius: "♒", pisces: "♓" };

// ---------- подписи значений анкеты ----------
const LBL = {
  occupation: { study: "учусь", study_work: "учусь и работаю", work: "работаю" },
  payment: { parents: "платят родители", work: "плачу с работы", scholarship: "стипендия/грант", mixed: "смешанно" },
  transport: { transit: "общественный транспорт", bike: "велосипед", car: "машина", ecar: "электрокар" },
  transportIcon: { transit: "🚌", bike: "🚲", car: "🚗", ecar: "⚡" },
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
  languages: "Языки", title: "Название", place: "Место", starts_at: "Дата", body: "Сообщение" };
const whyText = (why) => [
  ...why.pros.map((k) => `<span class="tag pro">${t(LBL.pros[k])}</span>`),
  ...why.cons.map((k) => `<span class="tag con">${t(LBL.cons[k])}</span>`),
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
  ["party", "Пати", "🎮"], ["chat", "Чат", "💬"], ["events", "Ивенты", "🎉"], ["homes", "Жильё", "🏠"], ["people", "Люди", "🤝"],
];
function renderChrome(route) {
  document.documentElement.lang = S.lang;
  const base = route.split("/")[0];
  $("#nav").innerHTML = NAV.map(([r, label]) => `<a href="#/${r}" class="${base === r ? "active" : ""}">${t(label)}</a>`).join("")
    + `<a href="#/ai" class="${base === "ai" ? "active" : ""}">${t("Как работает ИИ")}</a>`;
  const tabs = [...NAV.slice(0, 4), ["profile", "Профиль", "👤"]];
  $("#tabbar").innerHTML = tabs.map(([r, label, ic]) => `<a href="#/${r}" class="${base === r ? "active" : ""}"><span>${ic}</span>${t(label)}</a>`).join("");
  $("#lang").textContent = S.lang === "ru" ? "EN" : "RU";
  $("#me-btn").innerHTML = S.me
    ? `<a href="#/profile" class="me-chip">${avatarSVG(S.me.avatar, { size: 30 })}<span>${esc(S.me.name)}</span></a>`
    : `<a class="btn btn-small btn-ghost" href="#/login">${t("Войти")}</a><a class="btn btn-small" href="#/register">${t("Регистрация")}</a>`;
}

const NEED_LOGIN = new Set(["party", "chat", "events", "people", "u", "profile", "mod"]);
function router() {
  const route = location.hash.replace(/^#\/?/, "");
  const [name, ...rest] = route.split("/");
  S.nav++;
  S.maps.forEach((m) => m.remove()); S.maps = [];
  S.timers.forEach(clearInterval); S.timers = [];
  renderChrome(route);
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
  $("#lang").addEventListener("click", () => { S.lang = S.lang === "ru" ? "en" : "ru"; localStorage.setItem("lang", S.lang); router(); });
  view.innerHTML = `<div class="spinner"></div>`;
  try { [S.meta] = await Promise.all([api("/api/meta"), loadMe()]); }
  catch (e) { view.innerHTML = `<div class="card empty">${esc(e.message)}</div>`; return; }
  router();
});
