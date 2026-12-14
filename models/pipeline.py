"""Движок koshuna: обучает три модели и оценивает объявления.

Один объект Engine создаётся при старте сервера:
  1. читает данные (синтетика + реальные объявления из data/listings_real.csv, если есть);
  2. обучает модель цены, детектор мошенников и модель совместимости;
  3. дальше умеет оценить ЛЮБОЕ объявление (в том числе новое, от пользователя).

Запуск отдельно — пересчитать метрики:  python -m models.pipeline
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from models import chat_filter, fraud_model, matching, party, price_model
from models.geo import BISHKEK_CENTER, haversine_km

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
ARTIFACTS = ROOT / "artifacts"

LISTING_COLUMNS = ["lid", "kind", "district", "lat", "lon", "rooms", "area", "floor", "total_floors", "renovation", "furnished",
                   "price", "description", "contact", "account_age_days", "photo_ids", "is_fraud", "is_broker", "source", "url"]


def load_listings_csv() -> pd.DataFrame:
    """Синтетические объявления + реальные, собранные командой вручную."""
    syn = pd.read_csv(DATA / "listings.csv")
    syn["lid"] = "s" + syn.listing_id.astype(str)  # стабильный id: s — синтетика, r — реальные, u — от пользователей
    frames = [syn]
    real = DATA / "listings_real.csv"
    if real.exists():
        r = pd.read_csv(real)
        r = r.dropna(subset=["lat", "lon", "price", "area"])  # без координат и цены объявление бесполезно
        if len(r):
            r["source"] = "real"
            r["lid"] = "r" + r.index.astype(str)
            frames.append(r)
    df = pd.concat(frames, ignore_index=True)
    for c in LISTING_COLUMNS:
        if c not in df:
            df[c] = np.nan
    df["kind"] = df.kind.fillna("apartment")
    return df


class Engine:
    def __init__(self):
        self.unis = pd.read_csv(DATA / "universities.csv")
        self.districts = pd.read_csv(DATA / "districts.csv")
        self.students = pd.read_csv(DATA / "students.csv")
        pairs = pd.read_csv(DATA / "pairs.csv")
        listings = self.add_geo(load_listings_csv())

        # 1) Цена. У реальных объявлений метка мошенничества обычно неизвестна — считаем честными.
        for_price = listings.assign(is_fraud=listings.is_fraud.fillna(0))
        self.price_model, price_metrics = price_model.train(for_price)
        real = for_price[for_price.source == "real"]
        if len(real) >= 10:  # отдельная проверка на реальных данных
            pred = price_model.predict_fair_price(self.price_model, real)
            price_metrics["mae_real_in_sample"] = float(np.mean(np.abs(pred - real.price)))
            price_metrics["n_real"] = int(len(real))

        # 2) Мошенники: учимся только там, где метка известна; цену берём out-of-fold (без утечки)
        fair_oof = price_model.out_of_fold_fair_price(for_price)
        labeled = listings.is_fraud.notna().values
        self.fraud_model, fraud_metrics = fraud_model.train(listings[labeled].reset_index(drop=True),
                                                            fair_oof[labeled])
        self.photo_counts = fraud_model.count_photos(listings)

        # 3б) Посредники: та же логика, метки is_broker (у реальных — если команда разметила)
        lb = listings.is_broker.notna().values
        self.broker_model, broker_metrics = fraud_model.train_broker(listings[lb].reset_index(drop=True), fair_oof[lb])
        self.contact_counts = fraud_model.count_contacts(listings)

        # 4) Фильтр чата: синтетика + реальные размеченные сообщения, если команда их собрала
        msgs = [pd.read_csv(DATA / "messages.csv")]
        if (DATA / "messages_real.csv").exists():
            real_msgs = pd.read_csv(DATA / "messages_real.csv").dropna(subset=["text", "label"])
            msgs.append(real_msgs.assign(template="real" + real_msgs.index.astype(str)))
        self.chat_model, chat_metrics = chat_filter.train(pd.concat(msgs, ignore_index=True))

        # 3) Соседи
        self.match_model, match_metrics = matching.train(self.students, pairs)

        self.listings = self.score(listings)
        party_metrics = party.evaluate(self.listings, self.students, self.unis)
        self.metrics = {"price": price_metrics, "fraud": fraud_metrics, "broker": broker_metrics,
                        "matching": match_metrics, "chat": chat_metrics, "party": party_metrics}

    # ---------- гео ----------
    def add_geo(self, df: pd.DataFrame) -> pd.DataFrame:
        df = df.copy()
        df["dist_center_km"] = haversine_km(df.lat, df.lon, *BISHKEK_CENTER)
        d = np.column_stack([haversine_km(df.lat, df.lon, u.lat, u.lon) for u in self.unis.itertuples()])
        df["dist_uni_km"] = d.min(axis=1)
        return df

    def nearest_district(self, lat: float, lon: float) -> str:
        d = haversine_km(self.districts.lat, self.districts.lon, lat, lon)
        return self.districts.district.iloc[int(np.argmin(d))]

    # ---------- оценка объявлений ----------
    def score(self, df: pd.DataFrame) -> pd.DataFrame:
        """Добавляет честную цену, вердикт, риск мошенничества и причины."""
        fair = price_model.predict_fair_price(self.price_model, df)
        feats = fraud_model.build_features(df, fair, self.photo_counts)
        out = df.assign(fair_price=np.round(fair, -2), price_ratio=feats.price_ratio.values)
        out["verdict"] = out.price_ratio.apply(price_model.price_verdict)
        out = out.join(fraud_model.predict_risk(self.fraud_model, feats))
        out["risk_reasons"] = [fraud_model.explain(r) for _, r in feats.iterrows()]
        bf = fraud_model.broker_features(df, fair, self.contact_counts)
        out = out.join(fraud_model.predict_broker(self.broker_model, bf))
        out["broker_reasons"] = [fraud_model.explain_broker(r) for _, r in bf.iterrows()]
        return out

    def score_one(self, item: dict) -> dict:
        """Оценить одно объявление (из формы «Проверить» или «Опубликовать»)."""
        row = {c: item.get(c) for c in LISTING_COLUMNS}
        row["kind"] = row["kind"] or "apartment"
        row["district"] = row["district"] or self.nearest_district(item["lat"], item["lon"])
        df = self.add_geo(pd.DataFrame([row]))
        return self.score(df).iloc[0].to_dict()

    def add_listing(self, scored: dict):
        self.listings = pd.concat([self.listings, pd.DataFrame([scored])], ignore_index=True)


if __name__ == "__main__":
    eng = Engine()
    ARTIFACTS.mkdir(exist_ok=True)
    (ARTIFACTS / "metrics.json").write_text(json.dumps(eng.metrics, ensure_ascii=False, indent=2))
    print(json.dumps(eng.metrics, ensure_ascii=False, indent=2))
