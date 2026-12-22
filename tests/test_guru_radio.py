from itertools import product

import pytest

from infrastructure.persistence.guru_miniapp import GuruVisits, StaleTurn


def test_radio_archive_and_independent_visit(tmp_path):
    path = tmp_path / "night.db"
    store = GuruVisits(path)
    visit = store.request(1, {"op": "start", "rev": 0})
    radio = visit["radio"]

    def move(action):
        nonlocal radio
        radio = store.request(1, {"op": "radio", "rev": radio["rev"], "action": action})

    for choices in product(("left", "right"), repeat=3):
        for choice in choices:
            move("low" if choice == "left" else "high")
            move(choice)
            move("next")
        assert radio["endings"][-1] == "".join(str(int(c == "right")) for c in choices)
        assert GuruVisits(path).request(1, {})["radio"] == radio
        move("replay")
    home = store.request(1, {})
    assert len(home["radio"]["endings"]) == 8
    assert home["current"] == visit["current"]
    assert home["rev"] == visit["rev"]
    assert store.request(2, {})["radio"] == visit["radio"]


def test_radio_rejects_stale_and_skipped_moves(tmp_path):
    store = GuruVisits(tmp_path / "radio.db")
    for action in ("next", "left", "replay", None):
        with pytest.raises(ValueError):
            store.request(1, {"op": "radio", "rev": 0, "action": action})
    command = {"op": "radio", "rev": 0, "action": "high"}
    store.request(1, command)
    with pytest.raises(StaleTurn):
        store.request(1, command)
    assert store.request(1, {})["radio"]["moves"] == "1"
