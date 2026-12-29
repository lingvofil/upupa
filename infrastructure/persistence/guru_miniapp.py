"""Transactional, user-scoped solo visits. The separate share table holds only a public card."""
from __future__ import annotations

from collections import Counter
from contextlib import closing, contextmanager
from dataclasses import replace
import json
import random
import re
import secrets
import sqlite3
import time

from games.guru import business, dreams, miniapp, miniapp_live, salon, seance
from infrastructure.persistence import guru_league


class StaleTurn(ValueError):
    pass


def _radio(db, owner, command=None):
    """Three guests each have a frequency, a reading and a farewell."""
    row = db.execute("SELECT rev, moves, endings FROM radio_nights WHERE owner=?", (owner,)).fetchone()
    rev, moves, endings = (row[0], row[1], json.loads(row[2])) if row else (0, "", [])
    if command is not None:
        if command.get("rev") != rev:
            raise StaleTurn("Эфир уже изменился. Открыли последний ход.")
        action = command.get("action")
        allowed = ("low", "high") if len(moves) % 3 == 0 else ("left", "right")
        if len(moves) == 9 and action == "replay":
            moves = ""
        elif len(moves) % 3 == 2 and action == "next":
            moves += "."
            if len(moves) == 9 and moves[1::3] not in endings:
                endings.append(moves[1::3])
        elif len(moves) % 3 != 2 and len(moves) < 9 and action in allowed:
            moves += str(allowed.index(action))
        else:
            raise ValueError("Этот ход сейчас недоступен.")
        rev += 1
        db.execute("INSERT OR REPLACE INTO radio_nights VALUES (?, ?, ?, ?)",
                   (owner, rev, moves, json.dumps(endings)))
    return {"rev": rev, "moves": moves, "endings": endings}


LIVE_OPERATIONS = frozenset({"live_home", "live_view", "live_create", "live_join", "live_move", "live_cancel"})
LIVE_TOKEN = re.compile(r"[a-f0-9]{32}")


def _set_profile(db, owner, name, auth_date):
    if name:
        db.execute("""INSERT INTO salon_profiles VALUES (?, ?, ?) ON CONFLICT(owner) DO UPDATE SET
            name=excluded.name, auth_date=excluded.auth_date
            WHERE excluded.auth_date > salon_profiles.auth_date
               OR (excluded.auth_date = salon_profiles.auth_date AND excluded.name != salon_profiles.name)""",
                   (owner, name, auth_date))


def _history(db, owner):
    return [dict(row) for row in db.execute("""
        SELECT id, story, json_extract(record, '$.client') AS client, json_extract(record, '$.title') AS title,
               json_extract(record, '$.keepsake') AS keepsake, json_extract(record, '$.type') AS archetype,
               json_extract(record, '$.fee') AS fee, json_type(record, '$.reply')='null' AS waiting
        FROM visits WHERE owner=? ORDER BY rowid DESC
    """, (owner,))]


def _purchases(db, owner):
    return dict(db.execute("SELECT item, price FROM purchases WHERE owner=?", (owner,)))


def _money(db, owner, history, purchases):
    chat = db.execute("""SELECT coalesce(sum(balance), 0), coalesce(sum(earned), 0),
        coalesce(sum(lost), 0), coalesce(sum(spent), 0) FROM chat_balances WHERE owner=?""", (owner,)).fetchone()
    fees = [row["fee"] for row in history]
    income = db.execute("SELECT income, album FROM dream_paths WHERE owner=?", (owner,)).fetchone()
    if income:
        fees.append(dreams.corrected_income(income[0], json.loads(income[1])))
    empire = db.execute("SELECT earned, spent FROM empires WHERE owner=?", (owner,)).fetchone()
    cost = sum(purchases.values())
    if empire:
        fees.append(empire["earned"])
        cost += empire["spent"]
    return {"balance": chat[0] + sum(fees) - cost,
            "earned": chat[1] + sum(fee for fee in fees if fee > 0),
            "lost": chat[2] - sum(fee for fee in fees if fee < 0),
            "spent": chat[3] + cost, "items": list(purchases)}


