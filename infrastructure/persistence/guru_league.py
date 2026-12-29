"""Cross-salon competition. Mutations share the empire's BEGIN IMMEDIATE transaction."""
import json
import secrets

from games.guru import business
from infrastructure.persistence import guru_bazaar, guru_covens

DAY = 86400
OFFSET = 3 * 3600  # Moscow
NAMES = """SELECT m.owner, m.tag, m.active,
    coalesce(nullif(n.name,''), nullif(p.name,''), 'Мадам') AS name
    FROM league_members m LEFT JOIN salon_names n ON n.owner=m.owner
    LEFT JOIN salon_profiles p ON p.owner=m.owner"""


def schema(db):
    guru_bazaar.schema(db)
    guru_covens.schema(db)
    db.execute("""CREATE TABLE IF NOT EXISTS league_members (
        owner INTEGER PRIMARY KEY, tag TEXT UNIQUE NOT NULL, active INTEGER NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS league_moves (
        day INTEGER, owner INTEGER, move TEXT, district INTEGER, points INTEGER,
        target INTEGER, PRIMARY KEY(day, owner, move))""")
    db.execute("""CREATE TABLE IF NOT EXISTS league_offers (
        token TEXT PRIMARY KEY, buyer INTEGER, seller INTEGER, kind TEXT, asset INTEGER,
        grade INTEGER, dest INTEGER, price INTEGER, created INTEGER, status TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS league_inbox ON league_offers(seller, created)")
    db.execute("CREATE INDEX IF NOT EXISTS league_outbox ON league_offers(buyer, created)")


def save(db, owner, rev, city):
    db.execute("INSERT OR REPLACE INTO empires VALUES (?, ?, ?, ?, ?, ?, ?)",
               (owner, rev, json.dumps(city), city["earned"], city["spent"],
                city["worth"], sum(bool(level) for level in city["levels"])))


def member(db, owner):
    return db.execute(NAMES + " WHERE m.owner=? AND m.active=1", (owner,)).fetchone()


def calendar(now):
    day = (now + OFFSET) // DAY
    return day, day - (day + 3) % 7


def standings(db, week):
    # Equal scores go to the first player to finish scoring (SQLite insertion order).
    rows = db.execute(f"""WITH names AS ({NAMES}), points AS (
        SELECT district, owner, points, rowid AS seq FROM league_moves WHERE day>=?1 AND day<?2
        UNION ALL
        SELECT district, target, -2, 0 FROM league_moves WHERE day>=?1 AND day<?2 AND target IS NOT NULL
    )
    SELECT district, tag, name, sum(points) AS score, max(seq) AS last_move
    FROM points JOIN names USING(owner)
    GROUP BY district, owner HAVING sum(points)>0 ORDER BY score DESC, last_move""", (week, week+7))
    result = [[], [], []]
    for row in rows:
        group = result[row["district"]]
        group.append(dict(tag=row["tag"], name=row["name"], score=row["score"], place=len(group)+1))
    return result


def moves(db, owner, day):
    return [r[0] for r in db.execute("SELECT move FROM league_moves WHERE day=? AND owner=?", (day, owner))]


def gazette(db, week):
    rows = db.execute(f"""WITH names AS ({NAMES})
        SELECT a.name, a.tag, b.name AS rival, b.tag AS rival_tag, m.move, m.district, m.points
        FROM league_moves m JOIN names a ON a.owner=m.owner LEFT JOIN names b ON b.owner=m.target
        WHERE m.day>=? ORDER BY m.rowid DESC LIMIT 6""", (week,))
    return [dict(row) for row in rows]


def campaign(db, owner, city, cmd, me, day, week):
    d = business.index(cmd, "district", 3)
    move = cmd.get("move")
    used = moves(db, owner, day)
    if cmd.get("day") != day or move in used or len(used) >= 3:
        raise ValueError("Обновите лигу. Печать уже потрачена или наступил новый день.")
    if not any(city["levels"][2*d:2*d+2]):
        raise ValueError("Сначала откройте здесь заведение.")
    target = None
    if move == "parade":
        points = 7 if day % 3 == d else 5
    elif move == "vigil" and city["stock"] >= 10:
        city["stock"] -= 10
        points = 9
    elif move == "show":
        workers = [w for w in city["team"].values() if w["site"]//2 == d]
        if not workers:
            raise ValueError("Здесь нужен сотрудник.")
        points = 6 + max(w["skill"] for w in workers)
    elif move == "duel":
        top = standings(db, week)[d]
        if not top or top[0]["tag"] != cmd.get("target") or top[0]["tag"] == me["tag"]:
            raise ValueError("Лидер сменился. Обновите карту.")
        if top[0]["score"] < 2:
            raise ValueError("У лидера осталось меньше двух очков.")
        target = db.execute("SELECT owner FROM league_members WHERE tag=?", (top[0]["tag"],)).fetchone()[0]
        points = 7
    else:
        raise ValueError("Для бдения нужны 10 свечей или выберите другое действие.")
    db.execute("INSERT INTO league_moves VALUES (?,?,?,?,?,?)", (day, owner, move, d, points, target))
    guru_covens.record(db, owner, day, d, move, points)


def assets(city):
    for i, level in enumerate(city["levels"]):
        if not i or not level or sum(bool(x) for x in city["levels"]) < 2:
            continue
        if city["districts"][i//2]["owned"] or any(w["site"] == i for w in city["team"].values()):
            continue
        cost = business.SITES[i][2] + sum(business.UPGRADES[i][:level-1])
        yield dict(kind="site", asset=i, grade=level, price=cost*4//5)
    for key, w in city["team"].items():
        i = int(key)
        price = business.STAFF[i][2] + 500*w["skill"] + (500 if w["manager"] else 0)
        yield dict(kind="staff", asset=i, grade=w["skill"] + 4*int(w["manager"]), price=price)


def available(city, offer):
    if offer["kind"] == "site":
        return not city["levels"][offer["asset"]]
    dest = offer["dest"]
    return str(offer["asset"]) not in city["team"] and (
        sum(w["site"] == dest for w in city["team"].values()) < min(2, city["levels"][dest]))


def validate(seller, buyer, offer):
    match = next((a for a in assets(seller) if all(offer[k] == a[k] for k in ("kind", "asset", "grade", "price"))), None)
    if not match or not available(buyer, offer):
        raise ValueError("Условия изменились. Проверьте владельца, уровень и свободные места.")


def propose(db, owner, city, cmd, balance, now):
    row = db.execute("""SELECT m.owner, e.city FROM league_members m JOIN empires e USING(owner)
                        WHERE m.tag=? AND m.active=1 AND m.owner<>?""", (cmd.get("tag"), owner)).fetchone()
    if not row:
        raise ValueError("Владелец недоступен.")
    seller = row["owner"]
    kind = cmd.get("kind")
    asset = business.index(cmd, "asset", 6 if kind == "site" else 12)
    dest = business.index(cmd, "dest", 6) if kind == "staff" else None
    validate(json.loads(row["city"]), city, dict(kind=kind, asset=asset, grade=cmd.get("grade"),
                                                 price=cmd.get("price"), dest=dest))
    if balance < cmd["price"]:
        raise ValueError("Не хватает денег в кассе.")
    sent = db.execute("SELECT seller, kind, asset FROM league_offers WHERE buyer=? AND created>?",
                      (owner, now-DAY)).fetchall()
    if len(sent) >= 10 or any(tuple(r) == (seller, kind, asset) for r in sent):
        raise ValueError("До 10 предложений за сутки. Повторить одно и то же можно через 24 часа.")
    db.execute("INSERT INTO league_offers VALUES (?,?,?,?,?,?,?,?,?,'open')",
               (secrets.token_hex(12), owner, seller, kind, asset, cmd["grade"], dest, cmd["price"], now))


def deal(db, owner, seller, cmd, now, wallet):
    offer = db.execute("""SELECT * FROM league_offers WHERE token=? AND status='open'
                          AND created>? AND (buyer=? OR seller=?)""",
                       (cmd.get("token"), now-DAY, owner, owner)).fetchone()
    if not offer:
        raise ValueError("Срок истёк или сделка уже закрыта.")
    buyer_id = offer["buyer"]
    if cmd["action"] == "cancel":
        status = "cancelled" if buyer_id == owner else "declined"
        db.execute("UPDATE league_offers SET status=? WHERE token=?", (status, offer["token"]))
        return
    if owner != offer["seller"] or not member(db, buyer_id):
        raise ValueError("Принять предложение может только владелец.")
    row = db.execute("SELECT rev, city FROM empires WHERE owner=?", (buyer_id,)).fetchone()
    buyer = json.loads(row["city"])
    report = business.advance(buyer, now)
    validate(seller, buyer, offer)
    price, i = offer["price"], offer["asset"]
    if wallet(buyer_id) + (report["profit"] if report else 0) < price:
        raise ValueError("У покупателя больше нет нужной суммы.")
    if offer["kind"] == "site":
        level = seller["levels"][i]
        value = business.SITES[i][2] + sum(business.UPGRADES[i][:level-1])
        buyer["levels"][i], seller["levels"][i] = level, 0
        if not any(seller["levels"][2*(i//2):2*(i//2)+2]):
            seller["districts"][i//2].update(share=0, ads=0)
    else:
        worker = seller["team"].pop(str(i))
        worker["site"] = offer["dest"]
        buyer["team"][str(i)] = worker
        # Older saves did not track tuition. Use the minimum cost of completed courses.
        value = business.STAFF[i][2] + worker.get("tuitionPaid", 250*worker["skill"]*(worker["skill"]+1))
    buyer["spent"] += price
    seller["earned"] += price - (price+19)//20
    buyer["worth"] += value
    seller["worth"] -= value
    save(db, buyer_id, row["rev"]+1, buyer)
    db.execute("""UPDATE league_offers SET status=CASE WHEN token=? THEN 'sold' ELSE 'withdrawn' END
                  WHERE seller=? AND kind=? AND asset=? AND status='open' AND created>?""",
               (offer["token"], owner, offer["kind"], i, now-DAY))


def act(db, owner, city, cmd, balance, now, wallet):
    action = cmd["action"]
    day, week = calendar(now)
    me = member(db, owner)
    if action == "join" and not me and any(city["levels"]):
        db.execute("""INSERT INTO league_members VALUES (?,?,1)
                      ON CONFLICT(owner) DO UPDATE SET active=1""", (owner, secrets.token_hex(6)))
    elif not me:
        raise ValueError("Откройте заведение и вступите в лигу.")
    elif action == "leave":
        guru_covens.leave(db, owner)
        guru_bazaar.withdraw_all(db, owner, city, now)
        db.execute("UPDATE league_members SET active=0 WHERE owner=?", (owner,))
        db.execute("""UPDATE league_offers SET status='withdrawn'
                      WHERE status='open' AND (buyer=? OR seller=?)""", (owner, owner))
    elif isinstance(action, str) and action.startswith("coven_"):
        guru_covens.act(db, owner, city, cmd, balance, day, week)
    elif isinstance(action, str) and action.startswith("bazaar_"):
        guru_bazaar.act(db, owner, city, cmd, balance, now, save)
    elif action == "campaign":
        campaign(db, owner, city, cmd, me, day, week)
    elif action == "offer":
        propose(db, owner, city, cmd, balance, now)
    elif action in ("accept", "cancel"):
        deal(db, owner, city, cmd, now, wallet)
    elif action == "claim":
        crowns = sum(bool(group and group[0]["tag"] == me["tag"]) for group in standings(db, week-7))
        if not crowns or city.get("lastCrown") == week:
            raise ValueError("Награда недоступна.")
        city["boost"] += 8*crowns
        city["lastCrown"] = week
    else:
        raise ValueError("Действие лиги недоступно.")


def view(db, owner, now, cmd, city):
    me = member(db, owner)
    if not me:
        return {"joined": False}
    day, week = calendar(now)
    tag = me["tag"]
    ranks = standings(db, week)
    previous = standings(db, week-7)
    crowns = [g[0]["tag"] if g else None for g in previous]
    page = business.index(cmd, "page", 100000) if "page" in cmd else 0
    rivals = []
    for row in db.execute(f"""WITH names AS ({NAMES})
            SELECT names.*, e.city FROM names JOIN empires e USING(owner)
            WHERE active=1 AND owner<>? ORDER BY tag LIMIT 9 OFFSET ?""", (owner, page*8)):
        rivals.append(dict(tag=row["tag"], name=row["name"], assets=list(assets(json.loads(row["city"])))))
    offers = []
    for row in db.execute(f"""WITH names AS ({NAMES})
            SELECT o.*, n.tag, n.name FROM league_offers o JOIN names n
            ON n.owner=CASE WHEN buyer=?1 THEN seller ELSE buyer END
            WHERE (buyer=?1 OR seller=?1) AND created>?2
            ORDER BY status='open' AND created>?3 DESC, created DESC LIMIT 50""", (owner, now-2*DAY, now-DAY)):
        offer = {k: row[k] for k in ("token", "kind", "asset", "grade", "price", "dest", "status", "name", "tag")}
        left = row["created"] + DAY - now
        if offer["status"] == "open" and left <= 0:
            offer["status"] = "expired"
        offers.append(dict(**offer, incoming=row["seller"] == owner, left=left))
    extra = {}
    if cmd.get("section") == "covens":
        extra["covens"] = guru_covens.view(db, owner, day, week, NAMES, city)
    if cmd.get("section") == "bazaar":
        extra["bazaar"] = guru_bazaar.view(db, owner, now, NAMES)
    return dict(joined=True, name=me["name"], tag=tag, day=day, until=(week+7)*DAY-OFFSET-now, **extra,
                news=gazette(db, week),
                used=moves(db, owner, day), rivals=rivals[:8], more=len(rivals)>8, page=page, offers=offers,
                crowns=crowns.count(tag), champions=[g[0] if g else None for g in previous],
                ranks=[[r for r in group if r["place"] <= 5 or r["tag"] == tag] for group in ranks])
