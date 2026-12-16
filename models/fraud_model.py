"""Модель №3: детектор мошеннических объявлений.

Простыми словами: у мошенников есть «почерк».
  1. Цена сильно ниже рынка — приманка. Рынок знает модель №2,
     поэтому признак = реальная цена / честная цена.
  2. Слова-маркеры: «предоплата», «срочно», «без просмотра», «только WhatsApp»...
  3. Одни и те же фото в разных объявлениях (украденные картинки).
  4. Свежий аккаунт.
Из этих признаков логистическая регрессия выдаёт вероятность мошенничества.
Плюс жёсткие правила поверх (например, «предоплата + цена < 70% рынка» —
всегда высокий риск), чтобы очевидные случаи не зависели от модели.

Почему логистическая регрессия: её веса легко показать и объяснить жюри,
и она не переобучается на маленькой выборке.
Метрика: precision (из помеченных — сколько реально мошенники) и
recall (из всех мошенников — скольких поймали) на отложенной выборке,
в сравнении с «только правила».
"""
from collections import Counter

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_score, recall_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

SUSPICIOUS_WORDS = [
    "предоплат", "задаток", "срочно", "без просмотра", "за границей", "курьером",
    "первым трём", "переведите", "только whatsapp",
]
FEATURES = ["price_ratio", "n_suspicious_words", "has_prepay", "only_whatsapp", "log_account_age", "dup_photos"]
THRESHOLD = 0.5


def build_features(listings: pd.DataFrame, fair_price: np.ndarray, photo_counts: Counter = None) -> pd.DataFrame:
    """Превращает объявление в числа, понятные модели."""
    text = (listings.description.fillna("") + " " + listings.contact.fillna("")).str.lower()
    if photo_counts is None:
        photo_counts = count_photos(listings)
    photos = listings.photo_ids.fillna("").str.split("|")
    return pd.DataFrame({
        "price_ratio": listings.price.values / fair_price,
        "n_suspicious_words": text.apply(lambda t: sum(w in t for w in SUSPICIOUS_WORDS)).values,
        "has_prepay": text.str.contains(r"предоплат|задаток|переведите", regex=True).astype(int).values,
        "only_whatsapp": text.str.contains("только whatsapp").astype(int).values,
        # возраст аккаунта может быть неизвестен (проверка чужого объявления) — тогда берём «обычный» год
        "log_account_age": np.log1p(pd.to_numeric(listings.account_age_days, errors="coerce").fillna(365).values),
        # сколько фото этого объявления встречается ещё где-то в базе
        "dup_photos": photos.apply(lambda ps: sum(photo_counts[p] > 1 for p in ps if p)).values,
    }, index=listings.index)


def count_photos(listings: pd.DataFrame) -> Counter:
    return Counter(p for ps in listings.photo_ids.fillna("").str.split("|") for p in ps if p)


def rules(f: pd.DataFrame) -> pd.Series:
    """Жёсткие правила: очевидные случаи помечаем без модели."""
    return (
        ((f.has_prepay == 1) & (f.price_ratio < 0.7))
        | ((f.dup_photos >= 2) & (f.price_ratio < 0.8))
    )


def train(listings: pd.DataFrame, fair_price_oof: np.ndarray):
    X = build_features(listings, fair_price_oof)
    y = listings.is_fraud.values
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.3, stratify=y, random_state=0)

    model = Pipeline([("scale", StandardScaler()), ("lr", LogisticRegression(class_weight="balanced", max_iter=1000))])
    model.fit(X_tr, y_tr)

    proba = model.predict_proba(X_te)[:, 1]
    pred_model = proba >= THRESHOLD
    pred_rules = rules(X_te).values
    pred_combo = pred_model | pred_rules

    def pr(pred):
        return {"precision": float(precision_score(y_te, pred, zero_division=0)),
                "recall": float(recall_score(y_te, pred))}

    metrics = {
        "rules_only": pr(pred_rules),
        "model_only": pr(pred_model),
        "model_plus_rules": pr(pred_combo),
        "roc_auc": float(roc_auc_score(y_te, proba)),
        "n_test": int(len(y_te)),
        "n_fraud_test": int(y_te.sum()),
        "weights": dict(zip(FEATURES, model.named_steps["lr"].coef_[0].round(2).tolist())),
    }
    model.fit(X, y)  # финальная модель — на всех данных
    return model, metrics


def predict_risk(model, features: pd.DataFrame) -> pd.DataFrame:
    proba = model.predict_proba(features[FEATURES])[:, 1]
    flagged = rules(features).values
    risk = np.where(flagged, np.maximum(proba, 0.9), proba)
    level = np.select([risk >= 0.7, risk >= 0.4], ["high", "medium"], "low")
    return pd.DataFrame({"fraud_risk": risk, "risk_level": level}, index=features.index)


