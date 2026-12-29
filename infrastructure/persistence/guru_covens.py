"""Coven membership, treasury and weekly district contests inside the league transaction."""
import secrets
import unicodedata

from games.guru import business

LIMIT = 6
SIGILS = ("crescent", "moth", "feather", "portal", "hourglass", "serpent")
BEACON = 1000


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS guru_covens (
        id TEXT PRIMARY KEY, name TEXT, sigil TEXT, invite TEXT UNIQUE, funds INTEGER DEFAULT 0,
        lit INTEGER, focus INTEGER, closed INTEGER DEFAULT 0)""")
    db.execute("""CREATE TABLE IF NOT EXISTS coven_members (
        owner INTEGER PRIMARY KEY, guild TEXT, joined INTEGER, donated INTEGER DEFAULT 0)""")
    db.execute("CREATE INDEX IF NOT EXISTS coven_roster ON coven_members(guild, joined)")
    db.execute("""CREATE TABLE IF NOT EXISTS coven_points (
        day INTEGER, owner INTEGER, guild TEXT, district INTEGER, source TEXT, points INTEGER,
        PRIMARY KEY(day, owner, source))""")
    db.execute("CREATE INDEX IF NOT EXISTS coven_results ON coven_points(guild, day)")


def membership(db, owner):
    return db.execute("""SELECT g.* FROM guru_covens g JOIN coven_members m ON m.guild=g.id
                         WHERE m.owner=?""", (owner,)).fetchone()


def captain(db, guild):
    row = db.execute("SELECT owner FROM coven_members WHERE guild=? ORDER BY joined, owner LIMIT 1",
                     (guild,)).fetchone()
    return row[0] if row else None


def leave(db, owner):
    group = membership(db, owner)
    if group:
        db.execute("DELETE FROM coven_members WHERE owner=?", (owner,))
        if captain(db, group["id"]) is None:
            db.execute("UPDATE guru_covens SET closed=1 WHERE id=?", (group["id"],))


def affiliation(db, owner, week):
    row = db.execute("SELECT guild FROM coven_points WHERE day>=? AND owner=? LIMIT 1", (week, owner)).fetchone()
    return row[0] if row else None


def reserved(db, guild, week):
    # Scorers retain their seats for the season, even if they leave.
    return {r[0] for r in db.execute("""SELECT owner FROM coven_members WHERE guild=?
        UNION SELECT owner FROM coven_points WHERE guild=? AND day>=?""", (guild, guild, week))}


def enlist(db, owner, cmd, week):
    if membership(db, owner):
        raise ValueError("Вы уже в ковене.")
    bound = affiliation(db, owner, week)
    if cmd["action"] == "coven_create":
        if bound:
            raise ValueError("До понедельника можно вернуться только в свой ковен.")
        raw = cmd.get("name")
        name = " ".join(raw.split()) if isinstance(raw, str) else ""
        if not 3 <= len(name) <= 28 or not name.isprintable():
            raise ValueError("Название должно содержать от 3 до 28 печатных знаков.")
        name = unicodedata.normalize("NFC", name)
        sigil = cmd.get("sigil")
        if sigil not in SIGILS:
            raise ValueError("Выберите герб.")
        if any(r[0].casefold() == name.casefold() for r in db.execute("SELECT name FROM guru_covens WHERE closed=0")):
            raise ValueError("Это имя уже занято.")
        guild = secrets.token_hex(8)
        invite = secrets.token_hex(10) if cmd.get("private") is True else None
        db.execute("INSERT INTO guru_covens(id,name,sigil,invite) VALUES(?,?,?,?)", (guild, name, sigil, invite))
    else:
        row = db.execute("""SELECT id FROM guru_covens WHERE closed=0 AND
                         (((invite IS NULL OR id=?) AND id=?) OR invite=?)""",
                         (bound, cmd.get("guild"), cmd.get("code"))).fetchone()
        if not row:
            raise ValueError("Проверьте код приглашения или выберите открытый ковен.")
        guild = row[0]
        if bound and guild != bound:
            raise ValueError("Очки уже записаны. Сменить ковен можно в понедельник.")
        if len(reserved(db, guild, week) | {owner}) > LIMIT:
            raise ValueError("Все места заняты.")
    db.execute("INSERT INTO coven_members(owner,guild,joined) VALUES(?,?,(SELECT coalesce(max(joined),0)+1 FROM coven_members))",
               (owner, guild))


def record(db, owner, day, district, source, points):
    group = membership(db, owner)
    if group:
        if group["lit"] == day and group["focus"] == district:
            points += 2
        db.execute("INSERT INTO coven_points VALUES(?,?,?,?,?,?)",
                   (day, owner, group["id"], district, source, points))


def board(db, week):
    ranks = [[], [], []]
    for row in db.execute("""SELECT p.guild, g.name, g.sigil, p.district, sum(p.points) AS score,
                            count(DISTINCT p.owner) AS players
                            FROM coven_points p JOIN guru_covens g ON g.id=p.guild
                            WHERE p.day>=? AND p.day<? GROUP BY p.guild,p.district
                            ORDER BY score DESC, max(p.rowid)""", (week, week+7)):
        group = ranks[row["district"]]
        group.append(dict(row, place=len(group)+1))
    return ranks


def rewards(db, owner, last):
    entries = {tuple(row) for row in db.execute(
        "SELECT guild, district FROM coven_points WHERE owner=? AND day>=? AND day<?", (owner, last, last+7))}
    return sum(bool(group and group[0]["players"] >= 2 and (group[0]["guild"], d) in entries)
               for d, group in enumerate(board(db, last)))


def act(db, owner, city, cmd, balance, day, week):
    action = cmd["action"]
    if action in ("coven_create", "coven_join"):
        return enlist(db, owner, cmd, week)
    if action == "coven_claim":
        wins = rewards(db, owner, week-7)
        if not wins or city.get("covenClaim") == week:
            raise ValueError("Награда недоступна.")
        city["boost"] += wins*12
        city["covenClaim"] = week
        return
    group = membership(db, owner)
    if not group or cmd.get("guild") != group["id"]:
        raise ValueError("Обновите состав ковена.")
    guild = group["id"]
    if action == "coven_leave":
        return leave(db, owner)
    if cmd.get("day") != day:
        raise ValueError("Новый день. Обновите ковен.")
    if action == "coven_fund":
        amount = cmd.get("amount")
        if type(amount) is not int or amount not in (250, 500, 1000) or balance < amount:
            raise ValueError("Проверьте сумму и кассу.")
        city["spent"] += amount
        db.execute("UPDATE guru_covens SET funds=funds+? WHERE id=?", (amount, guild))
        db.execute("UPDATE coven_members SET donated=donated+? WHERE owner=?", (amount, owner))
    elif action == "coven_light":
        d = business.index(cmd, "district", 3)
        if captain(db, guild) != owner or group["lit"] == day or group["funds"] < BEACON:
            raise ValueError("Маяк зажигает глава один раз в день за 1 000 ₽ из казны.")
        db.execute("UPDATE guru_covens SET funds=funds-?, lit=?, focus=? WHERE id=?", (BEACON, day, d, guild))
    elif action == "coven_rite":
        d = business.index(cmd, "district", 3)
        if not any(city["levels"][2*d:2*d+2]) or city.get("amulet", 0) < 1:
            raise ValueError("Нужны амулет и заведение в этом районе.")
        rows = db.execute("""SELECT owner,district FROM coven_points WHERE guild=? AND day=? AND source='rite'""",
                          (guild, day)).fetchall()
        participants = sum(r["district"] == d for r in rows)
        if any(r["owner"] == owner for r in rows) or participants >= 2:
            raise ValueError("Обряд уже завершён или вы сегодня участвовали.")
        city["amulet"] -= 1
        record(db, owner, day, d, "rite", 12 if participants else 3)
    else:
        raise ValueError("Нет такого действия ковена.")


def view(db, owner, day, week, names, city):
    group = membership(db, owner)
    guild = group["id"] if group else None
    data = dict(sigils=SIGILS, limit=LIMIT, beacon=BEACON,
                prize=0 if city.get("covenClaim") == week else rewards(db, owner, week-7),
                ranks=[[r for r in group_rows if r["place"] <= 3 or r["guild"] == guild]
                       for group_rows in board(db, week)])
    if not group:
        bound = affiliation(db, owner, week)
        public = db.execute("""SELECT id,name,sigil FROM guru_covens WHERE closed=0
                            AND ((? IS NULL AND invite IS NULL) OR id=?) ORDER BY rowid DESC""", (bound, bound))
        data.update(bound=bool(bound), public=[dict(row, size=len(reserved(db, row["id"], week))) for row in public])
        return data
    members = []
    for r in db.execute(f"""WITH names AS ({names})
        SELECT m.owner,n.name,n.tag,m.donated,coalesce(sum(p.points),0) AS score
        FROM coven_members m JOIN names n ON m.owner=n.owner
        LEFT JOIN coven_points p ON p.guild=m.guild AND p.owner=m.owner AND p.day>=?
        WHERE m.guild=? GROUP BY m.owner ORDER BY m.joined""", (week, guild)):
        members.append(dict(name=r["name"], tag=r["tag"], donated=r["donated"], score=r["score"], me=r["owner"] == owner))
    rites = [[], [], []]
    for r in db.execute(f"""WITH names AS ({names}) SELECT n.name,n.tag,p.district,p.owner FROM coven_points p
        JOIN names n ON n.owner=p.owner WHERE guild=? AND day=? AND source='rite' ORDER BY p.rowid""", (guild, day)):
        rites[r["district"]].append(dict(name=r["name"], tag=r["tag"], me=r["owner"] == owner))
    data.update(id=guild, name=group["name"], sigil=group["sigil"], code=group["invite"], funds=group["funds"],
                focus=group["focus"] if group["lit"] == day else None, members=members, rites=rites,
                size=len(reserved(db, guild, week)))
    return data
