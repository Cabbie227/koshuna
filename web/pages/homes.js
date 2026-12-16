// Жильё на карте (доступно и без входа) + проверка любого объявления: честная цена, мошенник, посредник.
"use strict";

const HF = JSON.parse(localStorage.getItem("homeFilters") || "null") || { budget: 20000, radius: 5, people: 3, hide_risky: true, hide_brokers: false, kind: "any" };

// «Жильё» = поиск на карте + «Сдать жильё» + проверка любого объявления — вкладки одного раздела
const homesHead = (on) => `<div class="homes-head"><h1>${t("Жильё")}</h1><div class="seg">
  <a href="#/homes" class="${on === "homes" ? "on" : ""}"><i class='ti ti-map-2' aria-hidden='true'></i> ${t("Поиск на карте")}</a>
  <a href="#/sell" class="${on === "sell" ? "on" : ""}"><i class='ti ti-home-plus' aria-hidden='true'></i> ${t("Сдать жильё")}</a>
  <a href="#/check" class="${on === "check" ? "on" : ""}"><i class='ti ti-shield-search' aria-hidden='true'></i> ${t("Проверить объявление")}</a></div></div>`;

PAGES.homes = function () {
  const f = HF;
  f.university = f.university && unis().includes(f.university) ? f.university : S.me?.university || unis()[0];
  view.innerHTML = homesHead("homes") + `
  <div id="party-hint"></div>
  <div class="card filters">
    ${sel("h-uni", "Университет", unis().map((u) => [u, u]), f.university)}
    ${rng("h-budget", "Бюджет на человека", 4000, 50000, 500, f.budget, "som")}
    ${rng("h-radius", "Радиус от вуза", 0.5, 10, 0.5, f.radius, "km")}
    ${rng("h-people", "Сколько человек", 1, 10, 1, f.people, "people")}
    <div class="toggles">
      <select id="h-kind" aria-label="${t("Тип")}">${[["any", "квартиры и дома"], ["apartment", "только квартиры"], ["house", "только частные дома"]].map(([v, l]) =>
        `<option value="${v}" ${v === f.kind ? "selected" : ""}>${t(l)}</option>`).join("")}</select>
      <label class="check"><input type="checkbox" id="h-risky" ${f.hide_risky ? "checked" : ""}>${t("Скрыть высокий риск")}</label>
      <label class="check"><input type="checkbox" id="h-brokers" ${f.hide_brokers ? "checked" : ""}>${t("Скрыть посредников")}</label>
    </div>
  </div>
  <p class="summary" id="summary"></p>
  <div class="split">
    <div class="sticky"><div id="map" class="map"></div><p class="muted small legend"><i class="dot" style="background:var(--green)"></i>${t("честная цена")} <i class="dot" style="background:var(--amber)"></i>${t("дороже рынка")} <i class="dot" style="background:var(--red)"></i>${t("высокий риск")} <i class="dot" style="background:var(--violet)"></i>${t("посредник")}</p></div>
    <div class="list" id="list"><div class="spinner"></div></div>
  </div>`;
  SHOW.km = (v) => `${v} ${t("км")}`;
  SHOW.people = (v) => `${v} ${t("чел.")}`;
  wireForm(view);
  const map = makeMap("map");
  const layer = L.layerGroup().addTo(map);
  const markers = {};
  let timer;
  const load = async (fit) => {
    Object.assign(f, { university: $("#h-uni").value, budget: +$("#h-budget").value, radius: +$("#h-radius").value, people: +$("#h-people").value,
      kind: $("#h-kind").value, hide_risky: $("#h-risky").checked, hide_brokers: $("#h-brokers").checked });
    localStorage.setItem("homeFilters", JSON.stringify(f));
    const q = new URLSearchParams(f);
    const data = await api(`/api/listings?${q}`);
    if (!$("#list")) return;
    const s = data.summary;
    // итог одной фразой, а не рядом плашек
    $("#summary").innerHTML = s.total ? `<b>${t("Найдено: {x}", { x: fmt(s.total) })}.</b> ${t("По честной цене — {f}, от посредников — {b}, с высоким риском — {r}.", { f: fmt(s.fair), b: fmt(s.brokers), r: fmt(s.high_risk) })}
      ${s.median_per_person ? t("Обычно выходит {x} на человека.", { x: som(s.median_per_person) }) : ""}` : "";
    layer.clearLayers();
    const u = data.university;
    L.marker([u.lat, u.lon], { icon: uniIcon(), zIndexOffset: 1000 }).bindTooltip(u.name).addTo(layer);
    L.circle([u.lat, u.lon], { radius: f.radius * 1000, color: "#2F7D5B", weight: 1, fill: false }).addTo(layer);
    $("#list").innerHTML = data.items.length ? data.items.slice(0, 60).map(homeListing).join("") : emptyState(t("Ничего не нашли — увеличьте бюджет или радиус."));
    for (const it of data.items) {
      const color = it.risk_level === "high" ? "#C4343E" : it.is_broker ? "#5B4FA8" : it.verdict === "over" ? "#E2A03F" : "#2F7D5B";
      markers[it.lid] = L.circleMarker([it.lat, it.lon], { radius: 7, color: "#fff", weight: 1.5, fillColor: color, fillOpacity: 0.95 })
        .bindTooltip(`${it.rooms}${t("к")} · ${som(it.price)}`).on("click", () => focus(it.lid, false)).addTo(layer);
    }
    if (fit) map.setView([u.lat, u.lon], f.radius > 4 ? 13 : 14); else map.panTo([u.lat, u.lon]);
    $$("#list .listing").forEach((el) => el.addEventListener("click", (e) => { if (!e.target.closest("a,button")) focus(el.dataset.lid, true); }));
    $$("#list [data-add]").forEach((b) => b.addEventListener("click", async () => {
      if (!S.me) return go("#/login");
      await act(() => post("/api/party/options", { lid: b.dataset.add }), t("Добавлено в варианты пати"));
    }));
    $$("#list [data-owner]").forEach((b) => b.addEventListener("click", () => writeOwner(+b.dataset.owner, b.dataset.lid)));
    $$("#list [data-share]").forEach((b) => b.addEventListener("click", () => S.me ? shareTo("listing", b.dataset.share) : go("#/login")));
  };
  // если человек в пати — подсказываем, что подбор «на всех сразу» живёт в «Жильё для пати»
  if (S.me) api("/api/party").then(({ party }) => {
    S.myParty = party || null;
    const box = $("#party-hint");
    if (!box) return;
    box.innerHTML = party ? `<div class="next-step slim"><div class="ns-icon"><i class='ti ti-users-group' aria-hidden='true'></i></div>
      <div class="grow"><b>${t("Ищешь квартиру для пати «{x}»?", { x: esc(party.name) })}</b><div class="muted small">${t("В «Жильё для пати» ИИ подбирает сразу под бюджет и дорогу до вуза каждого. Здесь — поиск для себя.")}</div></div>
      <a class="btn" href="#/party/homes">${t("Жильё для пати")}</a></div>`
      : `<div class="next-step slim"><div class="ns-icon"><i class='ti ti-users-plus' aria-hidden='true'></i></div>
      <div class="grow"><b>${t("Вдвоём или вчетвером дешевле")}</b><div class="muted small">${t("Собери пати — ИИ подберёт квартиру сразу под всех.")}</div></div>
      <a class="btn" href="#/party">${t("Собрать пати")}</a></div>`;
  }).catch(() => {});
  const focus = (lid, fromList) => {
    $$(".listing.active").forEach((x) => x.classList.remove("active"));
    const card = $(`.listing[data-lid="${lid}"]`);
    if (card) { card.classList.add("active"); if (!fromList) card.scrollIntoView({ behavior: "smooth", block: "center" }); }
    if (fromList && markers[lid]) { map.setView(markers[lid].getLatLng(), 16); markers[lid].openTooltip(); }
  };
  $$(".filters input, .filters select").forEach((el) => el.addEventListener("input", () => { clearTimeout(timer); timer = setTimeout(() => load(false).catch((e) => toast(e.message, true)), 300); }));
  return load(true);
};

