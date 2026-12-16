"""ИИ для пати: совместимость группы, «кого позвать» и квартира под всю пати.

1) Совместимость пати.
   Модель №1 умеет оценивать ПАРУ людей. Для пати считаем каждую пару (для 6 человек — 15 пар).
   Итог = 0.5 × средняя совместимость + 0.5 × самая слабая пара.
   Почему не просто среднее: если двое в пати точно поругаются, «в среднем хорошо» не спасёт —
   слабое звено ломает всю квартиру. Поэтому показываем его отдельно и объясняем причину.

2) Кого позвать.
   Для каждого кандидата пересчитываем совместимость пати «как если бы он вступил» и сортируем
   по приросту. Учитываем фильтры участников (пол/возраст соседей — только если человек сам их задал).

3) Квартира для пати.
   Для каждого объявления считаем:
     - хватает ли места: комнаты × сколько человек в комнате готов КАЖДЫЙ (берём самое строгое);
     - цена на человека против бюджета КАЖДОГО (а не среднего);
     - дорога до вуза каждого с учётом его транспорта (машина, велик, общественный транспорт);
     - честность дороги: разница между самым долгим и самым коротким путём;
     - честная цена (модель №2), риск мошенничества (№3), посредник.
   Всё складываем в оценку 0–100 и показываем, из чего она сложилась.
"""
import numpy as np
import pandas as pd

from models import matching
from models.geo import haversine_km

SPEED = {"transit": (8, 16), "bike": (3, 14), "car": (6, 25), "ecar": (6, 25)}  # (минут на старт, км/ч)


def commute_minutes(km, transport: str):
    start, speed = SPEED.get(transport, SPEED["transit"])
    road = np.asarray(km) * 1.3  # дорога длиннее прямой
    walk = road / 4.8 * 60
    ride = start + road / speed * 60
    return np.minimum(walk, ride) if transport == "transit" else ride


def _prob(model, a: pd.DataFrame, b: pd.DataFrame) -> tuple[np.ndarray, pd.DataFrame]:
    f = matching.pair_features(a, b)
    return model.predict_proba(f[matching.FEATURES])[:, 1], f


def combine(probs) -> float:
    probs = np.asarray(probs, dtype=float)
    return float(0.5 * probs.mean() + 0.5 * probs.min()) if len(probs) else 1.0


def party_compat(model, members: pd.DataFrame) -> dict:
    """Совместимость всей пати + слабое звено."""
    members = members.reset_index(drop=True)
    n = len(members)
    if n < 2:
        return {"score": None, "pairs": [], "weak": None}
    ii, jj = np.triu_indices(n, k=1)
    probs, feats = _prob(model, members.iloc[ii], members.iloc[jj])
    pairs = [{"a": int(members.id[i]), "b": int(members.id[j]), "p": round(float(p), 3)}
             for i, j, p in zip(ii, jj, probs)]
    w = int(np.argmin(probs))
    weak = pairs[w] | {"why": matching.explain(model, feats.iloc[w])}
    return {"score": round(combine(probs), 3), "mean": round(float(probs.mean()), 3), "pairs": pairs, "weak": weak}


def allowed_with(person: dict, other: dict) -> bool:
    """Фильтры, которые человек задал САМ: пол и возраст соседей."""
    if person.get("pref_gender") == "same" and other["gender"] != person["gender"]:
        return False
    lo, hi = person.get("pref_age_min"), person.get("pref_age_max")
    lo = 0 if lo is None or pd.isna(lo) else lo  # пусто (или NaN из таблицы) = «без ограничения»
    hi = 200 if hi is None or pd.isna(hi) else hi
    return lo <= other["age"] <= hi


