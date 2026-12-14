"""Модель №4: ИИ-фильтр сообщений в чатах.

Простыми словами: каждое сообщение перед публикацией проходит через классификатор,
который относит его к одному из классов:
  ok — обычное общение; scam — мошенничество; ads — реклама/спам;
  offplatform — попытка увести человека в WhatsApp/Telegram или к посреднику.

Как устроено:
  1. Текст режем на кусочки букв (символьные n-граммы 2–5). Так модель понимает и опечатки,
     и «ватсап/вотсапка/whatsapp», и смесь русского с кыргызским.
  2. TF-IDF превращает кусочки в числа (редкие и характерные кусочки весят больше).
  3. Логистическая регрессия выбирает класс.
  4. Плюс правила, которые не ошибаются: номер телефона, ссылки t.me / wa.me — сразу offplatform.

Честная метрика: тестируем на ШАБЛОНАХ сообщений, которых модель не видела при обучении
(GroupShuffleSplit по шаблону). Иначе модель просто запомнила бы фразы.
"""
import re

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import precision_recall_fscore_support
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import Pipeline

LABELS = ["ok", "scam", "ads", "offplatform"]
PHONE = re.compile(r"(\+?996|\b0)[\s\-]?\d{3}[\s\-]?\d{3}[\s\-]?\d{3}")
LINK = re.compile(r"(t\.me/|wa\.me/|instagram\.com|https?://|www\.)", re.I)
MESSENGER = re.compile(r"(whats\s?app|ватсап|вотсап|вацап|телег|telegram|инст[уа]|директ)", re.I)
FLAG_THRESHOLD = 0.35   # выше — сообщение помечается предупреждением
BLOCK_THRESHOLD = 0.6   # выше — сообщение скрывается (можно раскрыть по кнопке)


def _make():
    return Pipeline([
        ("tfidf", TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 5), min_df=2, sublinear_tf=True)),
        ("lr", LogisticRegression(max_iter=2000, class_weight="balanced", C=4)),
    ])


def rules(text: str):
    """Правила, в которых мы уверены. Возвращают класс или None."""
    if PHONE.search(text) or LINK.search(text):
        return "offplatform"
    return None


def train(messages: pd.DataFrame):
    groups = messages.get("template", pd.Series(range(len(messages))))
    tr, te = next(GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=0).split(messages, groups=groups))
    m_tr, m_te = messages.iloc[tr], messages.iloc[te]
    model = _make().fit(m_tr.text, m_tr.label)

    pred_combo = np.array([classify(model, t)["label"] for t in m_te.text])  # ровно та логика, что на сайте
    # бейзлайн: только правила + слова «предоплата/срочно» для мошенников
    pred_rules = np.array([rules(t) or ("scam" if re.search(r"предоплат|задат|срочно", t, re.I) else "ok")
                           for t in m_te.text])

    def report(pred):
        bad = m_te.label != "ok"
        flagged = pred != "ok"
        tp = (bad & flagged).sum()
        p, r, _, _ = precision_recall_fscore_support(m_te.label, pred, labels=LABELS[1:], zero_division=0)
        return {"precision_any": float(tp / max(flagged.sum(), 1)), "recall_any": float(tp / max(bad.sum(), 1)),
                "per_class": {c: {"precision": float(pp), "recall": float(rr)} for c, pp, rr in zip(LABELS[1:], p, r)}}

    metrics = {
        "model_plus_rules": report(pred_combo),
        "rules_only": report(pred_rules),
        "n_test": int(len(m_te)), "n_test_templates": int(pd.Series(groups).iloc[te].nunique()),
        "split": "по шаблонам: тестовые формулировки модель не видела",
    }
    model = _make().fit(messages.text, messages.label)
    return model, metrics


def classify(model, text: str) -> dict:
    """Класс сообщения, уверенность и нужно ли скрыть."""
    rule = rules(text)
    proba = dict(zip(model.classes_, model.predict_proba([text])[0]))
    if rule:
        label, score = rule, 1.0
    else:
        label = max(proba, key=proba.get)
        score = float(proba[label])
        if MESSENGER.search(text) and label == "ok":
            label, score = "offplatform", max(score, 0.6)
    flagged = label != "ok" and score >= FLAG_THRESHOLD
    return {"label": label if flagged else "ok", "score": round(score, 3),
            "hidden": bool(flagged and score >= BLOCK_THRESHOLD)}
