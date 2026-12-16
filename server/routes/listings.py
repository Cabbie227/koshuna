"""Жильё: поиск на карте, проверка любого объявления, «Сдать жильё» (свои объявления). Плюс справочники и метрики."""
import json
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException

from models.geo import haversine_km
from server import auth, db
from server.schemas import ListingIn
from server.state import engine, listing_by_lid, listing_json

router = APIRouter(prefix="/api")
RENOVATIONS = ["без ремонта", "косметический", "евроремонт"]
GEO_CACHE = Path(__file__).resolve().parents[2] / "data" / "geocode_cache.json"
_geo_lock, _geo_last = threading.Lock(), [0.0]


@router.get("/meta")
def meta():
    langs = sorted({l for s in engine.students.languages for l in s.split("|")} | {"английский", "русский"})
    interests = sorted({x for s in engine.students.interests for x in s.split("|")})
    src = engine.visible().source.fillna("synthetic").value_counts().to_dict()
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
             hide_brokers: bool = False, kind: str = "any", limit: int = 300):
    uni = engine.unis[engine.unis.university == university]
    if uni.empty:
        raise HTTPException(404, "Университет не найден")
    u = uni.iloc[0]
    people = max(1, min(people, 10))
    shown = engine.visible()
    df = shown.assign(dist_km=haversine_km(shown.lat, shown.lon, u.lat, u.lon))
    df["per_person"] = df.price / people
    df = df[(df.dist_km <= radius) & (df.per_person <= budget) & (df.rooms * 3 >= people)]
    if hide_risky:
        df = df[df.risk_level != "high"]
    if hide_brokers:
        df = df[~df.is_broker_flag]
    if kind in ("apartment", "house"):
        df = df[df.kind == kind]
    if "max_people" in df:  # хозяин сам указал, сколько человек пускает
        df = df[df.max_people.isna() | (df.max_people >= people)]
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
            "broker_prob", "broker_reasons", "price_by_rule"]
    out = {k: (float(s[k]) if isinstance(s[k], (np.floating, float)) else s[k]) for k in keys}
    out["price_by_rule"] = bool(out["price_by_rule"])
    return out | {"price": item.price, "is_broker": bool(s["is_broker_flag"])}


@router.get("/geocode")
def geocode(q: str, user=Depends(auth.current_user)):
    """Поиск адреса в Бишкеке для формы «Сдать жильё» (OpenStreetMap Nominatim, не чаще 1 запроса в секунду)."""
    q = q.strip()[:120]
    if len(q) < 3:
        return {"items": []}
    cache = json.loads(GEO_CACHE.read_text()) if GEO_CACHE.exists() else {}
    key = "search:" + q.lower()
    if key not in cache:
        params = urllib.parse.urlencode({"q": f"{q}, Бишкек", "format": "json", "limit": 5, "countrycodes": "kg",
                                         "viewbox": "74.45,42.97,74.80,42.75", "bounded": 1, "accept-language": "ru"})
        req = urllib.request.Request(f"https://nominatim.openstreetmap.org/search?{params}",
                                     headers={"User-Agent": "koshuna-student-housing/1.0 (+https://github.com/Cabbie227/koshuna)"})
        with _geo_lock:
            time.sleep(max(0.0, 1.1 - (time.time() - _geo_last[0])))
            try:
                with urllib.request.urlopen(req, timeout=10) as r:
                    res = json.load(r)
            except Exception as e:
                print("geocode:", type(e).__name__, str(e)[:200])
                raise HTTPException(503, "Поиск адреса сейчас недоступен — поставьте метку на карте вручную")
            finally:
                _geo_last[0] = time.time()
        items, seen = [], set()
        for x in res:  # одно место OSM часто отдаёт дважды (русское и кыргызское название) — оставляем одно
            spot = (round(float(x["lat"]), 4), round(float(x["lon"]), 4))
            if spot not in seen:
                seen.add(spot)
                items.append({"label": ", ".join(x["display_name"].split(", ")[:3]), "lat": float(x["lat"]), "lon": float(x["lon"])})
        cache[key] = items
        try:
            GEO_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
        except OSError:
            pass  # на хостинге без записи на диск просто не кэшируем
    return {"items": cache[key]}


def _own_listing(lid: str, user: dict) -> dict:
    if not lid.startswith("u") or not lid[1:].isdigit():
        raise HTTPException(404, "Объявление не найдено")
    row = db.q("SELECT * FROM listings WHERE id = ?", (int(lid[1:]),), one=True)
    if not row:
        raise HTTPException(404, "Объявление не найдено")
    if row["owner_id"] != user["id"] and not user["is_moderator"]:
        raise HTTPException(403, "Это не ваше объявление")
    return row


@router.get("/my/listings")
def my_listings(user=Depends(auth.current_user)):
    ids = [f"u{r['id']}" for r in db.q("SELECT id FROM listings WHERE owner_id = ? ORDER BY id DESC", (user["id"],))]
    return {"items": [listing_json(row) for lid in ids if (row := listing_by_lid(lid)) is not None]}


@router.delete("/listings/{lid}")
def remove_listing(lid: str, user=Depends(auth.current_user)):
    """Снять объявление: хозяин или модератор."""
    _own_listing(lid, user)
    db.ex("DELETE FROM listings WHERE id = ?", (int(lid[1:]),))
    engine.listings = engine.listings[engine.listings.lid != lid].reset_index(drop=True)
    return {"ok": True}


@router.post("/listings")
def publish(item: ListingIn, user=Depends(auth.current_user)):
    if item.kind == "house":
        item.floor = item.total_floors = 1
    s = engine.score_one(item.model_dump() | {"account_age_days": None})
    extra = {"address": item.address.strip(), "max_people": item.max_people, "utilities": int(item.utilities),
             "deposit": item.deposit, "owner_id": user["id"]}
    lid_num = db.ex("INSERT INTO listings (owner_id, kind, district, lat, lon, rooms, area, floor, total_floors, "
                    "renovation, furnished, price, description, contact, url, address, max_people, utilities, deposit) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (user["id"], item.kind, s["district"], item.lat, item.lon, item.rooms, item.area, item.floor,
                     item.total_floors, item.renovation, int(item.furnished), item.price, item.description,
                     "", item.url, extra["address"], item.max_people, extra["utilities"], item.deposit))
    created = db.q("SELECT created_at FROM listings WHERE id = ?", (lid_num,), one=True)["created_at"]
    s.update(source="user", photo_ids="", lid=f"u{lid_num}", created_at=created, **extra)
    engine.add_listing(s)
    return {"lid": f"u{lid_num}", "verdict": s["verdict"], "risk_level": s["risk_level"],
            "fair_price": int(s["fair_price"]), "is_broker": bool(s["is_broker_flag"])}
