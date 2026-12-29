from concurrent.futures import ThreadPoolExecutor

import pytest

from games.guru import business
from infrastructure.persistence import guru_miniapp as persistence
from infrastructure.persistence.guru_league import DAY, OFFSET


@pytest.fixture
def salons(tmp_path, monkeypatch):
    now = [20003 * DAY - OFFSET]
    monkeypatch.setattr(persistence, "time", type("Clock", (), {"time": lambda: now[0]}))
    db = persistence.GuruVisits(tmp_path / "clubs.db")

    def ask(owner, action=None, section="covens", op="league", **fields):
        cmd = {"op": op, "section": section}
        if action:
            cmd.update(action=action, cityRev=db.request(owner, {"op": "empire"})["cityRev"])
        return db.request(owner, {**cmd, **fields})

    def wait(seconds):
        now[0] += seconds

    for owner in (1, 2, 3):
        db.credit_chat("start", owner, "Участник " + str(owner), 50000)
        for site in (0, 1, 2):
            ask(owner, "build", op="empire", site=site, level=0)
        ask(owner, "join")
        ask(owner, "bazaar_keep", keep=40)
    wait(8 * business.SHIFT)
    return db, ask, wait


def test_coven_contributions_privacy_and_prizes(salons):
    db, ask, wait = salons
    league = ask(1, "coven_create", sigil="moth", name="Коты", private=True)["league"]
    day = league["day"]
    coven = league["covens"]
    gid = coven["id"]
    assert coven["code"] and not ask(2)["league"]["covens"]["public"]
    with pytest.raises(ValueError):
        ask(2, "coven_join", guild=gid)
    ask(2, "coven_join", code=coven["code"])
    with pytest.raises(ValueError):
        ask(2, "coven_create", name="Второй", sigil="portal")
    balance = db.wallet(2)["balance"]
    ask(2, "coven_fund", day=day, guild=gid, amount=1000)
    assert db.wallet(2)["balance"] == balance - 1000
    with pytest.raises(ValueError):
        ask(2, "coven_light", guild=gid, day=day, district=0)
    ask(1, "coven_light", guild=gid, day=day, district=0)
    with pytest.raises(ValueError):
        ask(1, "coven_light", guild=gid, day=day, district=1)
    first = ask(1, "campaign", day=day, district=0, move="parade")["league"]
    personal = first["ranks"][0][0]["score"]
    assert first["covens"]["ranks"][0][0]["score"] == personal + 2
    for owner in (1, 2):
        ask(owner, "bazaar_craft", item="amulet")
        ask(owner, "coven_rite", guild=gid, day=day, district=0)
        ask(owner, "bazaar_craft", item="amulet")
        with pytest.raises(ValueError):
            ask(owner, "coven_rite", guild=gid, day=day, district=1)
    rank = ask(2)["league"]["covens"]["ranks"][0][0]
    assert rank["score"] == personal + 2 + 19 and rank["players"] == 2
    assert coven["code"] not in str(ask(3)["league"])
    ask(1, "coven_leave", guild=gid)
    assert ask(2)["league"]["covens"]["members"][0]["me"]
    with pytest.raises(ValueError):
        ask(1, "coven_create", name="Альты", sigil="moth")
    wait(7*DAY)
    assert ask(2, "coven_claim")["city"]["boost"] == 12
    with pytest.raises(ValueError):
        ask(2, "coven_claim")
    with pytest.raises(ValueError):
        ask(3, "coven_claim")
    assert ask(1, "coven_claim")["city"]["boost"] == 12
    assert not ask(2)["league"]["covens"]["ranks"][0]


