"""Генерация синтетических данных для koshuna.

Зачем: реальных размеченных данных за 3 дня не набрать, поэтому делаем
правдоподобную синтетику с известными закономерностями. Ручную выборку
(реальные объявления, ответы опроса) потом просто дописываем в те же CSV.

Запуск:  python scripts/generate_data.py
Результат: data/universities.csv, data/listings.csv, data/students.csv, data/pairs.csv
"""
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DATA.mkdir(exist_ok=True)
rng = np.random.default_rng(42)  # фиксированный seed: данные одинаковые у всей команды

# ---------- Университеты: реальные координаты главных корпусов ----------
# Источник: OpenStreetMap (Nominatim/Photon), декабрь 2026. Адрес — для ручной проверки.
UNIVERSITIES = [
    ("КНУ им. Ж. Баласагына", 42.88238, 74.58708),          # ул. Фрунзе / Турусбекова
    ("КРСУ им. Б. Ельцина", 42.87341, 74.61407),            # ул. Киевская, 44
    ("АУЦА", 42.81169, 74.62708),                           # ул. Аалы Токомбаева, 7/6
    ("КГТУ им. И. Раззакова", 42.84546, 74.58747),          # пр. Ч. Айтматова, 66
    ("КТУ «Манас»", 42.83503, 74.57589),                    # кампус Джал, ул. Ажыбек баатыра
    ("КГМА им. И. Ахунбаева", 42.84215, 74.60686),          # ул. Ахунбаева, 92
    ("Международный университет Ала-Тоо", 42.85661, 74.68080),  # ул. Анкара, 1/8
    ("БГУ им. К. Карасаева", 42.85035, 74.58508),           # ул. Жаманбаева
    ("КГУ им. И. Арабаева", 42.87383, 74.60517),            # ул. Раззакова, 51а
    ("КЭУ им. М. Рыскулбекова", 42.88183, 74.59603),        # ул. Тоголок Молдо, 58
    ("КГУСТА им. Н. Исанова", 42.83894, 74.60148),          # ул. Малдыбаева, 34б
    ("КНАУ им. К. Скрябина", 42.85082, 74.60368),           # ул. Медерова, 68
    ("КГЮА", 42.87636, 74.57977),                           # пр. Чуй, 180а
    ("МУК (Международный университет Кыргызстана)", 42.86637, 74.57066),  # центр. кампус, ул. Л. Толстого, 17а/1
    ("КГАФКиС (физкультуры и спорта)", 42.84441, 74.61382),  # ул. Ахунбаева, 97
    ("МВШМ (Международная высшая школа медицины)", 42.87087, 74.55525),  # ул. Интергельпо, 1Ф
    ("Салымбеков университет", 42.88000, 74.55650),         # ул. Фучика, 3 — точка по улице, приблизительно
]
# Медицинские вузы, куда в основном поступают студенты из Индии и Пакистана
MED_UNIS = ["КГМА им. И. Ахунбаева", "МВШМ (Международная высшая школа медицины)", "КРСУ им. Б. Ельцина",
            "Салымбеков университет", "КНУ им. Ж. Баласагына"]

# ---------- Районы: центр, разброс и базовая цена за м² (сом/мес) ----------
DISTRICTS = {
    #  название        lat      lon     цена_м2
    "Центр":        (42.8746, 74.6033, 520),
    "Золотой квадрат": (42.8700, 74.6100, 600),
    "Асанбай":      (42.8180, 74.6290, 430),
    "Джал":         (42.8330, 74.5620, 380),
    "Восток-5":     (42.8330, 74.6420, 360),
    "Кок-Жар":      (42.8220, 74.6100, 400),
    "Аламедин-1":   (42.8880, 74.6420, 330),
    "Западный":     (42.8760, 74.5550, 320),
    "Тунгуч":       (42.8440, 74.6230, 350),
    "Кырман":       (42.8560, 74.6750, 300),
    "12 мкр":       (42.8450, 74.6000, 390),
}
RENOVATION = {"без ремонта": 0.85, "косметический": 1.0, "евроремонт": 1.25}

FRAUD_PHRASES = [
    "срочно", "предоплата", "только WhatsApp", "переведите задаток", "я сейчас за границей",
    "ключи отправлю курьером", "без просмотра", "первым трём",
]
BROKER_PHRASES = [
    "комиссия 50%", "услуги агентства", "агентство недвижимости", "оплата услуг риелтора после заселения",
    "работаем без выходных", "есть и другие варианты", "комиссия 100% от месячной оплаты", "агент",
]
BROKER_CONTACTS = [f"агент {n} +996 70{i} {100 + 37 * i} {200 + 11 * i}" for i, n in
                   enumerate(["Айгуль", "Марат", "Елена", "Нурбек", "Жанара", "Сергей"])]
