"""Сквозные тесты основных сценариев koshuna (запуск: pytest -q)."""
import os
import tempfile
from datetime import datetime, timedelta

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
    ok = a.post("/api/chat?channel=global", json={"body": "Кто идёт на футбол в субботу?"}).json()
    assert ok["flag"] is None
    bad = a.post("/api/chat?channel=global", json={"body": "Пишите в ватсап 0555 123 456, есть квартиры"}).json()
    assert bad["flag"] == "offplatform" and bad["hidden"]
    scam = a.post("/api/chat?channel=global", json={"body": "Срочно сдаю, нужна предоплата, без просмотра"}).json()
    assert scam["flag"] == "scam"
    assert a.post("/api/chat?channel=uni:КНУ им. Ж. Баласагына", json={"body": "hi"}).status_code == 403
    queue = n.get("/api/mod/queue").json()["items"]
    assert any(m["id"] == bad["id"] for m in queue)
    assert a.get("/api/mod/queue").status_code == 403
    assert n.delete(f"/api/messages/{bad['id']}").status_code == 200
    assert n.post(f"/api/mod/users/{a.uid}/verify").status_code == 200
    assert a.get("/api/me").json()["user"]["verified"] == 1


def test_antiflood(users):
    s = users["asel"]
    codes = [s.post("/api/chat?channel=global", json={"body": f"сообщение номер {i}"}).status_code for i in range(8)]
    assert 429 in codes


def test_events(users):
    n, s = users["nazar"], users["asel"]
    when = (datetime.now() + timedelta(days=2)).isoformat(timespec="minutes")
    r = n.post("/api/events", json={"scope": "uni", "title": "Футбол после пар", "starts_at": when,
                                    "place": "Стадион", "capacity": 2, "category": "футбол"})
    assert r.status_code == 200
    eid = r.json()["id"]
    e = next(x for x in s.get("/api/events?scope=uni").json()["items"] if x["id"] == eid)
    assert e["recommended"] and len(e["going"]) == 1
    assert s.post(f"/api/events/{eid}/go").json()["going"] is True
    assert users["aibek"].post(f"/api/events/{eid}/go").status_code == 409  # мест нет
    assert len(s.get("/api/events?scope=global").json()["items"]) > 0  # демо-ивенты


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
