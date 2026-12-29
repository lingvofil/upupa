from concurrent.futures import ThreadPoolExecutor

import pytest

from games.guru import business
from infrastructure.persistence import guru_miniapp as persistence


@pytest.fixture
def city(tmp_path, monkeypatch):
    store = persistence.GuruVisits(tmp_path / "city.db")
    now = [1000000]
    monkeypatch.setattr(persistence, "time", type("Clock", (), {"time": lambda: now[0]}))

    def wait(n):
        now[0] += n * business.SHIFT

    def request(action=None, **fields):
        data = {"op": "empire"}
        if action:
            data.update(action=action, cityRev=store.request(1, data)["cityRev"])
        return store.request(1, {**data, **fields})

    return store, wait, request


def test_free_business_no_visit_and_no_double_collection(city):
    store, wait, ask = city
    assert ask()["balance"] == 0
    wait(100)
    with pytest.raises(ValueError):
        ask("build", site=1, level=0, cost=-10)
    assert ask("build", site=0, level=0)["balance"] == 0
    with pytest.raises(ValueError):
        ask("collect", now=999999999)
    wait(1)
    assert ask()["city"]["pending"]["profit"] == 30
    assert store.wallet(1)["balance"] == 0

    def collect(_):
        try:
            return store.request(1, {"op": "empire", "action": "collect", "cityRev": 1})["balance"]
        except persistence.StaleTurn:
            return None

    with ThreadPoolExecutor(2) as pool:
        assert set(pool.map(collect, range(2))) == {None, 30}
    assert store.wallet(1)["balance"] == 30
    assert store.wallet(2)["balance"] == 0
    assert store.request(1, {})["history"] == []
    wait(500)
    assert ask("collect")["payout"]["shifts"] == 48
    with pytest.raises(ValueError):
        ask("collect")


def test_staff_school_and_candles(city):
    store, wait, ask = city
    store.credit_chat("test", 1, "", 1000000)
    active = store.request(1, {"op": "start", "rev": 0})
    for i in [0, 1, 2, 4]:
        ask("build", site=i, level=0)
    ask("hire", person=3, site=0)
    for action, args in [("hire", dict(person=3, site=1)), ("hire", dict(person=1, site=0)),
                         ("train", dict(person=3)), ("transfer", dict(person=3, site=5)),
                         ("build", dict(site=-1, level=0)), ("price", dict(price=True))]:
        with pytest.raises(ValueError):
            ask(action, **args)
    wait(4)
    paid = ask("train", person=3)
    report = paid["payout"]
    assert report["wages"] == 16 and report["wax"] == 32
    assert report["made"] == report["sold"] == 8
    assert paid["city"]["team"]["3"]["skill"] == 1
    ask("promote", person=3)
    ask("transfer", person=3, site=1)
    ask("price", price=2)
    wait(200)
    result = ask("collect")
    assert result["payout"]["shifts"] == 96
    assert result["payout"]["sold"] == 96 and result["city"]["stock"] == 79
    assert result["city"]["team"]["3"]["loyalty"] == 100
    assert result["city"]["story"]
    with pytest.raises(ValueError):
        ask("event", choice=1)
    assert ask("event", choice=0)["city"]["boost"] == 8
    with pytest.raises(ValueError):
        ask("event", choice=0)
    ask("build", site=4, level=1)
    ask("build", site=4, level=2)
    assert ask()["city"]["offline"] == 48
    home = store.request(1, {})
    assert home["current"] == active["current"] and home["rev"] == active["rev"]
    assert home["salon"]["balance"] == store.wallet(1)["balance"] == ask()["balance"]


def test_takeovers_and_rank(city):
    store, wait, ask = city
    store.credit_chat("test", 1, "", 5000000)
    for site in range(6):
        for level in range(3):
            ask("build", site=site, level=level)
    for d in range(3):
        with pytest.raises(ValueError):
            ask("buyout", district=d)
        ask("ads", district=d)
        with pytest.raises(ValueError):
            ask("ads", district=d)
    wait(12)
    for d in range(3):
        assert ask("buyout", district=d)["city"]["districts"][d]["owned"]
        with pytest.raises(ValueError):
            ask("buyout", district=d)
    wait(1)
    result = ask("collect")
    assert result["payout"]["branches"] == 2160
    assert all(area["share"] == 100 for area in result["city"]["districts"])
    assert store.wallet(1)["balance"] == 5000000 + result["city"]["earned"] - result["city"]["spent"]
    rank = store.request(1, {"op": "leaderboard", "period": "empire"})["own"]
    assert rank["sites"] == 6 and rank["earned"] == result["city"]["worth"]
    assert store.request(1, {"op": "leaderboard", "period": "all"})["own"] is None


def test_influence_can_be_lost_and_pending_profit_is_settled_before_spending(city):
    store, wait, ask = city
    store.credit_chat("test", 1, "", 1180)
    ask("build", site=0, level=0)
    wait(1)
    assert ask("build", site=0, level=1)["balance"] == 10
    store.credit_chat("test", 1, "", 350)
    ask("ads", district=0)
    wait(12)
    high = ask("collect")["city"]["districts"][0]["share"]
    assert high >= 51
    wait(12)
    assert ask("collect")["city"]["districts"][0]["share"] < 51