def _empire(db, owner, command):
    def wallet(player):
        return _money(db, player, _history(db, player), _purchases(db, player))["balance"]

    league = command["op"] == "league"
    row = db.execute("SELECT rev, city FROM empires WHERE owner=?", (owner,)).fetchone()
    now = int(time.time())
    rev, city = (row["rev"], json.loads(row["city"])) if row else (0, business.new(now))
    balance = wallet(owner)
    payout = None
    if "action" in command:
        if command.get("cityRev") != rev:
            raise StaleTurn("Город изменился. Проверьте свежую сводку.")
        old_net = city["earned"] - city["spent"]
        if league:
            payout = business.advance(city, now)
            guru_league.act(db, owner, city, command, balance + (payout["profit"] if payout else 0), now, wallet)
        else:
            payout = business.act(city, command, balance, now)
        balance += city["earned"] - city["spent"] - old_net
        rev += 1
        guru_league.save(db, owner, rev, city)
    result = {"cityRev": rev, "city": business.view(city, now), "balance": balance, "payout": payout}
    if league:
        result["league"] = guru_league.view(db, owner, now, command, city)
    else:
        result["incoming"] = db.execute("""SELECT count(*) FROM league_offers
            WHERE seller=? AND status='open' AND created>?""", (owner, now-guru_league.DAY)).fetchone()[0]
    return result


def _interior(history, purchases, money):
    items = salon.owned_items(purchases, catalog=miniapp.ITEMS)
    earned = {row["archetype"] for row in history if row["keepsake"]}
    balance, spent = money["balance"], money["spent"]
    return {"balance": balance, "fees": balance + spent, "spent": spent,
            "items": [item.key for item in items], "rank": salon.room_rank(purchases),
            "picture": miniapp.room_picture(set(purchases) & salon.ALL_ITEMS.keys()),
            "collection": [{"id": item.key, "name": item.name, "picture": miniapp.shop_picture(item.key),
                            **({"note": item.note} if item.group == salon.LUXURY else {})} for item in items],
            "gifts": [{"id": gift.key, "emoji": gift.emoji, "name": gift.name, "giver": gift.giver,
                       "story": gift.story if owned else None} for gift, owned in salon.shelf(earned)]}


def _pick_guest(db, owner, history, rng):
    counts = Counter(row["story"] for row in history)
    since_bonus = next((i for i, row in enumerate(history) if row["story"] in miniapp.GUESTS), len(history))
    ordinary = sum(row["story"] in seance.STORY_IDS for row in history[:since_bonus])
    if ordinary >= miniapp.BONUS_INTERVAL:
        last = db.execute("SELECT story, abandoned FROM journey WHERE owner=? ORDER BY rowid DESC LIMIT 1",
                          (owner,)).fetchone()
        if not last or not (last["abandoned"] and last["story"] in miniapp.GUESTS):
            fewest = min(counts[key] for key in miniapp.GUESTS)
            return rng.choice([key for key in miniapp.GUESTS if counts[key] == fewest])
    return seance.pick_least_visited(counts, rng)


def _recent_tarot_art(db, owner):
    arts = [row[0] for row in db.execute("""
        SELECT art FROM tarot_seen WHERE owner=? GROUP BY art ORDER BY max(rowid) DESC
    """, (owner,))]
    if len(arts) < len(miniapp.ludmila_deck.TITLES):
        # Before we tracked turned cards, only published readings were saved in visit records.
        legacy_arts = db.execute("""
            SELECT json_extract(card.value, '$.art') AS art
            FROM visits v JOIN json_each(v.record, '$.cards') card
            WHERE v.owner=? AND NOT EXISTS (SELECT 1 FROM tarot_seen t WHERE t.owner=v.owner AND t.visit=v.id)
            GROUP BY art ORDER BY max(v.rowid) DESC
        """, (owner,))
        arts.extend(row[0] for row in legacy_arts if row[0] not in arts)
    return arts