def suggest(model, members: pd.DataFrame, candidates: pd.DataFrame, k=5) -> pd.DataFrame:
    """Кого позвать: насколько вырастет совместимость пати с каждым кандидатом."""
    members = members.reset_index(drop=True)
    mem = members.to_dict("records")
    ok = [all(allowed_with(m, c) and allowed_with(c, m) for m in mem) for c in candidates.to_dict("records")]
    candidates = candidates[ok]
    if candidates.empty:
        return candidates.assign(new_score=[], delta=[])
    n, c = len(members), len(candidates)
    # все пары «кандидат × участник» одним пакетом
    a = candidates.loc[candidates.index.repeat(n)]
    b = pd.concat([members] * c, ignore_index=True)
    p = _prob(model, a, b)[0].reshape(c, n)
    base_pairs = []
    if n >= 2:
        ii, jj = np.triu_indices(n, k=1)
        base_pairs = list(_prob(model, members.iloc[ii], members.iloc[jj])[0])
    base = combine(base_pairs) if base_pairs else None
    new = np.array([combine(base_pairs + list(row)) for row in p])
    out = candidates.assign(new_score=new, delta=(new - base) if base is not None else new,
                            min_with_member=p.min(axis=1))
    return out.sort_values("new_score", ascending=False).head(k)


GOOD_MIN = 30  # «нормальная» дорога до вуза, минут
# Веса баллов подбора (подобраны по метрике evaluate ниже). near_max — дорога самого дальнего: никто не должен ездить час.
WEIGHTS = dict(fit=25, headroom=10, near=10, near_max=15, fair_split=10, rooms=10, space=5, price=10, fraud=15, broker=10, good=30)


def listings_for_party(listings: pd.DataFrame, members: pd.DataFrame, unis: pd.DataFrame, top=30) -> list[dict]:
    """Ранжирует объявления под всю пати и объясняет оценку."""
    n = len(members)
    uni = unis.set_index("university")
    m_lat = uni.loc[members.university, "lat"].values
    m_lon = uni.loc[members.university, "lon"].values
    per_room = int(members.room_share_max.fillna(2).min())  # самый строгий участник
    budgets = members.budget.values

    df = listings[(listings.rooms * 3 >= n) & (listings.risk_level != "high")]
    df = df[df.price / n <= budgets.max() * 1.25]
    # ищем в радиусе 8 км от «центра» вузов участников
    df = df[haversine_km(df.lat, df.lon, m_lat.mean(), m_lon.mean()) <= 8]
    if df.empty:
        return []

    mins = np.column_stack([commute_minutes(haversine_km(df.lat.values, df.lon.values, la, lo), t)
                            for la, lo, t in zip(m_lat, m_lon, members.transport.fillna("transit"))])
    per_person = df.price.values / n
    fit = per_person[:, None] <= budgets[None, :]
    crowd = np.maximum(0, n - df.rooms.values * per_room) / n  # доля «лишних» людей в комнатах

    # запас по бюджету: насколько дешевле предела самого «бедного» участника (50% предела = максимум баллов)
    headroom = np.clip((1 - per_person / budgets.min()) * 2, 0, 1)
    space = np.clip(df.area.values / n / 20, 0, 1)                 # ~20 м² на человека — просторно
    discount = np.clip((df.fair_price.values - df.price.values) / df.fair_price.values * 5, 0, 1)  # дешевле рынка
    # 100 баллов = всем по карману (25) + запас (15) + близко (20) + всем одинаково близко (10)
    #              + не тесно в комнатах (10) + просторно (10) + честная цена / ниже рынка (10); минус риски
    W = WEIGHTS
    score = (W["fit"] * fit.mean(axis=1)
             + W["headroom"] * headroom
             + W["near"] * (1 - np.clip(mins.mean(axis=1) / 45, 0, 1))
             + W["near_max"] * (1 - np.clip(mins.max(axis=1) / 45, 0, 1))
             + W["fair_split"] * (1 - np.clip((mins.max(axis=1) - mins.min(axis=1)) / 30, 0, 1))
             + W["rooms"] * (1 - np.clip(crowd * 2, 0, 1))
             + W["space"] * space
             + W["price"] * ((df.verdict.values == "fair") + discount) / 2
             + W["good"] * (fit.all(axis=1) & (mins.max(axis=1) <= GOOD_MIN))  # главное: всем по карману и никто не едет > 30 мин
             - W["fraud"] * df.fraud_risk.values
             - W["broker"] * df.broker_prob.values.clip(0, 1))
    order = np.argsort(-score)[:top]
    ids = members.id.tolist()
    out = []
    for i in order:
        out.append({
            "lid": df.lid.iloc[i], "score": round(float(score[i]), 1), "per_person": int(per_person[i]),
            "fits_all": bool(fit[i].all()), "over_budget": [ids[j] for j in np.where(~fit[i])[0]],
            "commute": {ids[j]: int(round(mins[i, j])) for j in range(n)},
            "commute_gap": int(round(mins[i].max() - mins[i].min())),
            "crowded": bool(crowd[i] > 0), "people_per_room": round(n / df.rooms.iloc[i], 1),
            # для объяснения «чем хорош вариант»
            "max_commute": int(round(mins[i].max())), "area_pp": int(round(df.area.iloc[i] / n)),
            "headroom_pct": int(round((1 - per_person[i] / budgets.min()) * 100)),
            "below_market_pct": int(round((1 - df.price.iloc[i] / df.fair_price.iloc[i]) * 100)),
        })
    return out


