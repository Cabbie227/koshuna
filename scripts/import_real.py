"""Импорт реальных объявлений, собранных командой вручную.

Как пользоваться:
  1. Заполняйте data/listings_real_raw.csv (Google-таблица → «Скачать как CSV»). Колонки:
       url, kind, address, rooms, area, floor, total_floors, renovation, furnished, price,
       description, contact, account_age_days, is_fraud, is_broker
     - address: «ул. Киевская 44» или «7 мкр, 15» — город добавим сами;
     - renovation: без ремонта / косметический / евроремонт;  furnished: 1 или 0;
     - kind: apartment (квартира) или house (частный дом), пусто = apartment;
     - account_age_days, is_fraud, is_broker можно оставить пустыми
       (is_fraud = 1, если точно мошенник; is_broker = 1 — посредник/агентство, 0 — сам хозяин).
  2. python scripts/import_real.py
     Скрипт найдёт координаты по адресу (OpenStreetMap, 1 запрос в секунду — так требуют правила)
     и сохранит data/listings_real.csv. Уже найденные адреса берутся из кэша.
  3. Перезапустите сервер — модели переобучатся с реальными данными.

Если у объявления уже есть координаты (колонки lat, lon — например, lalafo показывает метку на карте),
адрес не ищем. Мы берём только факты: ссылку, цену, комнаты, площадь, этаж, ремонт, мебель, район
и «собственник или агентство». Телефоны, фото, имена хозяев и тексты объявлений не копируем.
Текущая выборка (data/listings_real_raw.csv) — около сотни свежих объявлений lalafo.kg о долгосрочной
аренде в Бишкеке, собранных вручную через браузер с паузами между страницами.
"""
import json
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "listings_real_raw.csv"
OUT = ROOT / "data" / "listings_real.csv"
CACHE = ROOT / "data" / "geocode_cache.json"
BBOX = "74.45,42.95,74.80,42.75"  # Бишкек: запад, север, восток, юг


def geocode(address: str, cache: dict):
    if address in cache:
        return cache[address]
    q = urllib.parse.urlencode({"q": f"{address}, Бишкек", "format": "json", "limit": 1, "countrycodes": "kg",
                                "viewbox": BBOX, "bounded": 1})
    req = urllib.request.Request(f"https://nominatim.openstreetmap.org/search?{q}",
                                 headers={"User-Agent": "koshuna-student-housing/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r:
        res = json.load(r)
    time.sleep(1.1)  # правило Nominatim: не чаще 1 запроса в секунду
    cache[address] = [float(res[0]["lat"]), float(res[0]["lon"])] if res else None
    return cache[address]


def main():
    if not RAW.exists():
        cols = ["url", "kind", "address", "lat", "lon", "rooms", "area", "floor", "total_floors", "renovation", "furnished", "price",
                "description", "contact", "account_age_days", "is_fraud", "is_broker"]
        pd.DataFrame(columns=cols).to_csv(RAW, index=False)
        print(f"Создан пустой шаблон {RAW.relative_to(ROOT)} — заполните и запустите снова.")
        return
    df = pd.read_csv(RAW)
    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    for c in ("lat", "lon"):
        if c not in df:
            df[c] = None
    coords = []
    for addr, lat, lon in zip(df.address.fillna(""), df.lat, df.lon):
        if pd.notna(lat) and pd.notna(lon):
            coords.append([float(lat), float(lon)])
        else:
            coords.append(geocode(addr, cache) if addr.strip() else None)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    df["lat"] = [c[0] if c else None for c in coords]
    df["lon"] = [c[1] if c else None for c in coords]
    missing = df[df.lat.isna()]
    if len(missing):
        print("Не нашли адрес (уточните улицу/дом или впишите lat/lon вручную):", file=sys.stderr)
        for a in missing.address:
            print("  -", a, file=sys.stderr)
    df["kind"] = df.get("kind", pd.Series(index=df.index, dtype=object)).fillna("apartment")
    df["source"] = "real"
    df["photo_ids"] = ""
    df.to_csv(OUT, index=False)
    print(f"Сохранено {df.lat.notna().sum()} из {len(df)} объявлений → {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
