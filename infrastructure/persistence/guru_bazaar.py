"""Fixed-price lots, held off the seller's shelf until sold or reclaimed."""
import json
import secrets

from games.guru import business

GOODS = {"stock": ("Свечи", 80, 200), "amulet": ("Амулеты", 40, 1200), "deck": ("Колоды", 20, 5000)}
RECIPES = {"amulet": ("stock", 4, 60), "deck": ("amulet", 2, 120)}
TTL = 86400
MAX_LOTS = 4


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS bazaar_lots (
        token TEXT PRIMARY KEY, seller INTEGER, item TEXT, qty INTEGER, price INTEGER,
        created INTEGER, buyer INTEGER, finished INTEGER)""")
    db.execute("CREATE INDEX IF NOT EXISTS bazaar_available ON bazaar_lots(finished, created)")
    db.execute("CREATE INDEX IF NOT EXISTS bazaar_seller ON bazaar_lots(seller, finished)")
    db.execute("CREATE INDEX IF NOT EXISTS bazaar_buyer ON bazaar_lots(buyer, finished)")


def space(city, item):
    return GOODS[item][1] - city.get(item, 0) - city.get("listed", {}).get(item, 0)


def fee(total):
    return (total+19)//20


def release(city, lot, refund):
    item, qty = lot["item"], lot["qty"]
    city["listed"][item] -= qty
    if refund:
        city[item] += qty


def withdraw_all(db, owner, city, now):
    for lot in db.execute("SELECT * FROM bazaar_lots WHERE seller=? AND finished IS NULL", (owner,)):
        release(city, lot, True)
    db.execute("UPDATE bazaar_lots SET finished=? WHERE seller=? AND finished IS NULL", (now, owner))


def post(db, owner, city, cmd, now):
    item, qty, price = cmd.get("item"), cmd.get("qty"), cmd.get("price")
    if item not in GOODS or type(qty) is not int or not 1 <= qty <= city.get(item, 0):
        raise ValueError("Проверьте количество товара.")
    if type(price) is not int or not 1 <= price <= GOODS[item][2] or price*qty < 2:
        raise ValueError("Проверьте цену. Лот должен стоить хотя бы 2 ₽.")
    n = db.execute("SELECT count(*) FROM bazaar_lots WHERE seller=? AND finished IS NULL", (owner,)).fetchone()[0]
    if n >= MAX_LOTS:
        raise ValueError("Снимите один из четырёх лотов или заберите просроченный.")
    city[item] -= qty
    reserved = city.setdefault("listed", {})
    reserved[item] = reserved.get(item, 0) + qty
    db.execute("INSERT INTO bazaar_lots VALUES(?,?,?,?,?,?,NULL,NULL)",
               (secrets.token_hex(12), owner, item, qty, price, now))


def act(db, owner, city, cmd, balance, now, save):
    action = cmd["action"]
    if action == "bazaar_post":
        return post(db, owner, city, cmd, now)
    if action == "bazaar_keep":
        keep = cmd.get("keep")
        if type(keep) is not int or keep not in (0, 10, 20, 40):
            raise ValueError("Выберите запас свечей.")
        city["keep"] = keep
    elif action == "bazaar_craft":
        item = cmd.get("item")
        if item not in RECIPES:
            raise ValueError("Нет такого рецепта.")
        source, count, cost = RECIPES[item]
        if city.get(source, 0) < count or balance < cost or space(city, item) < 1:
            raise ValueError("Не хватает материалов, денег или места на складе.")
        city[source] -= count
        city[item] = city.get(item, 0) + 1
        city["spent"] += cost
    elif action == "bazaar_read":
        if not city.get("deck"):
            raise ValueError("Нужна колода.")
        city["deck"] -= 1
        city["boost"] += 4
    elif action in ("bazaar_buy", "bazaar_cancel"):
        lot = db.execute("SELECT * FROM bazaar_lots WHERE token=? AND finished IS NULL", (cmd.get("token"),)).fetchone()
        if not lot:
            raise ValueError("Лот уже закрыт.")
        if action == "bazaar_cancel":
            if lot["seller"] != owner:
                raise ValueError("Снять товар может только продавец.")
            release(city, lot, True)
            db.execute("UPDATE bazaar_lots SET finished=? WHERE token=?", (now, lot["token"]))
            return
        if lot["seller"] == owner or now >= lot["created"] + TTL:
            raise ValueError("Собственный или просроченный лот купить нельзя.")
        item, qty = lot["item"], lot["qty"]
        total = qty*lot["price"]
        if balance < total or space(city, item) < qty:
            raise ValueError("Не хватает денег или места на складе.")
        row = db.execute("SELECT rev,city FROM empires WHERE owner=?", (lot["seller"],)).fetchone()
        seller = json.loads(row["city"])
        business.advance(seller, now)
        release(seller, lot, False)
        seller["earned"] += total - fee(total)
        save(db, lot["seller"], row["rev"]+1, seller)
        city[item] = city.get(item, 0) + qty
        city["spent"] += total
        db.execute("UPDATE bazaar_lots SET buyer=?,finished=? WHERE token=?", (owner, now, lot["token"]))
    else:
        raise ValueError("Неизвестное действие рынка.")


def view(db, owner, now, names):
    rows = db.execute(f"""WITH names AS ({names})
        SELECT l.*, n.name,n.tag FROM bazaar_lots l JOIN names n ON l.seller=n.owner
        WHERE l.finished IS NULL AND (l.seller=? OR l.created>?)
        ORDER BY l.price,l.created""", (owner, now-TTL))
    lots = []
    for r in rows:
        total = r["qty"] * r["price"]
        lots.append(dict(token=r["token"], name=r["name"], tag=r["tag"], mine=r["seller"] == owner,
                         item=r["item"], qty=r["qty"], price=r["price"], total=total,
                         net=total-fee(total), left=max(0, r["created"]+TTL-now)))
    history = []
    for r in db.execute(f"""WITH names AS ({names}) SELECT l.*,n.name,n.tag FROM bazaar_lots l JOIN names n
            ON n.owner=CASE WHEN seller=?1 THEN buyer ELSE seller END WHERE buyer IS NOT NULL AND
            (buyer=?1 OR seller=?1) ORDER BY finished DESC,l.rowid DESC LIMIT 10""", (owner,)):
        total = r["qty"]*r["price"]
        history.append(dict(name=r["name"], tag=r["tag"], item=r["item"], qty=r["qty"],
                            amount=total-fee(total) if r["seller"] == owner else -total))
    return dict(lots=lots, goods=GOODS, recipes=RECIPES, history=history, limit=MAX_LOTS)
