// Ивенты: «мой вуз», «по соседству», «общий». Сначала показываем то, что совпадает с интересами.
"use strict";

const EVENT_CATS = ["футбол", "спорт", "походы", "игры", "кофе", "музыка", "кино", "медицина", "программирование", "учёба", "танцы", "готовка"];

PAGES.events = async function (scope = "uni") {
  view.innerHTML = `
  <div class="section-head"><div><h2>${t("Ивенты")}</h2><p class="muted small">${t("Встречи студентов: футбол, походы, учёба вместе. Хороший способ познакомиться с будущими соседями.")}</p></div>
    <button class="btn" id="new-ev">➕ ${t("Создать ивент")}</button></div>
  <div class="seg">${[["uni", "🎓 Мой вуз"], ["nearby", "📍 По соседству"], ["global", "🌍 Общие"]].map(([s, l]) =>
    `<a class="${s === scope ? "on" : ""}" href="#/events/${s}">${t(l)}</a>`).join("")}</div>
  <div class="notice small" style="margin:14px 0">🛡 ${t("Безопасность: встречайтесь в людных местах, говорите близким, куда идёте, и не зовите незнакомых людей домой.")}</div>
  <div class="events" id="events"><div class="spinner"></div></div>`;
  $("#new-ev").addEventListener("click", () => eventForm(scope));
  const { items } = await api(`/api/events?scope=${scope}`);
  const sub = scope === "uni" ? S.me.university : scope === "nearby" ? S.me.district : "";
  $("#events").innerHTML = items.length ? items.map(eventCard).join("")
    : `<div class="card empty">${t("Пока нет ивентов")}${sub ? ` (${esc(sub)})` : ""}. ${t("Создайте первый!")}</div>`;
  $$("[data-go]").forEach((b) => b.addEventListener("click", async () => { if (await act(() => post(`/api/events/${b.dataset.go}/go`))) router(); }));
  $$("[data-del-ev]").forEach((b) => b.addEventListener("click", async () => {
    if (confirm(t("Удалить ивент?")) && await act(() => api(`/api/events/${b.dataset.delEv}`, { method: "DELETE" }))) router();
  }));
};

function eventCard(e) {
  const d = new Date(e.starts_at);
  const full = e.capacity && e.going.length >= e.capacity;
  return `<article class="card event ${e.recommended ? "rec" : ""}">
    <div class="ev-date"><b>${d.getDate()}</b><span>${d.toLocaleString(S.lang === "en" ? "en" : "ru", { month: "short" })}</span><small>${e.starts_at.slice(11, 16)}</small></div>
    <div class="grow">
      ${e.recommended ? `<span class="badge b-low">✨ ${t("по твоим интересам")}</span>` : ""} ${e.category ? `<span class="badge b-src">${esc(tv(e.category))}</span>` : ""}
      <h3 style="margin:6px 0 2px">${esc(e.title)}</h3>
      <div class="muted small">📍 ${e.lat ? `<a href="https://www.openstreetmap.org/?mlat=${e.lat}&mlon=${e.lon}#map=17/${e.lat}/${e.lon}" target="_blank" rel="noopener noreferrer">${esc(e.place)}</a>` : esc(e.place)}
        · ${t("создал(а)")} ${esc(e.creator?.name || "")}</div>
      ${e.description ? `<p class="small">${esc(e.description)}</p>` : ""}
      <div class="going">${e.going.slice(0, 8).map((g) => `<a href="#/u/${g.id}" title="${esc(g.name)}">${avatarSVG(g.avatar, { size: 30 })}</a>`).join("")}
        <span class="muted small">${e.going.length}${e.capacity ? `/${e.capacity}` : ""} ${t("идут")}</span></div>
    </div>
    <div class="ev-actions"><button class="btn btn-small ${e.i_go ? "btn-ghost" : ""}" data-go="${e.id}" ${full && !e.i_go ? "disabled" : ""}>${e.i_go ? "✓ " + t("Иду") : full ? t("Мест нет") : t("Пойду")}</button>
      ${e.can_delete ? `<button class="btn btn-small btn-danger" data-del-ev="${e.id}">🗑</button>` : ""}</div>
  </article>`;
}

function eventForm(scope) {
  const tomorrow = new Date(Date.now() + 86400000); tomorrow.setHours(18, 0, 0, 0);
  const local = new Date(tomorrow - tomorrow.getTimezoneOffset() * 60000).toISOString().slice(0, 16);
  modal(`<h2>${t("Новый ивент")}</h2>
    <form id="ef">
      ${sel("ev-scope", "Для кого", [["uni", "мой вуз"], ["nearby", "мой район"], ["global", "все"]], scope)}
      <div class="field"><label for="ev-title">${t("Название")}</label><input id="ev-title" type="text" minlength="3" maxlength="80" required></div>
      <div class="row"><div class="field"><label for="ev-when">${t("Когда")}</label><input id="ev-when" type="datetime-local" value="${local}" required></div>
        ${sel("ev-cat", "Категория", EVENT_CATS.map((c) => [c, c]), "футбол")}</div>
      <div class="field"><label for="ev-place">${t("Место (людное!)")}</label><input id="ev-place" type="text" minlength="2" maxlength="100" required placeholder="${t("кафе, парк, стадион, библиотека")}"></div>
      <div class="field"><label>${t("Точка на карте (необязательно)")}</label><div id="ev-map" class="map-small"></div></div>
      <div class="row"><div class="field"><label for="ev-cap">${t("Сколько мест")}</label><input id="ev-cap" type="number" min="2" max="500" placeholder="${t("без ограничения")}"></div></div>
      <div class="field"><label for="ev-desc">${t("Описание")}</label><textarea id="ev-desc" rows="2" maxlength="500"></textarea></div>
      <p class="notice small">🛡 ${t("Только публичные места. Ивенты у кого-то дома модератор удаляет.")}</p>
      <button class="btn" style="width:100%">${t("Опубликовать")}</button>
    </form>`, (root, close) => {
    const m = makeMap("ev-map", [42.8746, 74.6033], 12);
    let point = null, marker = null;
    m.on("click", (e) => { point = e.latlng; marker ? marker.setLatLng(point) : (marker = L.marker(point).addTo(m)); });
    setTimeout(() => m.invalidateSize(), 50);
    $("#ef", root).addEventListener("submit", async (e) => {
      e.preventDefault();
      const cap = $("#ev-cap").value;
      const body = { scope: $("#ev-scope").value, title: $("#ev-title").value.trim(), starts_at: $("#ev-when").value,
        category: $("#ev-cat").value, place: $("#ev-place").value.trim(), description: $("#ev-desc").value.trim(),
        capacity: cap ? +cap : null, lat: point?.lat ?? null, lon: point?.lng ?? null };
      if (await act(() => post("/api/events", body), t("Ивент создан"))) { close(); go(`#/events/${body.scope}`); }
    });
  });
}