// адрес и условия хозяина (есть только у объявлений, добавленных на koshuna)
function listingTerms(l) {
  const parts = [
    l.address && `<i class='ti ti-map-pin' aria-hidden='true'></i> ${esc(l.address)}`,
    l.max_people && t("до {x} человек", { x: l.max_people }),
    l.source === "user" && (l.utilities ? t("коммуналка включена") : t("коммуналка отдельно")),
    l.deposit ? t("залог {x}", { x: som(l.deposit) }) : l.source === "user" && t("без залога"),
  ].filter(Boolean);
  return parts.length ? `<div class="terms small">${parts.join(", ")}</div>` : "";
}

function homeListing(it) {
  const way = it.travel.walk <= 25 ? t("{x} мин пешком до вуза", { x: it.travel.walk }) : t("{x} мин на транспорте до вуза", { x: it.travel.transit });
  const what = `${it.kind === "house" ? t("Дом") + ", " : ""}${it.rooms} ${t("комн.")}, ${Math.round(it.area)} м²`;
  return `<article class="card listing" data-lid="${it.lid}">
    <div class="top"><div class="grow"><h3 style="margin:0">${what}</h3><div class="muted small">${esc(it.address || it.district)}</div></div>
      <div style="text-align:right"><span class="price">${som(it.price)}</span><div class="muted small">${t("в месяц")}</div></div></div>
    <div class="small" style="margin-top:8px">${way}${it.floor ? `, ${t("{a} этаж из {b}", { a: it.floor, b: it.total_floors })}` : ""}, ${esc(tv(it.renovation))}</div>
    <div class="small muted">${HF.people > 1 ? t("по {x} на человека", { x: som(it.per_person) }) + ", " : ""}${t("рынок ~{x}", { x: som(it.fair_price) })}</div>
    ${listingTerms({ ...it, address: "" })}
    ${listingBadges(it)}
    <div class="actions-row"><button class="btn btn-small" data-add="${it.lid}"><i class='ti ti-plus' aria-hidden='true'></i> ${t("Предложить пати")}</button>
      ${it.owner_id && it.owner_id !== S.me?.id ? `<button class="btn btn-small btn-ghost" data-owner="${it.owner_id}" data-lid="${it.lid}"><i class='ti ti-message-circle' aria-hidden='true'></i> ${t("Написать хозяину")}</button>` : ""}
      ${it.url ? `<a class="btn btn-small btn-ghost" href="${esc(it.url)}" target="_blank" rel="noopener noreferrer">${t(/lalafo\.kg/.test(it.url) ? "Открыть на lalafo" : "Открыть")} <i class='ti ti-external-link' aria-hidden='true'></i></a>` : ""}
      <button class="btn btn-small btn-quiet" data-share="${it.lid}"><i class='ti ti-send' aria-hidden='true'></i> ${t("Отправить в чат")}</button></div>
  </article>`;
}

