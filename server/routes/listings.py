"""Жильё: поиск на карте, проверка любого объявления, публикация. Плюс справочники и метрики моделей."""
import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException

from models.geo import haversine_km
from server import auth, db
from server.schemas import ListingIn
from server.state import engine, listing_by_lid, listing_json

router = APIRouter(prefix="/api")
RENOVATIONS = ["без ремонта", "косметический", "евроремонт"]


@router.get("/meta")
def meta():
    langs = sorted({l for s in engine.students.languages for l in s.split("|")} | {"английский", "русский"})
    interests = sorted({x for s in engine.students.interests for x in s.split("|")})
    src = engine.listings.source.fillna("synthetic").value_counts().to_dict()
    return {"universities": engine.unis.to_dict("records"), "districts": engine.districts.district.tolist(),
            "renovations": RENOVATIONS, "languages": langs, "interests": interests,
            "stats": {"listings": src, "users": db.q("SELECT COUNT(*) AS n FROM users WHERE is_demo = 0 AND (email IS NULL OR email NOT LIKE '%@demo.koshuna.kg')", one=True)["n"],
                      "parties": db.q("SELECT COUNT(*) AS n FROM parties WHERE is_demo = 0", one=True)["n"]}}


@router.get("/metrics")
def metrics():
    return engine.metrics


def travel_minutes(km: float) -> dict:
    road = km * 1.3
    return {"walk": round(road / 4.8 * 60), "transit": round(8 + road / 16 * 60)}


@router.get("/listings")
def listings(university: str, budget: int = 15000, radius: float = 3.0, people: int = 1, hide_risky: bool = False,
             hide_brokers: bool = False, include_demo: bool = True, kind: str = "any", limit: int = 300):
    uni = engine.unis[engine.unis.university == university]
    if uni.empty:
        raise HTTPException(404, "Университет не найден")
    u = uni.iloc[0]
    people = max(1, min(people, 10))
    df = engine.listings.assign(dist_km=haversine_km(engine.listings.lat, engine.listings.lon, u.lat, u.lon))
    df["per_person"] = df.price / people
    df = df[(df.dist_km <= radius) & (df.per_person <= budget) & (df.rooms * 3 >= people)]
    if hide_risky:
        df = df[df.risk_level != "high"]
    if hide_brokers:
        df = df[~df.is_broker_flag]
    if kind in ("apartment", "house"):
        df = df[df.kind == kind]
    if not include_demo:
        df = df[df.source.isin(["real", "user"])]
    df = df.assign(_o=df.risk_level.map({"low": 0, "medium": 1, "high": 2})).sort_values(["_o", "dist_km"])
    items = [listing_json(r) | {"dist_km": round(float(r["dist_km"]), 2), "per_person": int(r["per_person"]),
                                "travel": travel_minutes(float(r["dist_km"]))}
             for _, r in df.head(limit).iterrows()]
    return {"university": {"name": u.university, "lat": u.lat, "lon": u.lon},
            "summary": {"total": int(len(df)), "fair": int((df.verdict == "fair").sum()),
                        "high_risk": int((df.risk_level == "high").sum()), "brokers": int(df.is_broker_flag.sum()),
                        "median_per_person": None if df.empty else int(df.per_person.median())},
            "items": items}


@router.get("/listings/{lid}")
def one_listing(lid: str):
    row = listing_by_lid(lid)
    if row is None:
        raise HTTPException(404, "Объявление не найдено")
    return listing_json(row)


@router.post("/check")
def check_listing(item: ListingIn):
    """Проверить любое объявление: честная цена, риск мошенничества, посредник. Ничего не сохраняем."""
    s = engine.score_one(item.model_dump())
    keys = ["district", "fair_price", "price_ratio", "verdict", "fraud_risk", "risk_level", "risk_reasons",
            "broker_prob", "broker_reasons"]
    out = {k: (float(s[k]) if isinstance(s[k], (np.floating, float)) else s[k]) for k in keys}
    return out | {"price": item.price, "is_broker": bool(s["is_broker_flag"])}


@router.post("/listings")
def publish(item: ListingIn, user=Depends(auth.current_user)):
    data = item.model_dump() | {"account_age_days": None}
    s = engine.score_one(data)
    lid_num = db.ex("INSERT INTO listings (owner_id, kind, district, lat, lon, rooms, area, floor, total_floors, "
                    "renovation, furnished, price, description, contact, url) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (user["id"], item.kind, s["district"], item.lat, item.lon, item.rooms, item.area, item.floor,
                     item.total_floors, item.renovation, int(item.furnished), item.price, item.description,
                     item.contact, item.url))
    s.update(source="user", photo_ids="", lid=f"u{lid_num}")
    engine.add_listing(s)
    return {"lid": f"u{lid_num}", "verdict": s["verdict"], "risk_level": s["risk_level"],
            "fair_price": int(s["fair_price"]), "is_broker": bool(s["is_broker_flag"])}
