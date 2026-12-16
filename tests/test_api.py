"""Сквозные тесты основных сценариев koshuna (запуск: pytest -q)."""
import os
import tempfile

os.environ["KOSHUNA_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ["KOSHUNA_MODERATORS"] = "nazar@test.kg"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from server.main import app  # noqa: E402

UNI = "Международный университет Ала-Тоо"
BASE = dict(gender="м", age=20, origin="Ош", university=UNI, district="Кырман", occupation="study", hobbies="футбол",
            payment="parents", deposit_ok=True, budget=15000, bedtime=24, cleanliness=4, smoking=False,
            ok_with_smoking=False, guests=2, noise=2, languages=["русский", "кыргызский"], interests=["футбол"],
            room_share_max=2, transport="transit", avatar={"skin": 1, "hair": 2}, telegram="")


def register(name, email, **kw):
    c = TestClient(app)
    r = c.post("/api/auth/register", json=BASE | {"name": name, "email": email, "password": "secret123"} | kw)
    assert r.status_code == 200, r.text
    c.uid = r.json()["id"]
    return c


@pytest.fixture(scope="module")
def users():
    return {"nazar": register("Назар", "nazar@test.kg", telegram="nazar_dev"),
            "aibek": register("Айбек", "aibek@test.kg", telegram="aibek_kg"),
            "asel": register("Асель", "asel@test.kg", gender="ж")}


def test_auth(users):
    c = TestClient(app)
    assert c.get("/api/me").json()["user"] is None
    assert c.post("/api/auth/login", json={"email": "nazar@test.kg", "password": "wrong-pass"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "NAZAR@test.kg", "password": "secret123"}).status_code == 200
    me = c.get("/api/me").json()["user"]
    assert me["name"] == "Назар" and me["is_moderator"] == 1 and "password_hash" not in me
    r = TestClient(app).post("/api/auth/register", json=BASE | {"name": "Икс", "email": "nazar@test.kg", "password": "12345678"})
    assert r.status_code == 409
    # первый шаг регистрации: занятая почта и почта с ошибкой видны сразу
    assert c.post("/api/auth/check-email", json={"email": "Nazar@test.kg"}).status_code == 409
    assert c.post("/api/auth/check-email", json={"email": "not-an-email"}).status_code == 422
    assert c.post("/api/auth/check-email", json={"email": "fresh@test.kg"}).json() == {"ok": True}
    c.post("/api/auth/logout")
    assert c.get("/api/me").json()["user"] is None


def test_people_and_privacy(users):
    items = users["nazar"].get("/api/people").json()["items"]
    assert items and all(0 <= x["compatibility"] <= 1 for x in items)
    aibek = users["nazar"].get(f"/api/users/{users['aibek'].uid}").json()
    assert aibek["telegram"] is None  # не друзья — контакта не видно


def test_party_flow(users):
    n, a, s = users["nazar"], users["aibek"], users["asel"]
    r = n.post("/api/parties", json={"name": "Ала-Тоо Squad", "size_max": 4, "is_open": True})
    assert r.status_code == 200
    pid = r.json()["id"]
    assert n.post("/api/parties", json={"name": "Вторая", "size_max": 3}).status_code == 409  # одна пати на человека

    assert n.post("/api/party/invite", json={"user_id": a.uid}).json()["status"] == "invited"
    inv = a.get("/api/party").json()["invites"]
    assert len(inv) == 1
    assert a.post(f"/api/party-invites/{inv[0]['id']}/accept").status_code == 200

    assert s.post(f"/api/parties/{pid}/request").json()["status"] == "requested"
    lobby = n.get("/api/party").json()
    req = [p for p in lobby["pending"] if p["kind"] == "request"]
    assert a.post(f"/api/party-invites/{req[0]['id']}/accept").status_code == 403  # не лидер
    assert n.post(f"/api/party-invites/{req[0]['id']}/accept").status_code == 200

    lobby = n.get("/api/party").json()
    assert len(lobby["members"]) == 3 and 0 < lobby["compat"]["score"] <= 1 and lobby["compat"]["weak"]
    assert any(m["telegram"] == "aibek_kg" for m in lobby["members"])  # соседи по пати видят Telegram

    sug = n.get("/api/party/suggest").json()
    assert sug["items"] and all(x["id"] not in (n.uid, a.uid, s.uid) for x in sug["items"])

    homes = n.get("/api/party/homes").json()
    assert homes["picks"], "ИИ должен найти варианты жилья для пати"
    lid = homes["picks"][0]["lid"]
    assert set(map(int, homes["picks"][0]["commute"])) == {n.uid, a.uid, s.uid}
    assert a.post("/api/party/vote", json={"lid": lid, "vote": 1}).status_code == 200
    assert s.post("/api/party/vote", json={"lid": lid, "vote": 1}).status_code == 200
    opt = n.get("/api/party/homes").json()["options"]
    assert opt[0]["lid"] == lid and opt[0]["likes"] == 2
    assert a.post("/api/party/choose", json={"lid": lid}).status_code == 403
    assert n.post("/api/party/choose", json={"lid": lid}).status_code == 200

    assert n.post("/api/party/leave").status_code == 200  # лидер уходит — лидерство переходит
    assert a.get("/api/party").json()["party"]["leader_id"] == a.uid
    assert n.post("/api/parties", json={"name": "Новая пати", "size_max": 2}).status_code == 200


def test_demo_party_protection(users):
    parties = users["asel"].get("/api/parties").json()["items"]
    demo = next(p for p in parties if p["is_demo"])
    c = register("Тимур", "timur@test.kg")
    assert c.post(f"/api/parties/{demo['id']}/request").status_code == 400


def test_friends_and_dm(users):
    n, s = users["nazar"], users["asel"]
    assert n.post("/api/friends", json={"user_id": s.uid}).json()["status"] == "sent"
    inc = s.get("/api/friends").json()["incoming"]
    assert s.post(f"/api/friends/{inc[0]['request_id']}/accept").status_code == 200
    assert any(f["user"]["id"] == n.uid for f in s.get("/api/friends").json()["friends"])
    ch = n.post("/api/dm", json={"user_id": s.uid}).json()["channel"]
    assert n.post(f"/api/chat?channel={ch}", json={"body": "Привет! Смотри квартиру", "attach_type": "listing",
                                                   "attach_id": "s1"}).status_code == 200
    msgs = s.get(f"/api/chat?channel={ch}").json()["items"]
    assert msgs[-1]["attachment"]["type"] == "listing"
    stranger = register("Чужой", "x@test.kg")
    assert stranger.get(f"/api/chat?channel={ch}").status_code == 403


def test_chat_filter_and_moderation(users):
    n, a = users["nazar"], users["aibek"]
    dm = a.post("/api/dm", json={"user_id": n.uid}).json()["channel"]
    ok = a.post(f"/api/chat?channel={dm}", json={"body": "Кто идёт на футбол в субботу?"}).json()
    assert ok["flag"] is None
    bad = a.post(f"/api/chat?channel={dm}", json={"body": "Пишите в ватсап 0555 123 456, есть квартиры"}).json()
    assert bad["flag"] == "offplatform" and bad["hidden"]
    scam = a.post(f"/api/chat?channel={dm}", json={"body": "Срочно сдаю, нужна предоплата, без просмотра"}).json()
    assert scam["flag"] == "scam"
    assert a.post("/api/chat?channel=global", json={"body": "hi"}).status_code == 404  # общего чата больше нет
    queue = n.get("/api/mod/queue").json()["items"]
    assert any(m["id"] == bad["id"] for m in queue)
    assert a.get("/api/mod/queue").status_code == 403
    assert n.delete(f"/api/messages/{bad['id']}").status_code == 200
    assert n.post(f"/api/mod/users/{a.uid}/verify").status_code == 200
    assert a.get("/api/me").json()["user"]["verified"] == 1


def test_antiflood(users):
    s = users["asel"]
    dm = s.post("/api/dm", json={"user_id": users["nazar"].uid}).json()["channel"]
    codes = [s.post(f"/api/chat?channel={dm}", json={"body": f"сообщение номер {i}"}).status_code for i in range(8)]
    assert 429 in codes


def test_listings_check_and_publish(users):
    n = users["nazar"]
    r = n.get("/api/listings", params={"university": UNI, "budget": 15000, "people": 2}).json()
    assert r["summary"]["total"] > 0
    bad = dict(lat=42.857, lon=74.68, rooms=1, area=35, floor=3, total_floors=9, renovation="евроремонт",
               furnished=True, price=9000, description="Срочно! Предоплата, без просмотра", contact="только WhatsApp")
    c = n.post("/api/check", json=bad).json()
    assert c["risk_level"] == "high" and c["verdict"] == "cheap"
    broker = bad | {"price": 30000, "description": "Комиссия 50%, услуги агентства"}
    assert n.post("/api/check", json=broker).json()["is_broker"]
    assert n.post("/api/listings", json=bad | {"price": 16000, "description": "Рядом с Ала-Тоо"}).status_code == 200
    assert TestClient(app).post("/api/listings", json=bad).status_code == 401


def test_sell_own_listing(users, monkeypatch):
    """«Сдать жильё»: условия хозяина, «Мои объявления», фильтр по числу жильцов, снятие, чужое не снять."""
    n, a = users["nazar"], users["aibek"]
    flat = dict(lat=42.8746, lon=74.6033, rooms=2, area=54, floor=4, total_floors=9, renovation="косметический",
                furnished=True, price=24000, description="Рядом остановка, можно студентам",
                address="Киевская 44", max_people=2, utilities=True, deposit=10000)
    lid = n.post("/api/listings", json=flat).json()["lid"]
    mine = n.get("/api/my/listings").json()["items"]
    assert mine[0]["lid"] == lid and mine[0]["address"] == "Киевская 44" and mine[0]["utilities"]
    assert mine[0]["owner_id"] == n.uid and mine[0]["deposit"] == 10000
    near = dict(university=UNI, budget=50000, radius=10)
    ids = lambda people: {x["lid"] for x in a.get("/api/listings", params=near | {"people": people, "limit": 5000}).json()["items"]}
    assert lid in ids(2) and lid not in ids(3)            # хозяин пускает максимум двоих
    house = n.post("/api/listings", json=flat | {"kind": "house", "floor": 7, "total_floors": 7}).json()["lid"]
    assert next(x for x in n.get("/api/my/listings").json()["items"] if x["lid"] == house)["floor"] == 1
    assert a.delete(f"/api/listings/{lid}").status_code == 403   # чужое снять нельзя
    assert n.delete(f"/api/listings/{lid}").status_code == 200
    assert lid not in {x["lid"] for x in n.get("/api/my/listings").json()["items"]}
    # поиск адреса: короткий запрос не уходит наружу, ответ OpenStreetMap кэшируется
    from server.routes import listings as L
    assert n.get("/api/geocode", params={"q": "ab"}).json() == {"items": []}
    calls = []

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'[{"display_name": "44, Kievskaya, Bishkek, KG", "lat": "42.87", "lon": "74.60"}]'

    monkeypatch.setattr(L.urllib.request, "urlopen", lambda req, timeout=10: calls.append(req) or Resp())
    monkeypatch.setattr(L, "GEO_CACHE", L.Path(tempfile.mkdtemp()) / "geo.json")
    for _ in range(2):
        r = n.get("/api/geocode", params={"q": "Киевская 44"}).json()["items"]
        assert r[0]["lat"] == 42.87 and r[0]["label"].startswith("44")
    assert len(calls) == 1
    # удалил аккаунт — его объявления пропали с карты
    owner = register("Хозяин", "owner@test.kg")
    gone = owner.post("/api/listings", json=flat).json()["lid"]
    owner.delete("/api/me")
    assert n.get(f"/api/listings/{gone}").status_code == 404


def test_delete_account(users):
    c = register("Удалюсь", "del@test.kg")
    c.post("/api/parties", json={"name": "Одиночка", "size_max": 2})
    assert c.delete("/api/me").status_code == 200
    r = TestClient(app).post("/api/auth/login", json={"email": "del@test.kg", "password": "secret123"})
    assert r.status_code == 401


def test_demo_login():
    c = TestClient(app)
    assert c.post("/api/auth/demo").status_code == 200
    L = c.get("/api/party").json()
    assert len(L["members"]) == 3 and L["compat"]["score"] is not None   # готовая пати на троих
    assert len(L["pending"]) == 1                                          # и одна заявка
    pid = L["party"]["id"]
    assert len(c.get(f"/api/chat?channel=party:{pid}").json()["items"]) >= 3
    # песочница не видна другим людям в поиске
    other = TestClient(app); other.post("/api/auth/demo")
    me = c.get("/api/me").json()["user"]
    names = {p["id"] for p in other.get("/api/people", params={"limit": 500}).json()["items"]}
    assert me["id"] not in names
    assert pid not in {p["id"] for p in other.get("/api/parties").json()["items"]}  # и её пати тоже
    # ИИ-фильтр в демо: «хозяин» прислал схему с предоплатой — сообщение скрыто
    dms = [ch for ch in c.get("/api/chats").json()["items"] if ch["kind"] == "dm"]
    msgs = [m for ch in dms for m in c.get(f"/api/chat?channel={ch['channel']}").json()["items"]]
    assert any(m["hidden"] and m["flag"] == "scam" for m in msgs)


def test_notifications_and_telegram(monkeypatch):
    from server import notify
    a, b = register("Колокол", "bell-a@test.kg"), register("Звонок", "bell-b@test.kg")
    a.post("/api/parties", json={"name": "Звонари", "size_max": 3})
    assert a.post("/api/party/invite", json={"user_id": b.uid}).json()["status"] == "invited"
    cnt = b.get("/api/notifications/count").json()
    assert cnt["total"] == 1 and cnt["party"] == 1
    item = b.get("/api/notifications").json()["items"][0]
    assert item["kind"] == "party_invite" and item["params"]["party"] == "Звонари"
    # открыл страницу пати — уведомление прочитано
    b.post("/api/notifications/read", params={"link": "#/party"})
    assert b.get("/api/notifications/count").json()["total"] == 0
    # принял приглашение — лидер узнаёт; сообщения в чате пати не спамят: одно непрочитанное на чат
    inv = b.get("/api/party").json()["invites"][0]
    b.post(f"/api/party-invites/{inv['id']}/accept")
    assert a.get("/api/notifications").json()["items"][0]["kind"] == "party_joined"
    pid = a.get("/api/party").json()["party"]["id"]
    for text in ("привет", "как дела", "смотрим квартиры?"):
        b.post(f"/api/chat?channel=party:{pid}", json={"body": text})
    assert a.get("/api/notifications/count").json()["chat"] == 1

    # Telegram: без токена выключен, чужой webhook отклоняется
    assert b.get("/api/telegram").json() == {"enabled": False}
    assert TestClient(app).post("/api/telegram/webhook", json={}).status_code == 403
    # с токеном: /start <код> привязывает аккаунт, уведомление уходит в бота
    sent = []
    monkeypatch.setattr(notify, "TOKEN", "test-token")
    monkeypatch.setattr(notify, "WEBHOOK_SECRET", "s3cret")
    monkeypatch.setattr(notify, "_bot_name", "koshuna_test_bot")
    monkeypatch.setattr(notify, "send_tg", lambda chat_id, text, markup=None: sent.append((chat_id, text)))
    st = b.get("/api/telegram").json()
    assert st["enabled"] and not st["linked"] and st["link"].startswith("https://t.me/koshuna_test_bot?start=")
    code = st["link"].split("start=")[1]
    hdr = {"X-Telegram-Bot-Api-Secret-Token": "s3cret"}
    assert TestClient(app).post("/api/telegram/webhook", headers=hdr,
                                json={"message": {"chat": {"id": 777}, "text": f"/start {code}"}}).status_code == 200
    assert b.get("/api/telegram").json()["linked"]
    a.post(f"/api/chat?channel=party:{pid}", json={"body": "в субботу смотрим 2к"})
    assert any(chat == "777" and "Колокол" in text for chat, text in sent)
    TestClient(app).post("/api/telegram/webhook", headers=hdr, json={"message": {"chat": {"id": 777}, "text": "/stop"}})
    assert not b.get("/api/telegram").json()["linked"]


def test_roommate_feed():
    """Лента «Ищу соседей»: примеры есть сразу, один живой запрос на человека, ИИ прячет мошенников, пати прикрепляется."""
    a, b = register("Гульнара", "gulnara@test.kg"), register("Эрмек", "ermek@test.kg")
    items = a.get("/api/posts").json()["items"]
    assert items and all(x["author"]["is_demo"] for x in items)              # на пустой базе лента не пустая
    assert all(x["compatibility"] is not None for x in items)
    a.post("/api/posts", json={"body": "Ищу соседку рядом с КГМА, бюджет до 15 000"})
    pid = a.post("/api/posts", json={"body": "Ищу соседку рядом с КГМА, до 16 000, с февраля"}).json()["id"]
    mine = [x for x in a.get("/api/posts").json()["items"] if x["mine"]]
    assert [x["id"] for x in mine] == [pid]                                   # новый запрос заменил старый
    first = b.get("/api/posts").json()["items"][0]
    assert first["id"] == pid and not first["author"]["is_demo"]              # живые люди выше примеров
    scam = b.post("/api/posts", json={"body": "Сдаю комнату, переведите предоплату 5000 на карту, пишите в WhatsApp"}).json()
    assert scam["hidden"]
    assert scam["id"] not in {x["id"] for x in a.get("/api/posts").json()["items"]}   # другие скрытое не видят
    assert b.post("/api/posts", json={"body": "От имени пати, которой нет", "as_party": True}).status_code == 403
    b.post("/api/parties", json={"name": "Джал Crew", "size_max": 3, "is_open": True})
    b.post("/api/posts", json={"body": "В пати свободно два места, ищем тихих", "as_party": True})
    post = next(x for x in a.get("/api/posts").json()["items"] if x["author"]["id"] == b.uid)
    assert post["party"]["name"] == "Джал Crew" and post["party"]["size"] == 1
    assert b.delete(f"/api/posts/{pid}").status_code == 403
    assert a.delete(f"/api/posts/{pid}").status_code == 200


def test_party_gender_and_kick():
    """Пати «только девушки»: парня не зовут и не пускают; лидер может удалить участника, тот получает уведомление."""
    lead = register("Айым", "aiym@test.kg", gender="ж")
    girl = register("Бегимай", "begimai@test.kg", gender="ж")
    boy = register("Эмир", "emir@test.kg")
    assert boy.post("/api/parties", json={"name": "Девичья", "size_max": 3, "gender": "ж"}).status_code == 400
    pid = lead.post("/api/parties", json={"name": "Девичья", "size_max": 3, "gender": "ж"}).json()["id"]
    assert lead.get("/api/party").json()["party"]["gender"] == "ж"
    assert all(p["id"] != pid for p in boy.get("/api/parties").json()["items"])           # парню её не показывают
    assert any(p["id"] == pid for p in girl.get("/api/parties").json()["items"])
    assert boy.post(f"/api/parties/{pid}/request").status_code == 400
    assert lead.post("/api/party/invite", json={"user_id": boy.uid}).status_code == 400
    assert all(x["gender"] == "ж" for x in lead.get("/api/party/suggest").json()["items"])
    assert lead.post("/api/party/invite", json={"user_id": girl.uid}).json()["status"] == "invited"
    iid = next(x["id"] for x in girl.get("/api/party").json()["invites"])
    assert girl.post(f"/api/party-invites/{iid}/accept").status_code == 200
    body = {"name": "Девичья", "size_max": 3}
    assert lead.put("/api/parties/mine", json=body | {"gender": "м"}).status_code == 409    # в пати уже девушки
    assert lead.put("/api/parties/mine", json=body | {"gender": "any"}).status_code == 200  # «девушки и парни» — можно
    # удалить из пати может только лидер и только участника
    assert girl.post("/api/party/kick", json={"user_id": lead.uid}).status_code == 403
    assert lead.post("/api/party/kick", json={"user_id": boy.uid}).status_code == 404
    assert lead.post("/api/party/kick", json={"user_id": girl.uid}).status_code == 200
    assert girl.get("/api/party").json()["party"] is None
    assert any(n["kind"] == "party_kicked" for n in girl.get("/api/notifications").json()["items"])
    assert girl.post(f"/api/parties/{pid}/request").status_code == 200                   # может попроситься снова


def test_party_life_reviews_and_offers():
    """Статус пати, счётчик, ачивки, отзыв только после 14 дней вместе, хозяин предлагает квартиру, демо-профили отвечают."""
    from datetime import date, timedelta
    lead = register("Нурсултан", "nursultan@test.kg")
    mate = register("Ислам", "islam@test.kg")
    host = register("Хозяин", "host@test.kg", age=45)
    lead.post("/api/parties", json={"name": "Восток-5", "size_max": 2, "gender": "м"})
    assert lead.post("/api/party/invite", json={"user_id": mate.uid}).json()["status"] == "invited"
    iid = next(x["id"] for x in mate.get("/api/party").json()["invites"])
    mate.post(f"/api/party-invites/{iid}/accept")
    # отзыв до совместной жизни — нельзя
    assert mate.post(f"/api/users/{lead.uid}/review", json={"rating": 5}).status_code == 403
    # «ищем квартиру»: пати видна хозяину, он предлагает своё объявление
    assert mate.post("/api/party/stage", json={"stage": "home"}).status_code == 403          # статус меняет лидер
    assert lead.post("/api/party/stage", json={"stage": "home"}).status_code == 200
    looking = host.get("/api/parties/looking").json()["items"]
    pid = next(p["id"] for p in looking if p["name"] == "Восток-5")
    flat = dict(lat=42.8746, lon=74.6033, rooms=2, area=50, floor=3, total_floors=9, renovation="косметический",
                furnished=True, price=30000, description="Можно студентам", address="Восток-5, 12", max_people=2)
    lid = host.post("/api/listings", json=flat).json()["lid"]
    assert host.post(f"/api/parties/{pid}/offer", json={"lid": "s1"}).status_code == 403    # только своё объявление
    r = host.post(f"/api/parties/{pid}/offer", json={"lid": lid}).json()
    assert lid in {x["lid"] for x in lead.get("/api/party/homes").json()["options"]}      # квартира — в вариантах пати
    assert any(m["attachment"] and m["attachment"]["type"] == "listing"
               for m in lead.get(f"/api/chat?channel={r['channel']}").json()["items"])
    assert any(n["kind"] == "home_offer" for n in mate.get("/api/notifications").json()["items"])
    assert lid in next(p for p in host.get("/api/parties/looking").json()["items"] if p["id"] == pid)["offered"]
    # «живём вместе»: дата заезда не в будущем; счётчик и ачивки
    future = (date.today() + timedelta(days=3)).isoformat()
    assert lead.post("/api/party/stage", json={"stage": "living", "moved_in": future}).status_code == 422
    moved = (date.today() - timedelta(days=40)).isoformat()
    assert lead.post("/api/party/stage", json={"stage": "living", "moved_in": moved}).status_code == 200
    p = lead.get("/api/party").json()["party"]
    assert p["stage"] == "living" and p["days_together"] == 40
    assert {b["key"] for b in p["badges"] if b["earned"]} >= {"full", "home", "month"}
    living = host.get("/api/parties", params={"stage": "living"}).json()["items"]
    assert any(x["id"] == pid for x in living)
    # дата заезда задним числом не даёт права на отзыв: 14 дней считаем от дня отметки на сайте
    body = {"rating": 4, "tags": ["тихий", "платит вовремя", "выдуманный"], "body": "Жили спокойно"}
    assert mate.post(f"/api/users/{lead.uid}/review", json=body).status_code == 403
    st = mate.get(f"/api/users/{lead.uid}/story").json()
    assert not st["can_review"] and st["lived_with_me"] == 40 and st["review_opens"]
    lead.post("/api/party/stage", json={"stage": "living", "moved_in": (date.today() - timedelta(days=90)).isoformat()})
    assert not mate.get(f"/api/users/{lead.uid}/story").json()["can_review"]   # правка даты не помогает
    from server import db as D
    D.ex("UPDATE roommates SET marked = ? WHERE party_id = ?", ((date.today() - timedelta(days=15)).isoformat(), pid))
    # прошло 15 дней с отметки — отзыв можно, переписать можно, чужому (не жил вместе) — нельзя, теги только из списка
    assert mate.post(f"/api/users/{lead.uid}/review", json=body).status_code == 200
    assert mate.post(f"/api/users/{lead.uid}/review", json=body | {"rating": 5}).status_code == 200
    st = host.get(f"/api/users/{lead.uid}/story").json()
    assert st["reviews"]["count"] == 1 and st["reviews"]["avg"] == 5 and st["reviews"]["items"][0]["tags"] == ["тихий", "платит вовремя"]
    assert not st["can_review"] and host.post(f"/api/users/{lead.uid}/review", json={"rating": 1}).status_code == 403
    assert st["stays"][0]["days"] == 90 and st["stays"][0]["until"] is None
    assert any(n["kind"] == "review_new" for n in lead.get("/api/notifications").json()["items"])
    # ушёл из пати — соседство закрыто, но отзыв написать всё ещё можно (жили же)
    mate.post("/api/party/leave")
    assert mate.get(f"/api/users/{lead.uid}/story").json()["can_review"]
    assert lead.get(f"/api/users/{lead.uid}/story").json()["stays"][0]["until"] is not None


def test_demo_profiles_respond():
    """Демо-профили «живые»: в друзья — сразу, в личке отвечают один раз, в пати вступают сразу."""
    c = register("Жюри", "jury@test.kg")
    demo = next(u for u in c.get("/api/people").json()["items"] if u["is_demo"] and not u["party"])
    assert c.post("/api/friends", json={"user_id": demo["id"]}).json()["status"] == "accepted"
    ch = c.post("/api/dm", json={"user_id": demo["id"]}).json()["channel"]
    for text in ("Привет!", "Ещё раз привет"):
        assert c.post(f"/api/chat?channel={ch}", json={"body": text}).status_code == 200
    msgs = c.get(f"/api/chat?channel={ch}").json()["items"]
    assert sum("демо-профиль" in m["body"] for m in msgs) == 1          # автоответ один, без спама
    c.post("/api/parties", json={"name": "Жюри", "size_max": 3})
    assert c.post("/api/party/invite", json={"user_id": demo["id"]}).json()["status"] == "joined"


def test_ai_checked_on_real_data():
    """ИИ проверяется на настоящих объявлениях: цена — моделью или правилом (что точнее), посредники — на метках lalafo."""
    c = register("Проверка", "metrics@test.kg")
    m = c.get("/api/metrics").json()
    real = m["price"]["real"]
    assert real["n_real"] >= 30 and real["use_rule"] == (real["mae_rule_real"] < real["mae_model_real"])
    assert m["broker"]["real"]["n_broker"] > 0 and 0 <= m["broker"]["real"]["recall"] <= 1
    assert 0 <= m["party"]["good_ours"] <= 1 and "good_baseline" in m["party"]
    lst = c.get("/api/listings", params={"university": UNI, "budget": 200000, "radius": 50, "limit": 5}).json()["items"]
    assert lst and all(x["price_by_rule"] == real["use_rule"] for x in lst if x["source"] == "real")
    flat = dict(lat=42.8746, lon=74.6033, rooms=2, area=50, floor=3, total_floors=9, renovation="косметический",
                furnished=True, price=50000)
    r = c.post("/api/check", json=flat).json()
    assert r["price_by_rule"] == real["use_rule"] and r["fair_price"] > 0