PAGES.check = function () {
  view.innerHTML = homesHead("check") + `
  <p class="muted" style="max-width:780px">${t("Нашли квартиру на lalafo, house.kg или в Instagram? Перенесите данные — ИИ скажет честную цену, риск мошенничества и похоже ли на посредника. Ничего не сохраняется.")}</p>
  <div class="split">
    <form class="card" id="cf">
      <label>${t("Где квартира — нажмите на карту")}</label><div id="cmap" class="map-small"></div><div class="muted small" id="cpt" style="margin:6px 0 12px"></div>
      <div class="row">${sel("c-kind", "Тип", [["apartment", "квартира"], ["house", "частный дом"]], "apartment")}${sel("c-ren", "Ремонт", S.meta.renovations.map((r) => [r, r]), "косметический")}</div>
      <div class="row"><div class="field"><label for="c-rooms">${t("Комнат")}</label><input id="c-rooms" type="number" min="1" max="10" value="1" required></div>
        <div class="field"><label for="c-area">${t("Площадь, м²")}</label><input id="c-area" type="number" min="10" max="500" step="0.1" value="38" required></div></div>
      <div class="row"><div class="field"><label for="c-floor">${t("Этаж")}</label><input id="c-floor" type="number" min="1" max="40" value="3" required></div>
        <div class="field"><label for="c-total">${t("Этажей в доме")}</label><input id="c-total" type="number" min="1" max="40" value="9" required></div></div>
      <div class="row"><div class="field"><label for="c-price">${t("Цена в месяц, сом")}</label><input id="c-price" type="number" min="1000" max="1000000" step="500" value="20000" required></div>
        <div class="field"><label class="check" style="margin-top:30px"><input type="checkbox" id="c-furn" checked>${t("С мебелью")}</label></div></div>
      <div class="field"><label for="c-desc">${t("Текст объявления")}</label><textarea id="c-desc" rows="3" maxlength="2000"></textarea></div>
      <div class="row"><div class="field"><label for="c-contact">${t("Контакт")}</label><input id="c-contact" type="text" maxlength="100" placeholder="+996…, WhatsApp"></div>
        <div class="field"><label for="c-age">${t("Возраст аккаунта, дней")}</label><input id="c-age" type="number" min="0" max="10000"><div class="hint">${t("если видно на сайте")}</div></div></div>
      <div class="field"><label for="c-url">${t("Ссылка")}</label><input id="c-url" type="url" maxlength="300" placeholder="https://"></div>
      <div class="actions-row"><button class="btn"><i class='ti ti-search' aria-hidden='true'></i> ${t("Проверить")}</button><a class="btn btn-ghost" href="#/sell"><i class='ti ti-home-plus' aria-hidden='true'></i> ${t("Сдаёте сами? Добавить объявление")}</a></div>
    </form>
    <div class="sticky" id="cres"></div>
  </div>`;
  const m = makeMap("cmap", [42.8746, 74.6033], 12);
  let point = null, marker = null;
  m.on("click", (e) => { point = e.latlng; marker ? marker.setLatLng(point) : (marker = L.marker(point).addTo(m)); $("#cpt").innerHTML = `<i class='ti ti-map-pin' aria-hidden='true'></i> ${point.lat.toFixed(5)}, ${point.lng.toFixed(5)}`; });
  const collect = () => {
    if (!point) { toast(t("Отметьте квартиру на карте"), true); return null; }
    const v = (id) => $(id).value;
    return { kind: v("#c-kind"), lat: point.lat, lon: point.lng, rooms: +v("#c-rooms"), area: +v("#c-area"), floor: +v("#c-floor"),
      total_floors: +v("#c-total"), renovation: v("#c-ren"), furnished: $("#c-furn").checked, price: +v("#c-price"),
      description: v("#c-desc"), contact: v("#c-contact"), account_age_days: v("#c-age") === "" ? null : +v("#c-age"), url: v("#c-url") || null };
  };
  $("#cf").addEventListener("submit", async (e) => { e.preventDefault(); const b = collect(); if (b) { const r = await act(() => post("/api/check", b)); if (r) checkResult(r); } });
};