def test_bazaar_sale_is_atomic_and_pays_once(salons):
    db, ask, _ = salons
    for item in ["amulet", "amulet", "deck"]:
        ask(1, "bazaar_craft", item=item)
    a = ask(1, "bazaar_post", "bazaar", item="deck", qty=1, price=740)
    token = a["league"]["bazaar"]["lots"][0]["token"]
    assert a["city"]["deck"] == 0
    with pytest.raises(ValueError):
        ask(1, "bazaar_read")
    with pytest.raises(ValueError):
        ask(1, "bazaar_buy", token=token)
    with pytest.raises(ValueError):
        ask(2, "bazaar_cancel", token=token)
    for i in [2,3]:
        ask(i, "collect", op="empire")
    before = [db.wallet(i)["balance"] for i in (1, 2, 3)]

    def buy(owner):
        try:
            ask(owner, "bazaar_buy", token=token, price=1)
            return owner
        except ValueError:
            return 0

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(buy, [2,3]))
    assert results.count(0) == 1
    winner = max(results)
    assert db.wallet(1)["balance"] == before[0] + 703
    assert db.wallet(winner)["balance"] == before[winner-1] - 740
    assert sum(db.wallet(i)["balance"] for i in (1,2,3)) == sum(before)-37
    assert ask(winner, "bazaar_read")["city"]["boost"] == 4
    with pytest.raises(persistence.StaleTurn):
        ask(1, "bazaar_cancel", token=token, cityRev=a["cityRev"])
    assert ask(1, section="bazaar")["league"]["bazaar"]["history"][0]["amount"] == 703


def test_expired_lots_keep_space_and_return_on_leaving(salons):
    _, ask, wait = salons
    a = ask(1, "bazaar_post", "bazaar", item="stock", qty=15, price=10)
    token = a["league"]["bazaar"]["lots"][0]["token"]
    assert a["city"]["stock"] == 1
    wait(DAY)
    with pytest.raises(ValueError):
        ask(2, "bazaar_buy", token=token)
    assert not ask(2, section="bazaar")["league"]["bazaar"]["lots"]
    assert ask(1, section="bazaar")["league"]["bazaar"]["lots"][0]["left"] == 0
    assert ask(1, "bazaar_cancel", token=token)["city"]["stock"] == 55
    ask(1, "bazaar_post", item="stock", qty=5, price=30)
    assert ask(1, "leave")["city"]["stock"] == 55
    assert not ask(2, section="bazaar")["league"]["bazaar"]["lots"]


@pytest.mark.parametrize("item,qty,price", [("stock",True,10), ("stock",1,-1), ("stock",17,2),
                                           ("worth",1,15), ("stock",1,10000000), ("stock",2,4.5)])
def test_bad_lot_rejected(salons, item, qty, price):
    _, ask, _ = salons
    before = ask(1)
    with pytest.raises(ValueError):
        ask(1, "bazaar_post", item=item, qty=qty, price=price)
    assert ask(1) == before


def test_coven_seats_and_contribution_limits(salons):
    db, ask, _ = salons
    league = ask(1, "coven_create", sigil="moth", name="Коты")["league"]
    gid = league["covens"]["id"]
    for owner in range(2, 8):
        if owner > 3:
            ask(owner, "build", op="empire", site=0, level=0)
            ask(owner, "join")
        if owner <= 6:
            ask(owner, "coven_join", guild=gid)
    with pytest.raises(ValueError):
        ask(7, "coven_join", guild=gid)
    with pytest.raises(ValueError):
        ask(6, "coven_fund", guild=gid, amount=1000, day=league["day"])
    assert db.wallet(6)["balance"] == 0
    ask(6, "campaign", day=league["day"], move="parade", district=0)
    ask(6, "coven_leave", guild=gid)
    with pytest.raises(ValueError):
        ask(7, "coven_join", guild=gid)
    assert ask(6, "coven_join", guild=gid)["league"]["covens"]["size"] == 6


def test_full_warehouse_and_short_cash_preserve_live_lot(salons):
    db, ask, wait = salons
    token = ask(1, "bazaar_post", "bazaar", item="stock", qty=10, price=120)["league"]["bazaar"]["lots"][0]["token"]
    ask(2, "bazaar_keep", keep=40)
    ask(2, "price", op="empire", price=2)
    ask(2, "build", op="empire", site=1, level=1)
    wait(24*business.SHIFT)
    assert ask(2)["city"]["stock"] == 79
    with pytest.raises(ValueError):
        ask(2, "bazaar_buy", token=token)
    ask(3, "collect", op="empire")
    db.credit_chat("spent", 3, "", -db.wallet(3)["balance"])
    with pytest.raises(ValueError):
        ask(3, "bazaar_buy", token=token)
    assert ask(1, section="bazaar")["league"]["bazaar"]["lots"][0]["token"] == token
