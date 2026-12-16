// «Сдать жильё»: хозяин добавляет квартиру или дом. Адрес ищем по OpenStreetMap, метку можно перетащить,
// ИИ сразу подсказывает честную цену и что в объявлении похоже на мошенничество. Студенты пишут хозяину в чат koshuna.
"use strict";

PAGES.sell = async function () {
  if (!S.me) {
    view.innerHTML = homesHead("sell") + emptyState(t("Войдите, чтобы добавить объявление: студенты будут писать вам в чат koshuna."),
      `<a class="btn" href="#/login">${t("Войти")}</a> <a class="btn btn-ghost" href="#/register">${t("Создать аккаунт")}</a>`);
    return;
  }
  const num = (id, label, min, max, value, step = 1, hint = "") =>
    `<div class="field"><label for="${id}">${t(label)}</label><input id="${id}" type="number" min="${min}" max="${max}" step="${step}" value="${value}" required>${hint ? `<div class="hint">${t(hint)}</div>` : ""}</div>`;
  view.innerHTML = homesHead("sell") + `
  <p class="muted sell-lead">${t("Сдаёте квартиру, комнату или дом студентам? Добавьте объявление — студенты напишут вам прямо в чат koshuna, а ИИ подскажет честную цену.")}</p>
  <div id="mine"></div>
  <div id="looking"></div>
  <div class="split sell">
    <form class="card sell-form" id="sf" novalidate>
      <h3>${t("1. Где находится")}</h3>
      <div class="addr-row">
        <input id="s-addr" type="text" maxlength="150" autocomplete="off" placeholder="${t("Улица и дом, например: Киевская 44")}" aria-label="${t("Адрес")}">
        <button type="button" class="btn btn-ghost" id="s-find"><i class='ti ti-search' aria-hidden='true'></i> ${t("Найти")}</button>
      </div>
      <div id="s-found" class="found" role="listbox"></div>
      <div id="smap" class="map-small"></div>
      <div class="hint" id="s-pin"><i class='ti ti-map-pin' aria-hidden='true'></i> ${t("Найдите адрес или нажмите на карту. Метку можно перетащить точно на дом.")}</div>

      <h3>${t("2. Жильё")}</h3>
      <div class="seg kind-seg" role="group">
        <button type="button" data-kind="apartment" class="on"><i class='ti ti-building' aria-hidden='true'></i> ${t("Квартира")}</button>
        <button type="button" data-kind="house"><i class='ti ti-home-2' aria-hidden='true'></i> ${t("Частный дом")}</button>
      </div>
      <div class="row">${num("s-rooms", "Комнат", 1, 10, 1)}${num("s-area", "Площадь, м²", 10, 500, 40, 0.5)}</div>
      <div class="row" id="s-floors">${num("s-floor", "Этаж", 1, 40, 3)}${num("s-total", "Этажей в доме", 1, 40, 9)}</div>
      <div class="row">${sel("s-ren", "Ремонт", S.meta.renovations.map((r) => [r, r]), "косметический")}
        <div class="field"><label class="check" style="margin-top:30px"><input type="checkbox" id="s-furn" checked>${t("С мебелью")}</label></div></div>

      <h3>${t("3. Условия")}</h3>
      <div class="row">${num("s-price", "Цена в месяц, сом", 1000, 1000000, 20000, 500)}
        ${sel("s-people", "Сколько человек можно", [1, 2, 3, 4, 5, 6, 8, 10].map((n) => [n, n === 1 ? t("1 человек") : t("до {x} человек", { x: n })]), 2)}</div>
      <div class="row">${num("s-deposit", "Залог, сом", 0, 1000000, 0, 500, "0 — без залога")}
        <div class="field"><label class="check" style="margin-top:30px"><input type="checkbox" id="s-util">${t("Коммуналка включена в цену")}</label></div></div>

      <h3>${t("4. Описание")}</h3>
      <div class="field"><textarea id="s-desc" rows="4" maxlength="2000" aria-label="${t("Описание")}" placeholder="${t("Что рядом, как добраться до вузов, можно ли гостей и животных, с какого числа можно заселиться")}"></textarea>
        <div class="hint">${t("Телефон не нужен: студенты напишут вам в чат koshuna. Номера и WhatsApp в тексте ИИ-фильтр помечает как увод с площадки.")}</div></div>
      <button class="btn btn-big" id="s-pub"><i class='ti ti-upload' aria-hidden='true'></i> ${t("Опубликовать")}</button>
    </form>
    <aside class="sticky" id="s-ai"><div class="card ai-hint">
      <h3><i class='ti ti-sparkles' aria-hidden='true'></i> ${t("Подсказка ИИ")}</h3>
      <p class="muted">${t("Поставьте метку на карте и укажите цену — ИИ скажет, какая цена честная для этого района, и проверит текст.")}</p></div></aside>
  </div>`;
  SHOW.km = SHOW.km || ((v) => `${v} ${t("км")}`);
  wireForm(view);

  // --- карта и адрес ---
  const map = makeMap("smap", [42.8746, 74.6033], 12);
  let point = null, marker = null, kind = "apartment";
  const setPoint = (lat, lon, label) => {
    point = { lat, lon };
    if (marker) marker.setLatLng([lat, lon]);
    else {
      marker = L.marker([lat, lon], { draggable: true }).addTo(map);
      marker.on("dragend", () => { const p = marker.getLatLng(); point = { lat: p.lat, lon: p.lng }; pinText(); check(); });
    }
    map.setView([lat, lon], Math.max(map.getZoom(), 16));
    pinText(label);
    check();
  };
  const pinText = (label) => {
    $("#s-pin").innerHTML = `<i class='ti ti-map-pin-check' aria-hidden='true'></i> ${label ? esc(label) + " · " : ""}${t("метка стоит — при необходимости перетащите её на дом")}`;
  };
  map.on("click", (e) => setPoint(e.latlng.lat, e.latlng.lng));
  const find = async () => {
    const q = $("#s-addr").value.trim();
    if (q.length < 3) return toast(t("Введите улицу и номер дома"), true);
    $("#s-found").innerHTML = `<div class="spinner small"></div>`;
    const r = await act(() => api(`/api/geocode?q=${encodeURIComponent(q)}`));
    if (!r) { $("#s-found").innerHTML = ""; return; }
    $("#s-found").innerHTML = r.items.length
      ? r.items.map((x, i) => `<button type="button" class="found-item" data-i="${i}"><i class='ti ti-map-pin' aria-hidden='true'></i> ${esc(x.label)}</button>`).join("")
      : `<p class="muted small">${t("Адрес не нашли. Попробуйте иначе (например, «7 мкр 15» или «Ахунбаева 92») или просто нажмите на карту.")}</p>`;
    $$("#s-found .found-item").forEach((b) => b.addEventListener("click", () => {
      const x = r.items[+b.dataset.i];
      setPoint(x.lat, x.lon, x.label);
      $("#s-found").innerHTML = "";
    }));
    if (r.items.length === 1) $("#s-found .found-item").click();
  };
  $("#s-find").addEventListener("click", find);
  $("#s-addr").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); find(); } });

  // --- тип жилья: у частного дома этажей нет ---
  $$(".kind-seg button").forEach((b) => b.addEventListener("click", () => {
    kind = b.dataset.kind;
    $$(".kind-seg button").forEach((x) => x.classList.toggle("on", x === b));
    $("#s-floors").hidden = kind === "house";
    check();
  }));

  // --- подсказка ИИ во время заполнения ---
  const collect = () => {
    const v = (id) => $(id).value;
    return { kind, lat: point?.lat, lon: point?.lon, rooms: +v("#s-rooms"), area: +v("#s-area"),
      floor: kind === "house" ? 1 : +v("#s-floor"), total_floors: kind === "house" ? 1 : +v("#s-total"),
      renovation: v("#s-ren"), furnished: $("#s-furn").checked, price: +v("#s-price"), description: v("#s-desc"),
      address: $("#s-addr").value.trim(), max_people: +v("#s-people"), deposit: +v("#s-deposit") || 0, utilities: $("#s-util").checked };
  };
  let timer, seq = 0;
  const check = () => {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const b = collect();
      if (!point || !(b.price >= 1000) || !(b.area >= 10)) return;
      const my = ++seq;
      try {
        const r = await post("/api/check", b);
        if (my === seq && $("#s-ai")) aiHint(r, b);
      } catch { /* поля ещё заполняются — подскажем, когда станут корректными */ }
    }, 400);
  };
  $$("#sf input, #sf select, #sf textarea").forEach((el) => el.addEventListener("input", check));

  // --- публикация ---
  $("#sf").addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!point) { toast(t("Отметьте жильё на карте"), true); $("#smap").scrollIntoView({ behavior: "smooth", block: "center" }); return; }
    if (!$("#sf").reportValidity()) return;
    const r = await act(() => post("/api/listings", collect()), t("Опубликовано — объявление уже на карте"));
    if (r) { await PAGES.sell(); window.scrollTo({ top: 0, behavior: "smooth" }); }
  });
  lookingBlock($("#looking"));
  return loadMine();
};