function checkResult(r) {
  const pos = Math.max(2, Math.min(98, ((r.price_ratio - 0.4) / 1.0) * 100));
  const col = r.risk_level === "high" ? "var(--red)" : r.risk_level === "medium" ? "var(--amber-d)" : "var(--green)";
  $("#cres").innerHTML = `<div class="card">
    <div class="muted small">${esc(r.district)}</div>
    <div class="row" style="margin-top:8px"><div><div class="muted small">${t("Цена")}</div><div class="result-big">${som(r.price)}</div></div>
      <div><div class="muted small">${t(r.price_by_rule ? "Рыночная цена" : "Честная цена (ИИ)")}</div><div class="result-big" style="color:var(--green)">${som(r.fair_price)}</div></div></div>
    ${r.price_by_rule ? `<p class="muted small">${t("Медианная цена за м² по реальным объявлениям Бишкека × площадь. На реальных данных это правило пока точнее модели — модель включится, когда объявлений станет больше.")}</p>` : ""}
    <div class="meter" style="${r.price_by_rule ? "background:linear-gradient(90deg, var(--felt) 0 20%, var(--steppe) 20% 98%, var(--ochre) 98%)" : ""}"><i style="left:${pos}%"></i></div>
    <div class="meter-legend"><span>${t("подозрительно дёшево")}</span><span>${t("норма")}</span><span>${t("дорого")}</span></div>
    <hr>
    <div class="muted small">${t("Риск мошенничества")}</div><div class="result-big" style="color:${col}">${pct(r.fraud_risk)}</div>
    ${r.risk_reasons.length ? `<ul class="reasons">${r.risk_reasons.map((x) => `<li>${esc(t(LBL.risk[x.code], { x: x.value }))}</li>`).join("")}</ul>` : `<p class="muted small">${t("Явных признаков нет.")}</p>`}
    <hr>
    <div class="muted small">${t("Посредник")}</div><div class="result-big" style="color:${r.is_broker ? "#5B4FA8" : "var(--green)"}">${r.is_broker ? "<i class='ti ti-receipt' aria-hidden='true'></i> " + t("похоже на посредника") : t("похоже на хозяина")} · ${pct(r.broker_prob)}</div>
    ${r.broker_reasons.length ? `<ul class="reasons" style="color:#5B4FA8">${r.broker_reasons.map((x) => `<li>${esc(t(LBL.broker[x.code], { x: x.value }))}</li>`).join("")}</ul>` : ""}
    <p class="muted small">${t("Посредников мы не скрываем, а помечаем: иногда это нормально, но вы должны знать о комиссии заранее.")}</p>
    ${r.risk_level === "high" ? `<p class="notice">${t("Не переводите предоплату, пока не увидели квартиру и документы хозяина.")}</p>` : ""}
  </div>`;
  if (innerWidth < 900) $("#cres").scrollIntoView({ behavior: "smooth" });
}
