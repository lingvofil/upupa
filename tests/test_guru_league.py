from concurrent.futures import ThreadPoolExecutor

import pytest

from games.guru import business
from infrastructure.persistence import guru_miniapp as persistence
from infrastructure.persistence.guru_league import DAY, OFFSET


@pytest.fixture
def game(tmp_path, monkeypatch):
    now = [20003*DAY - OFFSET]  # Monday, Moscow time
    monkeypatch.setattr(persistence, "time", type("Clock", (), {"time": lambda: now[0]}))
    db = persistence.GuruVisits(tmp_path / "league.db")

    def request(owner, action=None, op="league", **fields):
        cmd = {"op": op}
        if action:
            cmd.update(action=action, cityRev=db.request(owner, cmd)["cityRev"])
        return db.request(owner, {**cmd, **fields})

    def wait(seconds):
        now[0] += seconds

    for owner in (1, 2, 3):
        db.credit_chat("start", owner, "Салон " + str(owner), 100000)
        request(owner, "build", "empire", site=0, level=0)
        if owner != 3:
            request(owner, "join")
    return db, request, wait


def bid(request, kind, buyer=2, seller=1):
    league = request(buyer)["league"]
    rival = next(r for r in league["rivals"] if r["name"] == "Салон " + str(seller))
    lot = next(a for a in rival["assets"] if a["kind"] == kind)
    return dict(tag=rival["tag"], **lot, dest=0 if kind == "staff" else None)


def test_season_duel_daily_limits_and_reward(game):
    db, ask, wait = game
    assert ask(3)["league"] == {"joined": False}
    assert [r["name"] for r in ask(1)["league"]["rivals"]] == ["Салон 2"]
    day = ask(1)["league"]["day"]
    with pytest.raises(ValueError):
        ask(3, "campaign", district=0, move="parade", day=day)
    with pytest.raises(ValueError):
        ask(1, "campaign", district=1, move="parade", day=day)
    a = ask(1, "campaign", district=0, move="parade", day=day)["league"]
    with pytest.raises(ValueError):
        ask(1, "campaign", district=0, move="duel", target=a["tag"], day=day)
    with pytest.raises(ValueError):
        ask(2, "campaign", district=0, move="duel", target="wrong", day=day)
    b = ask(2, "campaign", district=0, move="duel", target=a["tag"], day=day)["league"]
    assert b["ranks"][0][0]["tag"] == b["tag"]
    assert b["ranks"][0][1]["score"] == a["ranks"][0][0]["score"] - 2
    ask(2, "leave")
    ask(2, "join")
    with pytest.raises(ValueError):
        ask(2, "campaign", district=0, move="duel", target=a["tag"], day=day)
    ask(2, "build", "empire", site=1, level=0)
    ask(2, "hire", "empire", person=3, site=0)
    wait(5*business.SHIFT)
    assert ask(2, "campaign", district=0, move="vigil", day=day)["city"]["stock"] == 0
    ask(2, "campaign", district=0, move="show", day=day)
    with pytest.raises(ValueError):
        ask(2, "campaign", district=0, move="parade", day=day)
    wait(DAY)
    assert not ask(2)["league"]["used"]
    with pytest.raises(ValueError):
        ask(2, "campaign", district=0, move="parade", day=day)
    wait(6*DAY)
    assert ask(2)["league"]["ranks"] == [[], [], []]
    assert ask(2, "claim")["city"]["boost"] == 8
    with pytest.raises(ValueError):
        ask(2, "claim")
    assert db.request(2, {})["history"] == []


def test_transfer_staff_and_prevent_double_accept(game):
    db, ask, wait = game
    ask(1, "hire", "empire", person=3, site=0)
    wait(4*business.SHIFT)
    ask(1, "train", "empire", person=3)
    ask(2, "collect", "empire")
    lot = bid(ask, "staff")
    with pytest.raises(ValueError):
        ask(2, "offer", **{**lot, "price": 1})
    mail = ask(2, "offer", **lot)
    token = mail["league"]["offers"][0]["token"]
    with pytest.raises(ValueError):
        ask(2, "accept", token=token)
    with pytest.raises(ValueError):
        ask(3, "cancel", token=token)
    rev = ask(1)["cityRev"]
    total = sum(db.wallet(i)["balance"] for i in [1, 2])

    def accept(_):
        try:
            return db.request(1, dict(op="league", cityRev=rev, action="accept", token=token))["city"]["worth"]
        except persistence.StaleTurn:
            return None

    with ThreadPoolExecutor(2) as pool:
        assert set(pool.map(accept, range(2))) == {None, 0}
    assert "3" not in ask(1)["city"]["team"]
    assert ask(2)["city"]["team"]["3"]["skill"] == 1
    assert ask(2)["city"]["worth"] == 1550
    assert sum(db.wallet(i)["balance"] for i in [1, 2]) == total - (lot["price"]+19)//20
    with pytest.raises(persistence.StaleTurn):
        ask(2, "leave", cityRev=mail["cityRev"])


def test_rival_bids_for_shop_and_expiry(game):
    db, ask, wait = game
    ask(1, "build", "empire", site=2, level=0)
    ask(3, "join")
    lot = bid(ask, "site")
    assert lot["asset"] == 2 and lot["price"] == 6800
    offered = ask(2, "offer", **lot)["league"]["offers"][0]
    with pytest.raises(ValueError):
        ask(2, "offer", **lot)
    wait(DAY)
    with pytest.raises(ValueError):
        ask(1, "accept", token=offered["token"])
    assert ask(2)["league"]["offers"][0]["status"] == "expired"
    assert ask(1)["city"]["levels"][2] == 1
    ask(2, "offer", **lot)
    ask(3, "offer", **lot)
    incoming = ask(1)["league"]["offers"]
    chosen = next(o for o in incoming if o["name"] == "Салон 2" and o["status"] == "open")
    wait(business.SHIFT)
    ask(1, "accept", token=chosen["token"])
    assert ask(3)["league"]["offers"][0]["status"] == "withdrawn"
    assert [ask(i)["city"]["levels"][2] for i in (1,2,3)] == [0,1,0]
    assert ask(2)["city"]["report"]["sales"] == 38
    assert ask(2)["city"]["preview"]["sales"] == 180
    assert db.request(1, {"op":"empire"})["incoming"] == 0


@pytest.mark.parametrize("reason", ["decline", "withdraw", "leave", "funds", "occupied"])
def test_failed_deals_do_not_transfer_money_or_property(game, reason):
    db, ask, _ = game
    ask(1, "build", "empire", site=2, level=0)
    offer = ask(2, "offer", **bid(ask, "site"))["league"]["offers"][0]
    token = offer["token"]
    if reason in ("decline", "withdraw"):
        ask(1 if reason == "decline" else 2, "cancel", token=token)
    elif reason == "leave":
        ask(2, "leave")
    elif reason == "funds":
        db.credit_chat("spent", 2, "", -99000)
    else:
        ask(1, "hire", "empire", person=2, site=2)
    before = [db.wallet(i) for i in (1,2)]
    with pytest.raises(ValueError):
        ask(1, "accept", token=token)
    assert before == [db.wallet(i) for i in (1,2)]
    assert [ask(i)["city"]["levels"][2] for i in (1,2)] == [1,0]
