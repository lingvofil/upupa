from types import SimpleNamespace
import pytest

from features.world import agent_diplomacy as intents


def state(id_, title, enabled=True):
    return SimpleNamespace(world_id=id_, title=title, enabled=enabled)


def test_exact_target_no_ambiguous_match():
    a, b = state(1, "Жабье царство"), state(2, "Жабье царство")
    assert intents.resolve_target([a, b], "№2") is b
    assert intents.resolve_target([a, b], "Жабье царство") is None
    assert intents.resolve_target([a], "жабье царство") is a
    assert intents.resolve_target([a], "жабье") is None
    assert intents.resolve_target([state(1, "Жабье царство", False)], "1") is None


def test_one_shot_actor_and_chat_bound(monkeypatch):
    monkeypatch.setattr(intents, "_pending", {})
    token = intents.issue(1, 2, "alliance", 3, 10)
    assert intents.claim(token, 2, 2) is None
    assert intents.claim(token, 1, 3) is None
    intent = intents.claim(token, 1, 2)
    assert intent.action == "alliance" and intent.world_id == 3 and intent.source_world_id == 10
    assert intents.claim(token, 1, 2) is None


def test_expiration(monkeypatch):
    monkeypatch.setattr(intents, "_pending", {})
    monkeypatch.setattr(intents.time, "monotonic", lambda: 10)
    token = intents.issue(1, 2, "war", 3, 10)
    monkeypatch.setattr(intents.time, "monotonic", lambda: 311)
    assert intents.claim(token, 1, 2) is None


def test_unknown_action(monkeypatch):
    with pytest.raises(ValueError):
        intents.issue(1, 2, "admin", 3, 10)