function aiHint(r, b) {
  const diff = Math.round((b.price / r.fair_price - 1) * 100);
  const priceLine = r.verdict === "fair" ? t("Цена честная для этого района.")
    : r.verdict === "over" ? t("Цена на {x}% выше рынка — у объявления будет плашка «дороже рынка», студенты чаще выбирают другие.", { x: diff })
    : t("Цена на {x}% ниже рынка. Слишком низкая цена — частый признак мошенников, такие объявления студенты проверяют внимательнее.", { x: -diff });
  $("#s-ai").innerHTML = `<div class="card ai-hint">
    <h3><i class='ti ti-sparkles' aria-hidden='true'></i> ${t("Подсказка ИИ")}</h3>
    <div class="muted small">${esc(r.district)}</div>
    <div class="row" style="margin-top:8px"><div><div class="muted small">${t("Ваша цена")}</div><div class="result-big">${som(b.price)}</div></div>
      <div><div class="muted small">${t(r.price_by_rule ? "Рыночная цена" : "Честная цена (ИИ)")}</div><div class="result-big" style="color:var(--green)">${som(r.fair_price)}</div></div></div>
    ${r.price_by_rule ? `<p class="muted small">${t("Медианная цена за м² по реальным объявлениям Бишкека × площадь. На реальных данных это правило пока точнее модели — модель включится, когда объявлений станет больше.")}</p>` : ""}
    <p>${priceLine}</p>
    ${b.max_people > 1 ? `<p class="muted small">${t("На человека выйдет {x} при {n} жильцах.", { x: som(Math.round(b.price / b.max_people)), n: b.max_people })}</p>` : ""}
    ${r.risk_reasons.length ? `<p class="notice small">${t("ИИ насторожится")}: ${esc(reasons(r.risk_reasons, LBL.risk))}</p>` : ""}
    ${r.is_broker ? `<p class="notice small">${t("Похоже на посредника")}: ${esc(reasons(r.broker_reasons, LBL.broker))}</p>` : ""}
    ${!r.risk_reasons.length && !r.is_broker ? `<p class="small"><span class="badge b-low"><i class='ti ti-shield-check' aria-hidden='true'></i> ${t("подозрительного нет")}</span></p>` : ""}
  </div>`;
}