def _leaderboard(db, owner, period):
    rows = db.execute("""
        WITH totals AS (
            SELECT v.owner, sum(json_extract(v.record, '$.fee')) AS earned, count(*) AS visits
            FROM visits v LEFT JOIN journey j ON j.id=v.id
            WHERE ?1='all' OR (?1='week' AND j.finished >= CAST(strftime('%s','now','-7 days') AS INTEGER))
            GROUP BY v.owner
            UNION ALL
            SELECT d.owner, sum(a.value), count(*)
            FROM dream_paths d, json_each(d.album) a WHERE ?1='dreams'
            GROUP BY d.owner
            UNION ALL
            SELECT owner, worth, sites FROM empires WHERE ?1='empire' AND sites>0
        ), ranked AS (
            SELECT *, rank() OVER (ORDER BY earned DESC) AS place FROM totals
        ), top AS (
            SELECT owner FROM ranked ORDER BY place, owner LIMIT 20
        )
        SELECT r.*, coalesce(nullif(n.name,''), p.name, 'Игрок') AS name, t.owner IS NOT NULL AS in_top
        FROM ranked r LEFT JOIN salon_names n ON n.owner=r.owner LEFT JOIN top t ON t.owner=r.owner
        LEFT JOIN salon_profiles p ON p.owner=r.owner
        WHERE t.owner IS NOT NULL OR r.owner=?
        ORDER BY r.place, r.owner
    """, (period, owner))
    leaders, own = [], None
    for row in rows:
        entry = {"name": row["name"], "place": row["place"], "earned": row["earned"], "visits": row["visits"],
                 "self": row["owner"] == owner}
        if period == "empire":
            entry["sites"] = row["visits"]
        if period == "dreams":
            entry["endings"] = row["visits"]
        if row["in_top"]:
            leaders.append(entry)
        if entry["self"]:
            own = entry
    alias = db.execute("SELECT name FROM salon_names WHERE owner=?", (owner,)).fetchone()
    profile = db.execute("SELECT name FROM salon_profiles WHERE owner=?", (owner,)).fetchone()
    return {"leaders": leaders, "own": own, "alias": alias[0] if alias else "",
            "profileName": profile[0] if profile else ""}


def _seen_bonus(db, owner):
    return {row[0] for row in db.execute("SELECT DISTINCT story FROM journey WHERE owner=?", (owner,))
            if row[0] in miniapp.GUESTS}