def explain(row: pd.Series) -> list:
    """Причины риска в виде кодов — сайт переводит их на русский/английский."""
    reasons = []
    if row.price_ratio < 0.75:
        reasons.append({"code": "below_market", "value": round(100 * (1 - row.price_ratio))})
    if row.has_prepay:
        reasons.append({"code": "prepay"})
    if row.only_whatsapp:
        reasons.append({"code": "only_whatsapp"})
    if row.dup_photos:
        reasons.append({"code": "dup_photos", "value": int(row.dup_photos)})
    if row.log_account_age < np.log1p(20):
        reasons.append({"code": "new_account"})
    if row.n_suspicious_words and not row.has_prepay:
        reasons.append({"code": "suspicious_words"})
    return reasons


# ======================= Посредники =======================
# Посредник не крадёт деньги, но выдаёт себя за хозяина и потом берёт комиссию (обычно 50–100% месячной аренды).
# «Почерк»: слова про комиссию/агентство, ОДИН контакт во многих объявлениях, цена выше рынка (из модели №2).
BROKER_WORDS = ["комисси", "агентств", "агент", "риелтор", "риэлтор", "услуг", "другие варианты", "без выходных"]
BROKER_FEATURES = ["price_ratio", "n_broker_words", "contact_dup", "has_commission"]


def count_contacts(listings: pd.DataFrame) -> Counter:
    return Counter(c.strip().lower() for c in listings.contact.fillna("") if c.strip())


def broker_features(listings: pd.DataFrame, fair_price: np.ndarray, contact_counts: Counter) -> pd.DataFrame:
    text = (listings.description.fillna("") + " " + listings.contact.fillna("")).str.lower()
    contacts = listings.contact.fillna("").str.strip().str.lower()
    generic = {"звонок", "telegram", "whatsapp", "только whatsapp", ""}  # не настоящие контакты
    return pd.DataFrame({
        "price_ratio": listings.price.values / fair_price,
        "n_broker_words": text.apply(lambda t: sum(w in t for w in BROKER_WORDS)).values,
        "contact_dup": [0 if c in generic else np.log1p(contact_counts[c] - 1) for c in contacts],
        "has_commission": text.str.contains("комисси").astype(int).values,
    }, index=listings.index)


def broker_rules(f: pd.DataFrame) -> pd.Series:
    return (f.has_commission == 1) | (f.contact_dup >= np.log1p(4))


def train_broker(listings: pd.DataFrame, fair_price_oof: np.ndarray):
    X = broker_features(listings, fair_price_oof, count_contacts(listings))
    y = listings.is_broker.values.astype(int)
    X_tr, X_te, y_tr, y_te = train_test_split(X, y, test_size=0.3, stratify=y, random_state=0)
    model = Pipeline([("scale", StandardScaler()), ("lr", LogisticRegression(class_weight="balanced", max_iter=1000))])
    model.fit(X_tr, y_tr)
    proba = model.predict_proba(X_te)[:, 1]

    def pr(pred):
        return {"precision": float(precision_score(y_te, pred, zero_division=0)),
                "recall": float(recall_score(y_te, pred))}

    metrics = {"rules_only": pr(broker_rules(X_te).values), "model_only": pr(proba >= THRESHOLD),
               "model_plus_rules": pr((proba >= THRESHOLD) | broker_rules(X_te).values),
               "roc_auc": float(roc_auc_score(y_te, proba)), "n_test": int(len(y_te)), "n_broker_test": int(y_te.sum()),
               "weights": dict(zip(BROKER_FEATURES, model.named_steps["lr"].coef_[0].round(2).tolist()))}
    model.fit(X, y)
    return model, metrics


def predict_broker(model, f: pd.DataFrame) -> pd.DataFrame:
    proba = model.predict_proba(f[BROKER_FEATURES])[:, 1]
    proba = np.where(broker_rules(f).values, np.maximum(proba, 0.8), proba)
    return pd.DataFrame({"broker_prob": proba, "is_broker_flag": proba >= THRESHOLD}, index=f.index)


def explain_broker(row: pd.Series) -> list:
    out = []
    if row.has_commission:
        out.append({"code": "commission"})
    elif row.n_broker_words:
        out.append({"code": "agency_words"})
    if row.contact_dup >= np.log1p(2):
        out.append({"code": "same_contact", "value": int(round(np.expm1(row.contact_dup))) + 1})
    if row.price_ratio > 1.08:
        out.append({"code": "markup", "value": round(100 * (row.price_ratio - 1))})
    return out


def score_on(y: np.ndarray, pred: pd.DataFrame) -> dict:
    """Метрики на реальных метках: сколько посредников нашли и сколько раз ошиблись."""
    flag = pred.is_broker_flag.values.astype(bool)
    return {"precision": float(precision_score(y, flag, zero_division=0)), "recall": float(recall_score(y, flag)),
            "roc_auc": float(roc_auc_score(y, pred.broker_prob.values)), "n": int(len(y)), "n_broker": int(y.sum()),
            "found": int((flag & (y == 1)).sum()), "false_alarms": int((flag & (y == 0)).sum())}
