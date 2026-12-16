"""Модель №2: оценка честной цены аренды.

Идея простыми словами: модель смотрит на тысячи объявлений и учится,
сколько обычно стоит квартира с такими параметрами (район, площадь,
комнаты, этаж, ремонт, мебель, расстояние до вуза и центра).
Потом для нового объявления сравниваем реальную цену с предсказанной:
  цена / прогноз < 0.75  -> cheap «подозрительно дёшево» (сигнал для детектора мошенников)
  0.75 … 1.12            -> fair  «честная цена»
  > 1.12                 -> over  «завышена»

Алгоритм: градиентный бустинг — много маленьких деревьев решений,
каждое следующее исправляет ошибки предыдущих.
Метрика: MAE (средняя ошибка в сомах) против бейзлайна «средняя цена
за м² в районе × площадь» и «средняя цена по району».
"""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error
from sklearn.model_selection import KFold, cross_val_predict, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

CAT = ["district", "renovation", "kind"]  # kind: квартира или частный дом
NUM = ["area", "rooms", "floor", "total_floors", "furnished", "dist_uni_km", "dist_center_km", "lat", "lon"]
FEATURES = CAT + NUM

CHEAP, EXPENSIVE = 0.75, 1.12


def _make_pipeline():
    pre = ColumnTransformer([("cat", OneHotEncoder(handle_unknown="ignore"), CAT)], remainder="passthrough")
    gbr = GradientBoostingRegressor(n_estimators=400, learning_rate=0.05, max_depth=3, subsample=0.8, random_state=0)
    return Pipeline([("pre", pre), ("gbr", gbr)])


def train(listings: pd.DataFrame):
    """Учим только на честных объявлениях: мошеннические цены — это не рынок."""
    clean = listings[listings.is_fraud == 0]
    X, y = clean[FEATURES], np.log(clean.price)  # логарифм: ошибка в процентах, а не в сомах
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.2, random_state=0)

    model = _make_pipeline().fit(X_tr, y_tr)
    pred = np.exp(model.predict(X_te))
    true = np.exp(y_te)

    # Бейзлайн 1: средняя цена по району
    district_mean = np.exp(y_tr).groupby(X_tr.district).mean()
    base1 = X_te.district.map(district_mean).fillna(np.exp(y_tr).mean())
    # Бейзлайн 2: средняя цена за м² по району × площадь (сильнее, честнее сравнивать с ним)
    m2 = (np.exp(y_tr) / X_tr.area).groupby(X_tr.district).mean()
    base2 = X_te.district.map(m2) * X_te.area

    metrics = {
        "mae_model": float(mean_absolute_error(true, pred)),
        "mae_baseline_district_mean": float(mean_absolute_error(true, base1)),
        "mae_baseline_district_m2": float(mean_absolute_error(true, base2)),
        "mape_model": float(np.mean(np.abs(pred - true) / true)),
        "n_train": int(len(X_tr)),
        "n_test": int(len(X_te)),
    }
    # Финальная модель — на всех честных данных
    model = _make_pipeline().fit(X, y)
    return model, metrics


def out_of_fold_fair_price(listings: pd.DataFrame) -> np.ndarray:
    """«Честная» цена для КАЖДОГО объявления, предсказанная моделью, которая его не видела.

    Нужно для обучения детектора мошенников без утечки: иначе модель цены
    «помнит» объявление и отношение цена/прогноз получится нечестно хорошим.
    Мошеннические объявления в обучение не попадают вообще.
    """
    out = np.zeros(len(listings))
    kf = KFold(n_splits=5, shuffle=True, random_state=0)
    for tr_idx, te_idx in kf.split(listings):
        tr = listings.iloc[tr_idx]
        tr = tr[tr.is_fraud == 0]
        m = _make_pipeline().fit(tr[FEATURES], np.log(tr.price))
        out[te_idx] = np.exp(m.predict(listings.iloc[te_idx][FEATURES]))
    return out


def check_on_real(listings: pd.DataFrame, folds=5) -> dict | None:
    """Честная проверка на НАСТОЯЩИХ объявлениях (lalafo), которых модель не видела.

    Модель учится на синтетике + 4/5 реальных, проверяется на оставшейся 1/5 (и так 5 раз).
    Сравниваем с простым правилом «медианная цена за м² на реальном рынке × площадь».
    Если правило точнее — на сайте для реальных объявлений используем правило (так честнее),
    а модель включится, когда реальных объявлений станет больше.
    """
    real = listings[listings.source == "real"].reset_index(drop=True)
    syn = listings[(listings.source != "real") & (listings.is_fraud == 0)]
    if len(real) < 30:
        return None
    y = real.price.values
    p_model, p_rule = np.zeros(len(real)), np.zeros(len(real))
    for tr, te in KFold(folds, shuffle=True, random_state=0).split(real):
        train_df = pd.concat([syn, real.iloc[tr]])
        m = _make_pipeline().fit(train_df[FEATURES], np.log(train_df.price))
        p_model[te] = np.exp(m.predict(real.iloc[te][FEATURES]))
        p_rule[te] = (real.price / real.area).iloc[tr].median() * real.area.iloc[te]
    mae = lambda p: float(np.mean(np.abs(p - y)))
    mape = lambda p: float(np.mean(np.abs(p - y) / y))
    res = {"n_real": int(len(real)), "mae_model_real": mae(p_model), "mae_rule_real": mae(p_rule),
           "mape_model_real": mape(p_model), "mape_rule_real": mape(p_rule),
           "market_m2": float((real.price / real.area).median())}
    res["use_rule"] = res["mae_rule_real"] < res["mae_model_real"]
    return res


# Пороги, когда цена считается правилом: у правила ошибка больше, поэтому «дорого/дёшево» — только при сильном отклонении
CHEAP_RULE, EXPENSIVE_RULE = 0.6, 1.4


def predict_fair_price(model, listings: pd.DataFrame) -> np.ndarray:
    return np.exp(model.predict(listings[FEATURES]))


def price_verdict(ratio: float, rule: bool = False) -> str:
    """Код вердикта: cheap — подозрительно дёшево, over — завышена, fair — честная."""
    lo, hi = (CHEAP_RULE, EXPENSIVE_RULE) if rule else (CHEAP, EXPENSIVE)
    if ratio < lo:
        return "cheap"
    if ratio > hi:
        return "over"
    return "fair"