NORMAL_PHRASES = [
    "рядом остановка", "есть интернет", "тихие соседи", "можно студентам", "мебель и техника",
    "рядом магазин", "показ в любое время", "долгосрочно", "бойлер", "балкон",
]


def haversine_km(lat1, lon1, lat2, lon2):
    """Расстояние по прямой между двумя точками на Земле в км."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


def make_listings(n=1800, fraud_rate=0.08):
    names = list(DISTRICTS)
    rows = []
    photo_counter = iter(range(100, 10**6))  # у честных объявлений свои уникальные фото
    stolen_photos = [f"ph{i:05d}" for i in range(40)]  # «украденные» фото, которые мошенники постят много раз
    for i in range(n):
        d = rng.choice(names)
        dlat, dlon, base_m2 = DISTRICTS[d]
        lat = dlat + rng.normal(0, 0.006)
        lon = dlon + rng.normal(0, 0.008)
        # ~15% — частные дома (для больших пати), чаще на окраинах
        kind = "house" if rng.random() < (0.25 if base_m2 < 400 else 0.06) else "apartment"
        if kind == "house":
            rooms = int(rng.choice([3, 4, 4, 5, 6]))
            area = round(float(rng.normal(40 + rooms * 22, 15)), 1)
            total_floors = int(rng.choice([1, 1, 2]))
            floor = 1
        else:
            rooms = int(rng.choice([1, 1, 1, 2, 2, 3, 4]))
            area = round(float(rng.normal(22 + rooms * 16, 6)), 1)
            total_floors = int(rng.choice([4, 5, 9, 12, 16]))
            floor = int(rng.integers(1, total_floors + 1))
        area = max(area, 14)
        renovation = rng.choice(list(RENOVATION), p=[0.25, 0.5, 0.25])
        furnished = int(rng.random() < 0.75)
        dist_uni = min(haversine_km(lat, lon, u[1], u[2]) for u in UNIVERSITIES)

        # «Истинная» рыночная цена: площадь × ставка района × ремонт, + бонусы/штрафы
        price = area * base_m2 * RENOVATION[renovation]
        price *= 1.08 if furnished else 0.92
        if kind == "house":
            price *= 0.72  # частный дом дешевле за м², зато большой
        else:
            price *= 0.95 if floor in (1, total_floors) else 1.0  # первый/последний этаж дешевле
        price *= 1 + 0.05 * max(0, 2 - dist_uni)  # близость к вузу добавляет до +10%
        price *= rng.lognormal(0, 0.10)  # рыночный шум ±10%

        is_fraud = int(rng.random() < fraud_rate)
        is_broker = int(not is_fraud and rng.random() < 0.12)
        # много честных хозяев тоже новички на площадке
        account_age = int(rng.integers(0, 30)) if rng.random() < 0.2 else int(rng.integers(30, 1500))
        photos = [f"ph{next(photo_counter):05d}" for _ in range(int(rng.integers(3, 8)))]
        phrases = list(rng.choice(NORMAL_PHRASES, size=3, replace=False))
        contact = rng.choice(["звонок", "Telegram", "WhatsApp"], p=[0.5, 0.3, 0.2])

        if is_fraud:
            # не все мошенники «идеальные»: часть ставит цену почти рыночную, часть без слов-маркеров
            price *= rng.uniform(0.40, 0.70) if rng.random() < 0.75 else rng.uniform(0.70, 0.95)
            account_age = int(rng.integers(0, 30)) if rng.random() < 0.7 else int(rng.integers(30, 900))  # взломанные аккаунты
            if rng.random() < 0.6:
                photos[:2] = list(rng.choice(stolen_photos, size=2, replace=False))
            if rng.random() < 0.75:
                phrases = list(rng.choice(FRAUD_PHRASES, size=int(rng.integers(1, 3)), replace=False)) + phrases[:2]
            if rng.random() < 0.5:
                contact = "только WhatsApp"
        elif is_broker:
            # посредник: наценка к рынку, «комиссия», один и тот же контакт во многих объявлениях
            price *= rng.uniform(1.05, 1.25)
            if rng.random() < 0.7:
                phrases = list(rng.choice(BROKER_PHRASES, size=int(rng.integers(1, 3)), replace=False)) + phrases[:2]
            contact = rng.choice(BROKER_CONTACTS) if rng.random() < 0.8 else contact
            account_age = int(rng.integers(100, 2000))
        else:
            # честные объявления тоже бывают дешёвыми, «срочными» и с предоплатой за месяц
            if rng.random() < 0.06:
                price *= rng.uniform(0.65, 0.85)
            if rng.random() < 0.08:
                phrases.append("срочно")
            if rng.random() < 0.10:
                phrases.append("предоплата за первый месяц")
            if rng.random() < 0.04:
                contact = "только WhatsApp"

        title = (f"Дом, {rooms} комн., {d}, {area:.0f} м²" if kind == "house"
                 else f"{rooms}-комн. квартира, {d}, {area:.0f} м²")
        desc = f"{title}. {renovation.capitalize()}. " + ", ".join(phrases) + "."
        rows.append(dict(
            listing_id=i, kind=kind, district=d, lat=round(lat, 5), lon=round(lon, 5), rooms=rooms, area=area,
            floor=floor, total_floors=total_floors, renovation=renovation, furnished=furnished,
            price=int(round(price, -2)), description=desc, contact=contact, account_age_days=account_age,
            photo_ids="|".join(photos), is_fraud=is_fraud, is_broker=is_broker, source="synthetic",
        ))
    return pd.DataFrame(rows)


# ---------- Студенты и анкета ----------
LANGS = ["кыргызский", "русский", "английский", "казахский", "узбекский", "хинди", "урду", "турецкий"]
INTERESTS = [
    "спорт", "футбол", "игры", "аниме", "музыка", "гитара", "кино", "книги", "программирование",
    "готовка", "походы", "горы", "фотография", "танцы", "робототехника", "медицина", "бизнес",
]
ORIGINS = ["Ош", "Нарын", "Каракол", "Талас", "Баткен", "Джалал-Абад", "Бишкек", "Индия", "Пакистан",
           "Казахстан", "Узбекистан", "Таджикистан"]


# Имена для демо-профилей (по стране/региону и полу)
NAMES = {
    ("kg", "м"): ["Айбек", "Нурлан", "Эрлан", "Бакыт", "Азамат", "Тимур", "Улан", "Данияр", "Мирлан", "Адилет", "Бекзат", "Эмир"],
    ("kg", "ж"): ["Айпери", "Айжан", "Нургуль", "Бегимай", "Жылдыз", "Асель", "Мээрим", "Айдай", "Камила", "Элиза", "Нурай", "Сезим"],
    ("in", "м"): ["Rahul", "Arjun", "Vikram", "Rohan", "Aditya", "Karan", "Siddharth", "Aman"],
    ("in", "ж"): ["Priya", "Ananya", "Sneha", "Pooja", "Riya", "Neha", "Kavya", "Isha"],
    ("pk", "м"): ["Ali", "Hamza", "Usman", "Bilal", "Saad", "Zain"],
    ("pk", "ж"): ["Ayesha", "Fatima", "Zara", "Hira", "Sana", "Maryam"],
    ("kz", "м"): ["Ерлан", "Нурсултан", "Алихан", "Санжар"], ("kz", "ж"): ["Аружан", "Дана", "Айгерим", "Томирис"],
    ("uz", "м"): ["Жасур", "Шерзод", "Бобур", "Азиз"], ("uz", "ж"): ["Малика", "Дилноза", "Нигора", "Севара"],
    ("tj", "м"): ["Фирдавс", "Рустам", "Далер", "Сухроб"], ("tj", "ж"): ["Мадина", "Шахзода", "Зарина", "Парвина"],
}
ZODIAC = ["aries", "taurus", "gemini", "cancer", "leo", "virgo", "libra", "scorpio", "sagittarius", "capricorn",
          "aquarius", "pisces"]
ORIGIN_GROUP = {"Индия": "in", "Пакистан": "pk", "Казахстан": "kz", "Узбекистан": "uz", "Таджикистан": "tj"}


def make_students(n=400):
    rows = []
    for i in range(n):
        origin = rng.choice(ORIGINS, p=[.12, .07, .07, .06, .06, .1, .05, .18, .08, .08, .07, .06])
        foreign = origin in ("Индия", "Пакистан", "Казахстан", "Узбекистан", "Таджикистан")
        if origin in ("Индия", "Пакистан"):
            langs = {"английский", "хинди" if origin == "Индия" else "урду"}
            uni = rng.choice(MED_UNIS, p=[.4, .3, .1, .1, .1])
        else:
            native = {"Казахстан": "казахский", "Узбекистан": "узбекский", "Таджикистан": "русский"}
            langs = {"русский", native.get(origin, "кыргызский")}
            if rng.random() < 0.3:
                langs.add("английский")
            if rng.random() < 0.15:
                langs.add("турецкий")
            uni = rng.choice([u[0] for u in UNIVERSITIES])
        budget = int(round(rng.normal(14000 if not foreign else 20000, 4000), -3))
        rows.append(dict(
            student_id=i,
            name=None,  # заполним ниже, когда знаем пол
            gender=rng.choice(["м", "ж"]),
            age=int(rng.integers(17, 25)),
            origin=origin,
            university=uni,
            budget=max(budget, 6000),
            bedtime=int(np.clip(round(rng.normal(24, 1.5)), 21, 28)),  # 24 = полночь, 26 = 2 ночи
            cleanliness=int(rng.integers(1, 6)),  # 1 — пофиг, 5 — идеальный порядок
            smoking=int(rng.random() < 0.15),
            ok_with_smoking=0,  # заполним ниже
            guests=int(rng.integers(1, 6)),  # 1 — никогда, 5 — постоянно
            noise=int(rng.integers(1, 6)),  # насколько шумный образ жизни
            languages="|".join(sorted(langs)),
            interests="|".join(rng.choice(INTERESTS, size=3, replace=False)),
            source="synthetic",
        ))
    df = pd.DataFrame(rows)
    df["ok_with_smoking"] = ((df.smoking == 1) | (rng.random(len(df)) < 0.25)).astype(int)
    df["name"] = [rng.choice(NAMES[(ORIGIN_GROUP.get(o, "kg"), g)]) for o, g in zip(df.origin, df.gender)]
    n = len(df)
    df["occupation"] = rng.choice(["study", "study_work", "work"], size=n, p=[.65, .3, .05])
    df["payment"] = [rng.choice(["work", "mixed"]) if o != "study" else rng.choice(["parents", "scholarship", "mixed"],
                     p=[.7, .15, .15]) for o in df.occupation]
    df["deposit_ok"] = (rng.random(n) < 0.7).astype(int)
    df["room_share_max"] = rng.choice([1, 2, 3], size=n, p=[.35, .5, .15])
    df["transport"] = rng.choice(["transit", "bike", "car", "ecar"], size=n, p=[.75, .1, .1, .05])
    df["district"] = rng.choice(list(DISTRICTS), size=n)
    df["zodiac"] = rng.choice(ZODIAC + [""] * 6, size=n)
    df["hobbies"] = df.interests.str.replace("|", ", ")
    return df


def true_compatibility(a, b):
    """Скрытая «истина» для синтетической разметки пар.

    Это имитация того, что мы узнаём из опроса («уживались ли вы с соседом?»).
    Модель НЕ видит эту формулу — она учит веса только по меткам 0/1.
    """
    s = 0.0
    s -= 0.9 * abs(a.bedtime - b.bedtime) / 3
    s -= 0.8 * abs(a.cleanliness - b.cleanliness) / 4
    s -= 1.6 * (a.smoking != b.smoking and not (a.ok_with_smoking and b.ok_with_smoking))
    s -= 0.5 * abs(a.guests - b.guests) / 4
    s -= 0.4 * abs(a.noise - b.noise) / 4
    s += 0.7 * (len(set(a.languages.split("|")) & set(b.languages.split("|"))) > 0)
    s += 0.2 * len(set(a.interests.split("|")) & set(b.interests.split("|")))
    s -= 0.6 * abs(a.budget - b.budget) / 8000
    return s + 0.8


def make_pairs(students, n=3000):
    """Пары «подходят / не подходят» — как будто из опроса про прошлых соседей."""
    rows = []
    for _ in range(n):
        i, j = rng.choice(len(students), size=2, replace=False)
        a, b = students.iloc[i], students.iloc[j]
        s = true_compatibility(a, b) + rng.normal(0, 0.35)  # люди отвечают неидеально
        rows.append(dict(student_a=int(a.student_id), student_b=int(b.student_id), compatible=int(s > 0)))
    return pd.DataFrame(rows)


if __name__ == "__main__":
    pd.DataFrame(UNIVERSITIES, columns=["university", "lat", "lon"]).to_csv(DATA / "universities.csv", index=False)
    pd.DataFrame([(k, *v) for k, v in DISTRICTS.items()], columns=["district", "lat", "lon", "base_m2"]).to_csv(
        DATA / "districts.csv", index=False)
    listings = make_listings()
    listings.to_csv(DATA / "listings.csv", index=False)
    students = make_students()
    students.to_csv(DATA / "students.csv", index=False)
    pairs = make_pairs(students)
    pairs.to_csv(DATA / "pairs.csv", index=False)
    print(f"listings: {len(listings)} (мошеннических {listings.is_fraud.sum()})")
    print(f"students: {len(students)}, pairs: {len(pairs)} (подходят {pairs.compatible.mean():.0%})")
