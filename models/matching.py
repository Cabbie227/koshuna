"""Модель №1: подбор соседа по совместимости.

Простыми словами:
  1. Для пары студентов считаем «сходство» по каждому пункту анкеты
     (режим сна, чистота, курение, гости, шум, общий язык, интересы, бюджет)
     — число от 0 (совсем разные) до 1 (одинаковые).
  2. Не все пункты одинаково важны. Курение важнее, чем любимый фильм.
     Насколько важен каждый пункт, модель (логистическая регрессия) УЧИТ
     на размеченных парах из опроса: «жили вместе — ужились / не ужились».
  3. Итог: вероятность «уживутся» = процент совместимости.
     Объяснение = пункты, которые сильнее всего добавили или убавили процент.

Метрика: ROC-AUC и accuracy на отложенных парах, в сравнении с бейзлайном
«все пункты равны» (простое среднее сходств).
"""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import train_test_split

FEATURES = ["sleep", "cleanliness", "smoking", "guests", "noise", "language", "interests", "budget", "same_uni"]
def _split(s):
    return set(s.split("|")) if isinstance(s, str) and s else set()


def pair_features(a: pd.DataFrame, b: pd.DataFrame) -> pd.DataFrame:
    """Сходство пар (a[i], b[i]) построчно. Каждое значение в [0, 1]."""
    a, b = a.reset_index(drop=True), b.reset_index(drop=True)
    la, lb = a.languages.apply(_split), b.languages.apply(_split)
    ia, ib = a.interests.apply(_split), b.interests.apply(_split)
    smoke_ok = (a.smoking == b.smoking) | ((a.ok_with_smoking == 1) & (b.ok_with_smoking == 1))
    return pd.DataFrame({
        "sleep": np.clip(1 - (a.bedtime - b.bedtime).abs() / 5, 0, 1),
        "cleanliness": 1 - (a.cleanliness - b.cleanliness).abs() / 4,
        "smoking": smoke_ok.astype(float),
        "guests": 1 - (a.guests - b.guests).abs() / 4,
        "noise": 1 - (a.noise - b.noise).abs() / 4,
        "language": [float(len(x & y) > 0) for x, y in zip(la, lb)],
        "interests": [len(x & y) / max(len(x | y), 1) for x, y in zip(ia, ib)],  # мера Жаккара
        "budget": np.clip(1 - (a.budget - b.budget).abs() / 10000, 0, 1),
        "same_uni": (a.university == b.university).astype(float),
    })


def _pairs_matrix(students: pd.DataFrame, pairs: pd.DataFrame) -> pd.DataFrame:
    s = students.set_index("student_id")
    return pair_features(s.loc[pairs.student_a], s.loc[pairs.student_b])


def train(students: pd.DataFrame, pairs: pd.DataFrame):
    X = _pairs_matrix(students, pairs)
    y = pairs.compatible.values
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.25, stratify=y, random_state=0)

    model = LogisticRegression(max_iter=1000).fit(X_tr, y_tr)
    proba = model.predict_proba(X_te)[:, 1]

    # Бейзлайн: все пункты анкеты одинаково важны
    base = X_te.mean(axis=1).values
    base_thr = np.quantile(X_tr.mean(axis=1), 1 - y_tr.mean())  # порог так, чтобы доля «подходят» совпала

    metrics = {
        "roc_auc_model": float(roc_auc_score(y_te, proba)),
        "roc_auc_baseline_equal_weights": float(roc_auc_score(y_te, base)),
        "accuracy_model": float(accuracy_score(y_te, proba >= 0.5)),
        "accuracy_baseline": float(accuracy_score(y_te, base >= base_thr)),
        "n_pairs_test": int(len(y_te)),
        "weights": dict(zip(FEATURES, model.coef_[0].round(2).tolist())),
    }
    model.fit(X, y)
    return model, metrics


def recommend(model, me: dict, students: pd.DataFrame, top_k=5, same_gender=True) -> pd.DataFrame:
    cand = students
    if same_gender:
        cand = cand[cand.gender == me["gender"]]
    me_rows = pd.DataFrame([me] * len(cand))
    f = pair_features(me_rows, cand).set_index(cand.index)
    cand = cand.assign(compatibility=model.predict_proba(f[FEATURES])[:, 1])
    top = cand.nlargest(top_k, "compatibility")
    top["why"] = [explain(model, f.loc[i]) for i in top.index]
    return top


def explain(model, feat_row: pd.Series, n=3) -> dict:
    """Вклад каждого пункта = вес × (сходство − 0.5). Возвращаем ключи самых больших плюсов и минусов."""
    contrib = pd.Series(model.coef_[0] * (feat_row[FEATURES].values - 0.5), index=FEATURES)
    pros = [k for k, v in contrib.nlargest(n).items() if v > 0.05]
    cons = [k for k, v in contrib.nsmallest(2).items() if v < -0.25]
    # для слабого звена: где пара расходится сильнее всего, даже если расхождение небольшое
    weak = [k for k, v in contrib.nsmallest(3).items() if v < 0]
    return {"pros": pros, "cons": cons, "weak": weak}