async function loadMine() {
  const { items } = await api("/api/my/listings");
  const box = $("#mine");
  if (!box) return;
  box.innerHTML = items.length ? `<section class="card mine">
    <h3><i class='ti ti-home-check' aria-hidden='true'></i> ${t("Мои объявления")} (${items.length})</h3>
    ${items.map((l) => `<div class="mine-item">
      <div class="grow"><b>${l.kind === "house" ? t("Дом") : t("Квартира")} · ${l.rooms}${t("к")}, ${Math.round(l.area)} м² · ${som(l.price)}</b>
        <div class="muted small">${esc(l.address || l.district)}${l.max_people ? ` · ${t("до {x} человек", { x: l.max_people })}` : ""}</div>
        ${listingBadges(l)}</div>
      <button class="btn btn-small btn-ghost" data-del="${l.lid}"><i class='ti ti-trash' aria-hidden='true'></i> ${t("Снять")}</button></div>`).join("")}
  </section>` : "";
  $$("[data-del]", box).forEach((b) => b.addEventListener("click", async () => {
    if (!confirm(t("Снять объявление с публикации? Его больше не увидят на карте."))) return;
    await act(() => api(`/api/listings/${b.dataset.del}`, { method: "DELETE" }), t("Объявление снято"));
    loadMine();
  }));
}

// «Написать хозяину»: открываем личку и сразу отправляем карточку жилья, чтобы хозяин понял, о чём речь
async function writeOwner(ownerId, lid) {
  if (!S.me) return go("#/login");
  const r = await act(() => post("/api/dm", { user_id: ownerId }));
  if (!r) return;
  await act(() => post(`/api/chat?channel=${encodeURIComponent(r.channel)}`,
    { body: t("Здравствуйте! Меня интересует это жильё. Оно ещё свободно?"), attach_type: "listing", attach_id: lid }));
  go(`#/chat/${encodeURIComponent(r.channel)}`);
}
