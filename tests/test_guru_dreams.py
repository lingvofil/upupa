import random
from copy import deepcopy

import pytest

from games.guru import dreams
from infrastructure.persistence.guru_miniapp import GuruVisits, StaleTurn


def solve(game):
    if game["found"] == 3:
        return game["path"][1:]
    for cell in dreams.options(game):
        branch = deepcopy(game)
        dreams.play(branch, "step", cell, ())
        path = solve(branch)
        if path:
            return path
    return None


@pytest.mark.parametrize("index", range(len(dreams.TALES)))
def test_dream_has_solution_without_purchases(index):
    for seed in range(24):
        game = dreams.create(index, random.Random(seed))
        assert solve(game)


@pytest.mark.parametrize("relic", dreams.RELICS)
def test_relic_requires_ownership_and_consumes_one_slot(relic):
    game = dreams.create(0, random.Random(2))
    with pytest.raises(ValueError):
        dreams.play(game, "use", relic, ())
    dreams.play(game, "use", relic, dreams.RELICS)
    if relic in ("portal", "feather"):
        old = game["path"][0]
        dest = next(n for n in dreams.options(game) if not dreams.adjacent(old, n))
        dreams.play(game, "step", dest, ())
        assert game["path"][-1] == dest
    if relic == "hourglass":
        assert game["steps"] == 9
    if relic == "moth":
        assert game["board"].count("star") == 9
    if relic == "crescent":
        game.update(found=3, stars=3)
        dreams.play(game, "wake", None, ())
        assert game["result"]["fee"] == 2100
    assert game["used"] == relic
    with pytest.raises(ValueError):
        dreams.play(game, "use", "hourglass", dreams.RELICS)


def test_blocked_diagonal_preserves_slot():
    game = dreams.create(0, random.Random(4))
    assert "feather" in dreams.view(game)["blocked"]
    with pytest.raises(ValueError):
        dreams.play(game, "use", "feather", dreams.RELICS)
    assert game["armed"] is None and game["used"] is None


def test_dream_income_purchase_recovery_and_ranking(tmp_path):
    store = GuruVisits(tmp_path / "test.db")
    state = store.request(1, {})

    def move(action, value=None):
        nonlocal state
        state = store.request(1, dict(op="dream", rev=state["rev"], action=action, value=value))

    move("begin")
    with pytest.raises(ValueError):
        move("step", state["dream"]["path"][0])
    with pytest.raises(ValueError):
        move("use", "portal")
    for cell in solve(state["dream"]):
        move("step", cell)
        if state["dream"]["found"] == 2:
            break
    assert GuruVisits(store.path).request(1, {}) == state
    move("wake")
    fee = state["dream"]["result"]["fee"]
    assert fee >= 450
    with pytest.raises(StaleTurn):
        store.request(1, dict(op="dream", rev=state["rev"]-1, action="wake"))
    with pytest.raises(ValueError):
        move("wake")
    assert store.wallet(1)["balance"] == fee
    assert store.wallet(2)["balance"] == 0
    assert not store.request(1, dict(op="leaderboard", period="all"))["leaders"]
    row = store.request(1, dict(op="leaderboard", period="dreams"))["own"]
    assert row["earned"] == fee and row["endings"] == 1
    state = store.request(1, dict(op="buy", item="feather", rev=state["rev"]))
    assert state["salon"]["balance"] == fee - 450
    move("begin")
    assert state["dream"]["index"] == 1
    assert len(state["album"]) == 1
