// «Как работает ИИ»: 6 моделей, у каждой метрика и сравнение с простым бейзлайном — для жюри.
"use strict";

PAGES.ai = async function () {
  const M = await api("/api/metrics");
  const { matching: mm, price: pm, fraud: fm, broker: bm, chat: cm, party: ym } = M;
  const bars = (w, labels) => {
    const max = Math.max(...Object.values(w).map(Math.abs));
    return Object.entries(w).sort((a, b) => b[1] - a[1]).map(([k, v]) => `<div class="bar"><span>${esc(t(labels[k] || k))}</span>
      <div class="track"><div class="fill ${v < 0 ? "neg" : ""}" style="width:${(Math.abs(v) / max) * 100}%"></div></div><b>${v.toFixed(1)}</b></div>`).join("");
  };
  const prTable = (x) => `<table class="t"><tr><th></th><th>${t("точность")}</th><th>${t("полнота")}</th></tr>
    <tr><td>${t("только правила")}</td><td>${pct(x.rules_only.precision ?? x.rules_only.precision_any)}</td><td>${pct(x.rules_only.recall ?? x.rules_only.recall_any)}</td></tr>
    ${x.model_only ? `<tr><td>${t("только модель")}</td><td>${pct(x.model_only.precision)}</td><td>${pct(x.model_only.recall)}</td></tr>` : ""}
    <tr><td><b>${t("модель + правила")}</b></td><td><b>${pct(x.model_plus_rules.precision ?? x.model_plus_rules.precision_any)}</b></td><td><b>${pct(x.model_plus_rules.recall ?? x.model_plus_rules.recall_any)}</b></td></tr></table>`;
  const PROS = { ...LBL.pros };
  const src = (real) => `<span class="data-tag ${real ? "real" : ""}">${t(real ? "реальные данные" : "синтетика")}</span>`;
  const pr = pm.real, br = bm.real;
  view.innerHTML = `
  <h2>${t("Как работает ИИ")}</h2>
  <p class="muted" style="max-width:820px">${t("Шесть небольших моделей. Каждую проверяем на данных, которые она не видела при обучении, и сравниваем с простым правилом «как сделал бы человек без ИИ». Модели простые и объяснимые: видно, почему они так решили.")}</p>
  ${pr || br ? `<div class="card real-check section">
    <h3><i class='ti ti-checks' aria-hidden='true'></i> ${t("Проверка на настоящих объявлениях")}</h3>
    <p class="muted small">${t("Синтетика помогает обучить модели, но жюри и пользователям важно, как ИИ работает на настоящем рынке. Поэтому проверяем модели на реальных объявлениях lalafo.kg, которых они не видели.")}</p>
    <div class="grid-3">
      ${br ? `<div><div class="metric">${br.found} ${t("из")} ${br.n_broker}</div><div class="small">${t("агентств нашёл детектор посредников")}</div>
        <div class="muted small">${t("ложных тревог: {x} из {n} собственников", { x: br.false_alarms, n: br.n - br.n_broker })} · ROC-AUC ${br.roc_auc.toFixed(2)}</div></div>` : ""}
      ${pr ? `<div><div class="metric">±${som(pr.mae_rule_real)}</div><div class="small">${t("ошибка цены у правила «цена за м² × площадь»")}</div>
        <div class="muted small">${t("модель на тех же объявлениях: ±{x}", { x: som(pr.mae_model_real) })}</div></div>
      <div><div class="small"><b>${t(pr.use_rule ? "Поэтому для реальных объявлений цену считает правило." : "Модель точнее правила — цену считает модель.")}</b></div>
        <div class="muted small">${t("{n} объявлений мало для модели: цены на рынке сильно разбросаны. Модель включится сама, когда реальная проверка покажет, что она точнее.", { n: pr.n_real })}</div></div>` : ""}
    </div></div>` : ""}
  <div class="grid-3">
    <div class="card"><h3><i class='ti ti-heart-handshake' aria-hidden='true'></i> ${t("Совместимость соседей")}</h3>${src(false)}
      <div class="metric">ROC-AUC ${mm.roc_auc_model.toFixed(2)}</div><div class="muted small">${t("простое правило «все пункты анкеты равны»")}: ${mm.roc_auc_baseline_equal_weights.toFixed(2)}</div>
      <p class="small muted">${t("Логистическая регрессия над 9 сходствами по анкете.")}</p>
      <div class="bars">${bars(mm.weights, PROS)}</div>
      <p class="small muted">${t("Пары «ужились / не ужились» пока синтетические. Следующий шаг — опрос студентов о бывших соседях, чтобы переобучить веса на реальных парах.")}</p></div>
    <div class="card"><h3><i class='ti ti-users-group' aria-hidden='true'></i> ${t("Совместимость пати и жильё для пати")}</h3>
${src(true)}
      <div class="metric">${pct(ym.good_ours)} <small>${t("против")} ${pct(ym.good_baseline)}</small></div>
      <div class="muted small">${t("пати, где квартира по карману всем и никто не едет дольше 30 минут")}</div>
      <table class="t" style="margin-top:10px"><tr><th></th><th>${t("наш подбор")}</th><th>${t("самая дешёвая у вуза лидера")}</th></tr>
        <tr><td>${t("всем по бюджету")}</td><td><b>${pct(ym.fits_all_ours)}</b></td><td>${pct(ym.fits_all_baseline)}</td></tr>
        <tr><td>${t("самая долгая дорога (медиана)")}</td><td><b>${Math.round(ym.max_commute_ours)} ${t("мин")}</b></td><td>${Math.round(ym.max_commute_baseline)} ${t("мин")}</td></tr></table>
      <p class="small muted">${t("Совместимость пати = ½ средней по парам + ½ самой слабой пары. Жильё оценивается по бюджету каждого, дороге каждого с его транспортом, тесноте, честности цены, мошенникам и посредникам.")} (${ym.n_parties} ${t("тестовых пати на реальных объявлениях")})</p></div>
    <div class="card"><h3><i class='ti ti-coin' aria-hidden='true'></i> ${t("Честная цена")}</h3>${src(false)}
      <div class="metric">±${som(pm.mae_model)}</div><div class="muted small">${t("средняя ошибка")} · ${pct(pm.mape_model)}</div>
      <table class="t" style="margin-top:10px"><tr><td>${t("средняя цена по району")}</td><td>±${som(pm.mae_baseline_district_mean)}</td></tr>
        <tr><td>${t("ставка района × площадь")}</td><td>±${som(pm.mae_baseline_district_m2)}</td></tr></table>
      <p class="small muted">${t("Градиентный бустинг: район, площадь, комнаты, этаж, ремонт, мебель, дом или квартира, расстояние до вуза и центра.")}</p></div>
    <div class="card"><h3><i class='ti ti-alarm' aria-hidden='true'></i> ${t("Детектор мошенников")}</h3>${src(false)}
      <div class="metric">ROC-AUC ${fm.roc_auc.toFixed(2)}</div>${prTable(fm)}
      <p class="small muted">${t("Цена сильно ниже рынка, предоплата, только WhatsApp, чужие фото, новый аккаунт, подозрительные слова. Рыночная цена считается без подглядывания в ответ (out-of-fold).")} ${t("Реальных подтверждённых случаев мошенничества у нас пока нет, поэтому метрики — на синтетике.")}</p></div>
    <div class="card"><h3><i class='ti ti-receipt' aria-hidden='true'></i> ${t("Детектор посредников")}</h3>${src(false)}
      <div class="metric">ROC-AUC ${bm.roc_auc.toFixed(2)}</div>${prTable(bm)}
      <p class="small muted">${t("Комиссия, слова агентств, один контакт во многих объявлениях, наценка к рынку. Посредников помечаем, а не скрываем.")}</p></div>
    <div class="card"><h3><i class='ti ti-message-circle' aria-hidden='true'></i> ${t("ИИ-фильтр чата")}</h3>${src(false)}
      <div class="metric">${pct(cm.model_plus_rules.precision_any)} / ${pct(cm.model_plus_rules.recall_any)}</div><div class="muted small">${t("точность / полнота")}</div>
      ${prTable(cm)}
      <p class="small muted">${t("TF-IDF по буквосочетаниям + логистическая регрессия + регулярки для телефонов и ссылок. Тест — на {n} формулировках, которых модель не видела.", { n: cm.n_test_templates })}</p></div>
  </div>
  <p class="notice section">${t("Данные: {n} реальных объявлений lalafo.kg (без телефонов, фото и имён владельцев) + синтетика для обучения, откалиброванная по реальным ценам. Метрики пересчитываются при каждом запуске сервера.", { n: pr ? pr.n_real : "—" })}</p>`;
};