def evaluate(listings: pd.DataFrame, students: pd.DataFrame, unis: pd.DataFrame, n_parties=150, seed=0) -> dict:
    """Метрика для жюри: наш подбор против бейзлайна «самая дешёвая квартира рядом с вузом лидера».

    Берём случайные пати (2–6 человек из двух разных вузов), для каждой выбираем квартиру двумя способами
    и сравниваем: всем ли по карману и какова самая долгая дорога в пати.
    """
    rng = np.random.default_rng(seed)
    s = students.assign(id=students.student_id)
    ours, base = [], []
    for _ in range(n_parties):
        two = rng.choice(unis.university, size=2, replace=False)  # в пати часто люди из разных вузов
        pool = s[s.university.isin(two)]
        size = int(rng.integers(2, 7))
        if len(pool) < size:
            continue
        mem = pool.sample(size, random_state=int(rng.integers(1e9)))
        uni = mem.university.iloc[0]  # вуз «лидера» для бейзлайна
        res = listings_for_party(listings, mem, unis, top=1)
        if not res:
            continue
        ours.append((res[0]["fits_all"], max(res[0]["commute"].values())))
        # бейзлайн: самая дешёвая подходящая по размеру квартира в 3 км от вуза лидера
        u = unis.set_index("university").loc[uni]
        cand = listings[(listings.rooms * 3 >= size) & (listings.risk_level != "high")
                        & (haversine_km(listings.lat, listings.lon, u.lat, u.lon) <= 3)]
        if cand.empty:
            base.append((False, 999))
            continue
        b = cand.nsmallest(1, "price").iloc[0]
        mins = [commute_minutes(haversine_km(b.lat, b.lon, *unis.set_index("university").loc[x, ["lat", "lon"]]),
                                t) for x, t in zip(mem.university, mem.transport)]
        base.append((bool((b.price / size <= mem.budget).all()), float(np.max(mins))))
    o, bb = np.array(ours, dtype=float), np.array(base, dtype=float)
    return {"n_parties": int(len(o)),
            "fits_all_ours": float(o[:, 0].mean()), "fits_all_baseline": float(bb[:, 0].mean()),
            "max_commute_ours": float(np.median(o[:, 1])), "max_commute_baseline": float(np.median(bb[:, 1])),
            # главная метрика: всем по карману И никто не едет дольше 30 минут
            "good_ours": float(((o[:, 0] == 1) & (o[:, 1] <= GOOD_MIN)).mean()),
            "good_baseline": float(((bb[:, 0] == 1) & (bb[:, 1] <= GOOD_MIN)).mean())}