class GuruVisits:
    def __init__(self, path, *, free_shop=False):
        self.path = path
        self.free_shop = free_shop
        self.shop_items = ({key: replace(item, price=0) for key, item in miniapp.ITEMS.items()}
                           if free_shop else miniapp.ITEMS)

    @contextmanager
    def _database(self, *, write=False):
        with closing(sqlite3.connect(self.path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            guru_league.schema(db)
            db.execute("""CREATE TABLE IF NOT EXISTS empires (
                owner INTEGER PRIMARY KEY, rev INTEGER, city TEXT, earned INTEGER, spent INTEGER,
                worth INTEGER, sites INTEGER)""")
            db.execute("CREATE TABLE IF NOT EXISTS salons (owner INTEGER PRIMARY KEY, rev INTEGER, active TEXT)")
            db.execute("""CREATE TABLE IF NOT EXISTS radio_nights (
                owner INTEGER PRIMARY KEY, rev INTEGER, moves TEXT, endings TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS dream_paths (
                owner INTEGER PRIMARY KEY, game TEXT, income INTEGER, album TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS visits (
                id TEXT PRIMARY KEY, owner INTEGER NOT NULL, story TEXT NOT NULL, record TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS visit_owner ON visits(owner)")
            db.execute("""CREATE TABLE IF NOT EXISTS shared (
                token TEXT PRIMARY KEY, visit TEXT, slot INTEGER, card TEXT NOT NULL, UNIQUE(visit, slot))""")
            db.execute("""CREATE TABLE IF NOT EXISTS journey (
                id TEXT PRIMARY KEY, owner INTEGER, story TEXT, started INTEGER, first_reading INTEGER,
                finished INTEGER, returned INTEGER, shared INTEGER, abandoned INTEGER)""")
            db.execute("CREATE INDEX IF NOT EXISTS journey_owner ON journey(owner)")
            db.execute("""CREATE TABLE IF NOT EXISTS tarot_seen (
                owner INTEGER NOT NULL, visit TEXT NOT NULL, art TEXT NOT NULL, PRIMARY KEY(owner, visit, art))""")
            db.execute("""CREATE TABLE IF NOT EXISTS purchases (
                owner INTEGER NOT NULL, item TEXT NOT NULL, price INTEGER NOT NULL, PRIMARY KEY(owner, item))""")
            db.execute("CREATE TABLE IF NOT EXISTS salon_names (owner INTEGER PRIMARY KEY, name TEXT NOT NULL)")
            db.execute("""CREATE TABLE IF NOT EXISTS salon_profiles (
                owner INTEGER PRIMARY KEY, name TEXT NOT NULL, auth_date INTEGER NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS chat_balances (
                owner INTEGER NOT NULL, chat TEXT NOT NULL, balance INTEGER NOT NULL,
                earned INTEGER NOT NULL, lost INTEGER NOT NULL, spent INTEGER NOT NULL, PRIMARY KEY(owner, chat))""")
            db.execute("""CREATE TABLE IF NOT EXISTS live_rooms (
                token TEXT PRIMARY KEY, host INTEGER NOT NULL, guest INTEGER, status TEXT NOT NULL, saved TEXT NOT NULL)""")
            db.execute("CREATE INDEX IF NOT EXISTS live_room_host ON live_rooms(host, status)")
            db.execute("CREATE INDEX IF NOT EXISTS live_room_guest ON live_rooms(guest, status)")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    def import_chat_wallets(self, chats):
        """Import the legacy JSON ledger once per chat wallet, preserving its actual closing balance."""
        with self._database(write=True) as db:
            for chat, owners in chats.items():
                for owner, wallet in owners.items():
                    if not owner.isdecimal():
                        continue
                    result = db.execute("INSERT OR IGNORE INTO chat_balances VALUES (?, ?, ?, ?, ?, ?)",
                                        (owner, chat, wallet.balance, wallet.earned, wallet.lost, wallet.spent))
                    if result.rowcount:
                        db.executemany("INSERT OR IGNORE INTO purchases VALUES (?, ?, 0)",
                                       ((owner, item) for item in wallet.items))
                        if wallet.name:
                            db.execute("INSERT OR IGNORE INTO salon_profiles VALUES (?, ?, 0)", (owner, wallet.name))

    def wallet(self, owner):
        with self._database() as db:
            return _money(db, owner, _history(db, owner), _purchases(db, owner))

    def credit_chat(self, chat, owner, name, amount):
        with self._database(write=True) as db:
            _credit(db, chat, owner, amount)
            if name:
                db.execute("INSERT OR IGNORE INTO salon_profiles VALUES (?, ?, 0)", (owner, name))
            return _money(db, owner, _history(db, owner), _purchases(db, owner))["balance"]

    def buy_from_chat(self, owner, name, item, price):
        with self._database(write=True) as db:
            purchases = _purchases(db, owner)
            if item in purchases or _money(db, owner, _history(db, owner), purchases)["balance"] < price:
                return False
            db.execute("INSERT INTO purchases VALUES (?, ?, ?)", (owner, item, price))
            if name:
                db.execute("INSERT OR IGNORE INTO salon_profiles VALUES (?, ?, 0)", (owner, name))
            return True

    def request(self, user_id, command, *, profile=None):
        op = command.get("op", "home")
        if op in LIVE_OPERATIONS:
            return self._live_request(user_id, command, profile[0] if profile else None)
        update_profile = profile and op in ("home", "leaderboard", "rename")
        read_only = op in ("home", "catalog", "card", "record", "interior", "shop", "leaderboard")
        if op in ("empire", "league") and "action" not in command:
            read_only = True
        with self._database(write=update_profile or not read_only) as db:
            if op in ("empire", "league"):
                return _empire(db, user_id, command)
            if op == "radio":
                return _radio(db, user_id, command)
            if update_profile:
                _set_profile(db, user_id, *profile)
            if op in ("leaderboard", "rename"):
                period = command.get("period", "week")
                if period not in ("week", "all", "dreams", "empire"):
                    raise ValueError("Неизвестный период рейтинга.")
                if op == "rename":
                    raw = command.get("name")
                    if not isinstance(raw, str):
                        raise ValueError("Введите имя для рейтинга.")
                    name = " ".join(raw.split())
                    if name and (len(name) > 28 or not name.isprintable()):
                        raise ValueError("Имя должно содержать до 28 печатных символов.")
                    db.execute("INSERT OR REPLACE INTO salon_names VALUES (?, ?)", (user_id, name))
                return _leaderboard(db, user_id, period)
            row = db.execute("SELECT * FROM salons WHERE owner=?", (user_id,)).fetchone()
            rev, active = (row["rev"], json.loads(row["active"])) if row else (0, None)
            if op == "catalog":
                completed = {entry[0] for entry in db.execute("SELECT DISTINCT story FROM visits WHERE owner=?", (user_id,))}
                return miniapp.catalog(completed | _seen_bonus(db, user_id))
            if op == "shop":
                return {"shop": miniapp.shop(self.shop_items), "freeShop": self.free_shop}
            if op == "card":
                shared = db.execute("SELECT card FROM shared WHERE token=?", (command.get("token"),)).fetchone()
                if not shared:
                    raise ValueError("Карточка не найдена.")
                return {"card": json.loads(shared["card"])}
            if op in ("record", "reply", "share"):
                found = db.execute("SELECT record FROM visits WHERE id=? AND owner=?",
                                   (command.get("id"), user_id)).fetchone()
                if not found:
                    raise ValueError("Приём не найден.")
                record = json.loads(found["record"])
                if op == "record":
                    return {"record": record}
                if op == "share":
                    slot = command.get("slot")
                    if type(slot) is not int or not 0 <= slot < len(record["cards"]):
                        raise ValueError("Выберите карту из своего расклада.")
                    card = record["cards"][slot]
                    db.execute("INSERT OR IGNORE INTO shared VALUES (?, ?, ?, ?)",
                               (secrets.token_hex(12), record["id"], slot, json.dumps(card, ensure_ascii=False)))
                    token = db.execute("SELECT token FROM shared WHERE visit=? AND slot=?", (record["id"], slot)).fetchone()[0]
                    db.execute("UPDATE journey SET shared=coalesce(shared,strftime('%s','now')) WHERE id=?", (record["id"],))
                    return {"token": token, "card": card}
            changed = op in ("start", "greet", "move", "reply", "leave", "buy", "dream")
            if changed and command.get("rev") != rev:
                raise StaleTurn("Салон открыт ещё в одном окне. Показан последний ход.")
            history = _history(db, user_id)
            purchases = _purchases(db, user_id)
            if op == "interior":
                return {"salon": _interior(history, purchases, _money(db, user_id, history, purchases))}
            current = None
            saved = db.execute("SELECT game, income, album FROM dream_paths WHERE owner=?", (user_id,)).fetchone()
            game, income, album = (json.loads(saved[0]), saved[1], json.loads(saved[2])) if saved else (None, 0, {})
            income = dreams.corrected_income(income, album)
            if op == "dream":
                action = command.get("action")
                if action == "begin" and (not game or game["result"]):
                    index = 0 if not game else (game["index"] + int(game["found"] >= 2)) % len(dreams.TALES)
                    game = dreams.create(index)
                elif game:
                    dreams.play(game, action, command.get("value"), purchases)
                    if game["result"]:
                        fee = dreams.ending_fee(game, album)
                        game["result"]["fee"] = fee
                        income += fee
                        score = game["result"]["score"]
                        if score:
                            key = f'{game["index"]}-{game["found"]}'
                            album[key] = max(score, album.get(key, 0))
                else:
                    raise ValueError("Сначала откройте сон.")
                db.execute("INSERT OR REPLACE INTO dream_paths VALUES (?, ?, ?, ?)",
                           (user_id, json.dumps(game), income, json.dumps(album)))
            elif op == "start":
                if active:
                    raise ValueError("Сначала завершите текущий приём.")
                story = _pick_guest(db, user_id, history, random.Random())
                items = salon.owned_items(purchases, catalog=salon.ALL_ITEMS)
                active = miniapp.new_visit(story, (item.key for item in items), recently_seen=_recent_tarot_art(db, user_id))
                db.execute("INSERT INTO journey(id,owner,story,started) VALUES (?,?,?,strftime('%s','now'))",
                           (active["id"], user_id, story))
            elif op == "greet":
                if not active:
                    raise ValueError("Сеанс уже завершён.")
                active.pop("greeting_pending", None)
            elif op == "leave":
                if not active:
                    raise ValueError("Сеанс уже завершён.")
                db.execute("UPDATE journey SET abandoned=strftime('%s','now') WHERE id=?", (active["id"],))
                active = None
            elif op == "move":
                if not active:
                    raise ValueError("Сеанс уже завершён.")
                session, _ = miniapp.replay(active)
                action = command.get("action")
                if action == "heard":
                    raise ValueError("Журнал открыт отдельно.")
                result = seance.act(session, 1, action, now=session.step + 1)
                active["moves"].append(action)
                active.pop("greeting_pending", None)
                if action.startswith("turn:"):
                    db.execute("INSERT OR IGNORE INTO tarot_seen VALUES (?, ?, ?)",
                               (user_id, active["id"], session.content.cards[session.card].art))
                if action.startswith(("tone:", "wd:", "nr:")):
                    db.execute("UPDATE journey SET first_reading=strftime('%s','now') WHERE id=? AND first_reading IS NULL",
                               (active["id"],))
                if session.finished:
                    record = miniapp.close_visit(session, result.events)
                    db.execute("INSERT INTO visits VALUES (?, ?, ?, ?)",
                               (record["id"], user_id, record["story"], json.dumps(record, ensure_ascii=False)))
                    db.execute("UPDATE journey SET finished=strftime('%s','now') WHERE id=?", (active["id"],))
                    active = None
                else:
                    current = miniapp.scene(session, result.events)
            elif op == "reply":
                choice = command.get("choice")
                if choice not in miniapp.REPLIES or record["reply"] is not None:
                    raise ValueError("Это письмо уже закрыто или ответ недоступен.")
                record["reply"] = miniapp.second_visit(record, choice)
                db.execute("UPDATE visits SET record=? WHERE id=? AND owner=?",
                           (json.dumps(record, ensure_ascii=False), record["id"], user_id))
                db.execute("UPDATE journey SET returned=strftime('%s','now') WHERE id=?", (record["id"],))
            elif op == "buy":
                key = command.get("item")
                balance = _money(db, user_id, history, purchases)["balance"]
                refusal = salon.refusal(key, balance, purchases, catalog=self.shop_items)
                if refusal:
                    raise ValueError(refusal)
                item = self.shop_items[key]
                db.execute("INSERT INTO purchases VALUES (?, ?, ?)", (user_id, key, item.price))
                purchases[key] = item.price
            elif op != "home":
                raise ValueError("Неизвестное действие.")
            if changed:
                rev += 1
                db.execute("INSERT OR REPLACE INTO salons VALUES (?, ?, ?)", (user_id, rev, json.dumps(active)))
            if active and current is None:
                current = miniapp.scene(*miniapp.replay(active), greeting_pending=active.get("greeting_pending", False))
            if op == "reply" or (op == "move" and active is None):
                history = _history(db, user_id)
            opened = {row["story"] for row in history} | _seen_bonus(db, user_id)
            result = {"rev": rev, "current": current, "history": history, "count": len(miniapp.STORIES),
                      "radio": _radio(db, user_id),
                      "dream": dreams.view(game, album), "dreamIncome": income,
                      "album": [{"name": dreams.TALES[i][1], "text": dreams.TALES[i][j+2], "score": album[f"{i}-{j}"]}
                                for i in range(len(dreams.TALES)) for j in (2, 3) if f"{i}-{j}" in album],
                      "dreamCount": len(dreams.TALES) * 2,
                      "relics": miniapp.shop(self.shop_items)[0]["items"],
                      "openedCount": len(opened), "salon": _interior(history, purchases, _money(db, user_id, history, purchases))}
            if op == "reply" or (op == "move" and active is None):
                result["record"] = record
            return result

    def _live_request(self, owner, command, name):
        op = command["op"]
        with self._database(write=op not in ("live_home", "live_view")) as db:
            if op in ("live_home", "live_create", "live_join"):
                active = db.execute("""SELECT * FROM live_rooms WHERE status='active' AND (host=? OR guest=?)
                    ORDER BY rowid DESC LIMIT 1""", (owner, owner)).fetchone()
            if op == "live_home":
                if active:
                    return {"room": _live_view(active, owner)}
                recent = db.execute("""SELECT token FROM live_rooms WHERE status='done' AND (host=? OR guest=?)
                    ORDER BY rowid DESC LIMIT 1""", (owner, owner)).fetchone()
                return {"room": None, "recent": recent["token"] if recent else None}
            if op == "live_create":
                if active:
                    return {"room": _live_view(active, owner)}
                token = secrets.token_hex(16)
                purchases = _purchases(db, owner)
                saved = {"seed": secrets.randbits(53), "started": int(time.time()), "host": name or "Мадам",
                         "wallet": _money(db, owner, _history(db, owner), purchases)["balance"],
                         "items": list(purchases), "moves": []}
                db.execute("INSERT INTO live_rooms VALUES (?, ?, NULL, 'active', ?)",
                           (token, owner, json.dumps(saved, ensure_ascii=False)))
                room = db.execute("SELECT * FROM live_rooms WHERE token=?", (token,)).fetchone()
                return {"room": _live_view(room, owner)}

            token = command.get("id")
            if not isinstance(token, str) or not LIVE_TOKEN.fullmatch(token):
                raise ValueError("Приглашение не найдено.")
            room = db.execute("SELECT * FROM live_rooms WHERE token=?", (token,)).fetchone()
            if room is None:
                raise ValueError("Приглашение не найдено.")
            host, guest, status = room["host"], room["guest"], room["status"]
            member = owner in (host, guest)
            if not member and (status != "active" or guest is not None or op not in ("live_view", "live_join")):
                raise ValueError("Это приглашение уже закрыто.")
            saved = json.loads(room["saved"])
            if op == "live_view":
                if member and command.get("rev") == len(saved["moves"]) and command.get("status") == status:
                    return {"unchanged": True}
                return {"room": _live_view(room, owner, saved)}
            if op == "live_join" and member:
                return {"room": _live_view(room, owner, saved)}
            if status != "active":
                raise ValueError("Этот приём уже завершён.")
            if op == "live_join" and active:
                raise ValueError("Сначала завершите другой живой приём.")
            if op != "live_join" and command.get("rev") != len(saved["moves"]):
                raise StaleTurn("Приём уже продолжился. Показан последний ход.")
            if op == "live_cancel":
                status = "cancelled"
            else:
                session, rng, lines = miniapp_live.replay(token, host, guest, saved)
                if op == "live_join":
                    guest, action, reply = owner, "join", ""
                    saved["guest"] = name or "Клиент"
                else:
                    action = command.get("action")
                    if not isinstance(action, str) or action == "join":
                        raise ValueError("Действие недоступно.")
                    reply = miniapp_live.reply_text(command.get("text", "")) if action in ("said", "introduce") else ""
                lines.extend(miniapp_live.apply_move(session, rng, saved["moves"], owner, action, reply, client=saved.get("guest")))
                saved["moves"].append([action, owner == host, reply])
                if session.finished:
                    status = "done"
                    _credit(db, "mini-live", host, session.fee)
                result = miniapp_live.view(token, owner, host, guest, saved, status, session, lines)
            db.execute("UPDATE live_rooms SET guest=?, status=?, saved=? WHERE token=?",
                       (guest, status, json.dumps(saved, ensure_ascii=False), token))
            if status == "cancelled":
                return {"room": _live_view(db.execute("SELECT * FROM live_rooms WHERE token=?", (token,)).fetchone(), owner, saved)}
            return {"room": result}


def _credit(db, chat, owner, amount):
    db.execute("""INSERT INTO chat_balances VALUES (?, ?, ?, ?, ?, 0) ON CONFLICT(owner, chat) DO UPDATE SET
        balance=balance+excluded.balance, earned=earned+excluded.earned, lost=lost+excluded.lost""",
               (owner, chat, amount, max(amount, 0), max(-amount, 0)))


def _live_view(room, owner, saved=None):
    if saved is None:
        saved = json.loads(room["saved"])
    token, host, guest = room["token"], room["host"], room["guest"]
    session, _, lines = miniapp_live.replay(token, host, guest, saved)
    return miniapp_live.view(token, owner, host, guest, saved, room["status"], session, lines)
