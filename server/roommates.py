"""Кто с кем жил под одной крышей — основа для отзывов и ачивок.

Пати переходит в статус «Живём вместе» → для каждой пары участников появляется запись (since = дата заезда).
Человек вступает в живущую пати → записи с остальными (since = сегодня). Уходит или его удаляют → запись
закрывается (until = сегодня). Отзыв о соседе можно оставить, только если вы прожили вместе MIN_DAYS дней.

Защита от накрутки: дату заезда вводит лидер и может поставить её задним числом. Поэтому для права на отзыв
дни считаем не от даты заезда, а от дня, когда соседство отметили на сайте (marked). Счётчик «живём вместе
N дней» и история соседства по-прежнему показывают дату заезда. У записей без marked (демо-история) — since.
"""
from datetime import date

from server import db
from server.state import party_member_ids

MIN_DAYS = 14


def today() -> str:
    return date.today().isoformat()


def days_between(since: str, until: str | None) -> int:
    return max(0, (date.fromisoformat((until or today())[:10]) - date.fromisoformat(since[:10])).days)


def _open(a: int, b: int, pid: int, name: str, since: str, marked: str | None = None):
    if db.q("SELECT 1 FROM roommates WHERE user_id = ? AND mate_id = ? AND party_id = ? AND until IS NULL",
            (a, b, pid), one=True):
        return
    db.ex("INSERT INTO roommates (user_id, mate_id, party_id, party_name, since, marked) VALUES (?, ?, ?, ?, ?, ?)",
          (a, b, pid, name, since, marked or today()))


def start_living(p: dict, since: str):
    """Пати заехала: все пары участников теперь соседи с даты заезда."""
    # дату заезда могли поправить: записи пересоздаём, но день отметки сохраняем — иначе правкой даты
    # нельзя было бы ни «накрутить» дни, ни случайно обнулить честно прожитые
    old = {(r["user_id"], r["mate_id"]): r["marked"] for r in
           db.q("SELECT user_id, mate_id, marked FROM roommates WHERE party_id = ? AND until IS NULL", (p["id"],))}
    db.ex("DELETE FROM roommates WHERE party_id = ? AND until IS NULL", (p["id"],))
    ids = party_member_ids(p["id"])
    for a in ids:
        for b in ids:
            if a != b:
                _open(a, b, p["id"], p["name"], since, old.get((a, b)))


def stop_living(pid: int):
    db.ex("UPDATE roommates SET until = ? WHERE party_id = ? AND until IS NULL", (today(), pid))


def joined(pid: int, uid: int):
    p = db.q("SELECT * FROM parties WHERE id = ?", (pid,), one=True)
    if not p or p.get("stage") != "living":
        return
    for m in party_member_ids(pid):
        if m != uid:
            _open(uid, m, pid, p["name"], today())
            _open(m, uid, pid, p["name"], today())


def left(pid: int, uid: int):
    db.ex("UPDATE roommates SET until = ? WHERE party_id = ? AND until IS NULL AND (user_id = ? OR mate_id = ?)",
          (today(), pid, uid, uid))


def lived_together(a: int, b: int) -> int:
    """Сколько дней a и b прожили вместе (по всем квартирам)."""
    return sum(days_between(r["since"], r["until"])
               for r in db.q("SELECT since, until FROM roommates WHERE user_id = ? AND mate_id = ?", (a, b)))


def review_days(a: int, b: int) -> int:
    """Сколько дней совместной жизни засчитывается для отзыва: от max(дата заезда, день отметки на сайте)."""
    return sum(days_between(max(r["since"][:10], (r["marked"] or r["since"])[:10]), r["until"])
               for r in db.q("SELECT since, until, marked FROM roommates WHERE user_id = ? AND mate_id = ?", (a, b)))


def review_opens(a: int, b: int) -> str | None:
    """Когда откроется отзыв, если дней пока мало (для подсказки на сайте)."""
    from datetime import timedelta
    left_days = MIN_DAYS - review_days(a, b)
    if left_days <= 0:
        return None
    if not db.q("SELECT 1 FROM roommates WHERE user_id = ? AND mate_id = ? AND until IS NULL", (a, b), one=True):
        return None  # уже не живут вместе — дни больше не прибавятся
    return (date.today() + timedelta(days=left_days)).isoformat()


def party_reviews_open(pid: int) -> bool:
    """Открыты ли отзывы в живущей пати: прошло ли MIN_DAYS со дня отметки на сайте (не с даты заезда)."""
    r = db.q("SELECT MIN(since) AS since, MIN(marked) AS marked FROM roommates WHERE party_id = ? AND until IS NULL",
             (pid,), one=True)
    if not r or not r["since"]:
        return False
    return days_between(max(r["since"][:10], (r["marked"] or r["since"])[:10]), None) >= MIN_DAYS


def stays(uid: int) -> list[dict]:
    """История соседства человека: где, с какого по какое число, со сколькими людьми."""
    rows = db.q("SELECT party_id, party_name, MIN(since) AS since, MAX(until) AS until, COUNT(DISTINCT mate_id) AS mates, "
                "SUM(CASE WHEN until IS NULL THEN 1 ELSE 0 END) AS now "
                "FROM roommates WHERE user_id = ? GROUP BY party_id, party_name ORDER BY MIN(since) DESC", (uid,))
    for r in rows:
        if r.pop("now"):          # кто-то из соседей ещё живёт с человеком — значит, живут до сих пор
            r["until"] = None
        r["days"] = days_between(r["since"], r["until"])
    return rows
