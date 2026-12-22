"""Салон «Гуру»: Telegram-слой (флаг, личка, паузы, партия, зрители, таймаут, журнал)."""

from tests import test_smoke_imports  # noqa: F401  (env + моки до импорта handlers)

import asyncio
import random
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from core.settings import ADMIN_ID
from features import guru_wallets
from features.guru_wallets import WalletBook
from features.lab import events as lab_events
from features.lab import flags as lab_flags
from features.lab.events import EventLog, read_events
from features.lab.flags import ExperimentFlags
from games.guru import content as C
from games.guru import cert_art, daily, live, rules, salon, seance, textui
from handlers import guru_salon

CHAT = -100900
PLAYER = 501
WATCHER = 502


class MemoryRepository:
    def load(self):
        raise FileNotFoundError

    def save(self, value):
        pass


class FakeBot:
    def __init__(self):
        self.sent = []
        self.edits = []
        self.cleared = []
        self.actions = []
        self.albums = []
        self.photos = []
        self.media_edits = []
        self.photo_sends = 0
        self.scenes = []  # рисунки салона: отдельно, чтобы не мешать проверкам ладони, ауры и бумаг
        self._next_id = 1000

    async def send_message(self, chat_id, text, **kwargs):
        self._next_id += 1
        self.sent.append(SimpleNamespace(chat_id=chat_id, text=text, message_id=self._next_id, **kwargs))
        return SimpleNamespace(message_id=self._next_id)

    async def send_media_group(self, **kwargs):
        self.albums.append(SimpleNamespace(**kwargs))
        return [SimpleNamespace(photo=[SimpleNamespace(file_id=f"id{index}")]) for index in range(len(kwargs["media"]))]

    async def send_photo(self, **kwargs):
        self.photo_sends += 1
        self._next_id += 1
        photo = kwargs["photo"]
        if getattr(photo, "filename", None) == "salon.jpg" or (isinstance(photo, str) and photo.startswith("salon")):
            self.scenes.append(SimpleNamespace(message_id=self._next_id, **kwargs))
            return SimpleNamespace(message_id=self._next_id, photo=[SimpleNamespace(file_id=f"salon{len(self.scenes)}")])
        self.photos.append(SimpleNamespace(**kwargs))
        return SimpleNamespace(message_id=self._next_id, photo=[SimpleNamespace(file_id=f"palm{len(self.photos)}")])

    async def edit_message_text(self, **kwargs):
        self.edits.append(SimpleNamespace(**kwargs))
        for sent in self.sent:
            if sent.message_id == kwargs["message_id"] and sent.chat_id == kwargs["chat_id"]:
                sent.__dict__.update(kwargs)

    async def edit_message_media(self, **kwargs):
        self.media_edits.append(SimpleNamespace(**kwargs))
        photo = kwargs["media"].media
        record = SimpleNamespace(message_id=kwargs["message_id"], chat_id=kwargs["chat_id"], photo=photo)
        if getattr(photo, "filename", None) == "salon.jpg" or (isinstance(photo, str) and photo.startswith("salon")):
            self.scenes.append(record)
        else:
            self.photos.append(record)
        return SimpleNamespace(message_id=kwargs["message_id"], photo=[SimpleNamespace(file_id=f"media{len(self.media_edits)}")])

    async def edit_message_reply_markup(self, **kwargs):
        self.cleared.append(SimpleNamespace(**kwargs))

    async def send_chat_action(self, **kwargs):
        self.actions.append(SimpleNamespace(**kwargs))


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def flags(monkeypatch):
    instance = ExperimentFlags(MemoryRepository())
    instance.load()
    instance.enable(CHAT, "guru")
    instance.enable(PLAYER, "guru")  # личка игрока с ботом
    monkeypatch.setattr(lab_flags, "_flags", instance)
    return instance


@pytest.fixture
def events(monkeypatch, tmp_path):
    log = EventLog(tmp_path / "lab_events.jsonl")
    monkeypatch.setattr(lab_events, "_event_log", log)

    def read():
        return list(read_events(log.path)) if log.path.exists() else []

    return read


@pytest.fixture
def clock(monkeypatch):
    instance = Clock()
    monkeypatch.setattr(guru_salon, "_clock", instance)
    return instance


@pytest.fixture
def pauses(monkeypatch):
    recorded = []
    real_sleep = asyncio.sleep

    async def fake_sleep(seconds):
        recorded.append(seconds)
        await real_sleep(0)

    monkeypatch.setattr(guru_salon.asyncio, "sleep", fake_sleep)
    return recorded


@pytest.fixture
def bot(monkeypatch, flags, clock, pauses):
    monkeypatch.setattr(guru_salon, "_registry", rules.SessionRegistry())
    monkeypatch.setattr(guru_salon, "_rng", random.Random(3))
    monkeypatch.setattr(guru_salon, "_reports", {})
    monkeypatch.setattr(guru_salon, "_closed_dialogs", {})
    monkeypatch.setattr(guru_salon, "_card_file_ids", {})
    # Настоящий рисунок салона проверяет test_guru_salon_art: здесь он только замедлял бы каждую партию.
    monkeypatch.setattr(guru_salon.salon_art, "render", lambda items, client, gifts: b"\xff\xd8salon")
    return FakeBot()


@pytest.fixture(autouse=True)
def wallets(monkeypatch):
    book = WalletBook(MemoryRepository())
    book.load()
    monkeypatch.setattr(guru_wallets, "_wallets", book)
    return book


def user(user_id, name="Зоя"):
    return SimpleNamespace(id=user_id, first_name=name, username=None)


def message(bot, text, user_id=PLAYER, chat_id=CHAT):
    replies = []
    markups = []

    async def reply(answer, **kwargs):
        replies.append(answer)
        markups.append(kwargs.get("reply_markup"))

    return SimpleNamespace(
        text=text,
        chat=SimpleNamespace(id=chat_id, type="private" if chat_id > 0 else "supergroup"),
        from_user=user(user_id, "Зоя" if user_id == PLAYER else "Гоша"),
        bot=bot,
        message_id=1,
        message_thread_id=None,
        is_topic_message=False,
        reply=reply,
        replies=replies,
        markups=markups,
    )


def callback(bot, data, user_id=PLAYER, message_id=None, chat_id=CHAT):
    answers = []

    async def answer(text=None, **kwargs):
        answers.append(text)

    return SimpleNamespace(
        data=data,
        from_user=user(user_id, "Зоя" if user_id == PLAYER else "Гоша"),
        message=SimpleNamespace(chat=SimpleNamespace(id=chat_id), message_id=message_id, message_thread_id=None),
        bot=bot,
        answer=answer,
        answers=answers,
    )


def current(chat_id=CHAT):
    return guru_salon._registry.get(chat_id)


def press(bot, action, user_id=PLAYER, chat_id=CHAT):
    session = current(chat_id)
    data = textui.encode(rules.build_view(session), action)
    query = callback(bot, data, user_id=user_id, message_id=session.message_id, chat_id=chat_id)
    asyncio.run(guru_salon.salon_callback(query))
    return query


def first_action(prefix, chat_id=CHAT):
    return next(a.id for a in rules.available_actions(current(chat_id)) if a.id.startswith(prefix))


def serve_client(bot, chat_id=CHAT, confidence="maybe"):
    press(bot, "c:stop", chat_id=chat_id)
    press(bot, "go", chat_id=chat_id)
    for phase in ("who", "what", "when"):
        press(bot, first_action(f"s:{phase}:", chat_id), chat_id=chat_id)
    press(bot, f"a:{confidence}", chat_id=chat_id)


def next_client(bot, chat_id=CHAT):
    if current(chat_id) is not None:
        press(bot, "next", chat_id=chat_id)


def play_shift(bot, chat_id=CHAT):
    for _ in range(3):
        serve_client(bot, chat_id=chat_id)
        next_client(bot, chat_id=chat_id)


def start(bot, user_id=PLAYER, chat_id=CHAT):
    msg = message(bot, "Гуру", user_id=user_id, chat_id=chat_id)
    asyncio.run(guru_salon.start_salon(msg))
    return msg


def names(records):
    return [record["event"] for record in records]


# --- флаг эксперимента и команды --------------------------------------------

def _accepts(observer, event):
    return any(asyncio.run(handler.check(event))[0] for handler in observer.handlers)


def test_salon_is_open_in_every_chat_without_flag(flags):
    bot = FakeBot()
    flags.disable(CHAT, "guru")
    assert _accepts(guru_salon.router.message, message(bot, "гуру"))
    assert _accepts(guru_salon.router.message, message(bot, "гуру", chat_id=-1))
    assert _accepts(guru_salon.router.callback_query, callback(bot, "guru:abc:0:go", chat_id=-1))


@pytest.mark.parametrize("text", ["гуру", "  ГУРУ ", "гуру стоп", "Гуру  КАССА"])
def test_commands_match(flags, text):
    assert _accepts(guru_salon.router.message, message(FakeBot(), text))


@pytest.mark.parametrize("text", ["гуру лаб", "салон", "гурух", "лаба вкл гуру", None])
def test_other_text_passes_through(flags, text):
    assert not _accepts(guru_salon.router.message, message(FakeBot(), text))


def test_router_is_registered_before_dialog():
    from handlers import ROUTERS, dialog

    assert ROUTERS.index(guru_salon.router) < ROUTERS.index(dialog.router)


@pytest.mark.parametrize("text", ["гуру лавка", "Гуру  МАГАЗИН"])
def test_shop_command_matches(flags, text):
    assert _accepts(guru_salon.router.message, message(FakeBot(), text))


def open_shop(bot, user_id=PLAYER):
    msg = message(bot, "гуру лавка", user_id=user_id)
    asyncio.run(guru_salon.show_shop(msg))
    return bot.sent[-1]


def buy(bot, item, user_id=PLAYER, owner=PLAYER):
    query = callback(bot, textui.buy_data(item, owner), user_id=user_id, message_id=77)
    asyncio.run(guru_salon.salon_callback(query))
    return query


def test_shop_lists_goods_and_buttons(bot, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 3000)
    shop = open_shop(bot)
    assert "Лавка салона мадам Зоя" in shop.text and "3 000 ₽" in shop.text and shop.reply_to_message_id == 1
    assert "Чай с чабрецом" in shop.text
    buttons = [button for row in shop.reply_markup.inline_keyboard for button in row]
    goods = [button for button in buttons if textui.parse(button.callback_data).kind == "buy"]
    assert len(goods) == len(salon.ITEMS) and all(len(b.callback_data.encode()) <= 64 for b in buttons)
    assert buttons[-1].text == textui.NAV_MENU, "из лавки можно вернуться в меню в том же сообщении"


def test_buying_takes_money_and_updates_the_shop(bot, events, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 5000)
    query = buy(bot, "tea")
    wallet = wallets.get(CHAT, PLAYER)
    assert wallet.balance == 2000 and wallet.items == ["tea"] and wallet.spent == 3000 and wallet.lost == 0
    assert "Чай с чабрецом" in query.answers[0]
    edit = bot.edits[-1]
    assert edit.message_id == 77 and "2 000 ₽" in edit.text and "✅" in edit.text
    assert all(b.callback_data != textui.buy_data("tea", PLAYER) for row in edit.reply_markup.inline_keyboard for b in row)
    (announcement,) = bot.scenes
    assert announcement.chat_id == CHAT and announcement.photo.filename == "salon.jpg", "покупку видно: салон с новой вещью"
    assert "Мадам Зоя купила чай с чабрецом" in announcement.caption and "2 000 ₽" in announcement.caption
    assert bot.sent == [] and announcement.parse_mode is None
    record = events()[-1]
    assert record["event"] == "purchase" and record["data"]["item"] == "tea" and record["data"]["price"] == 3000


def test_failed_purchase_announcement_keeps_the_purchase(bot, wallets, monkeypatch):
    from aiogram.exceptions import TelegramForbiddenError

    async def refuse(*args, **kwargs):
        raise TelegramForbiddenError(method=None, message="muted")

    monkeypatch.setattr(bot, "send_message", refuse)
    monkeypatch.setattr(bot, "send_photo", refuse)
    wallets.apply(CHAT, PLAYER, "Зоя", 5000)
    buy(bot, "tea")
    assert wallets.get(CHAT, PLAYER).items == ["tea"]


def test_purchase_is_announced_by_text_when_the_salon_cannot_be_drawn(bot, wallets, monkeypatch):
    def fail(items, client, gifts):
        raise OSError("шрифт потерялся")

    monkeypatch.setattr(guru_salon.salon_art, "render", fail)
    wallets.apply(CHAT, PLAYER, "Зоя", 5000)
    buy(bot, "tea")
    assert bot.scenes == [] and "Мадам Зоя купила чай с чабрецом" in bot.sent[-1].text


def test_refused_purchase_is_not_announced(bot, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 100)
    buy(bot, "tea")
    assert bot.sent == []


@pytest.mark.parametrize("text", ["гуру салон", "Гуру  САЛОНЫ", "гуру мой салон"])
def test_salon_command_matches(flags, text):
    assert _accepts(guru_salon.router.message, message(FakeBot(), text))


def test_salons_show_what_players_own_and_what_it_gives(bot, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 9000)
    wallets.apply(CHAT, WATCHER, "Гоша", 500)
    buy(bot, "zina")
    msg = message(bot, "гуру салоны", user_id=WATCHER)
    asyncio.run(guru_salon.show_salons(msg))
    text = bot.sent[-1].text
    assert "Зоя" in text and "🚪" in text and "скептиков вдвое меньше" in text
    assert "Твой салон" not in text, "своего салона у Гоши пока нет"


def test_own_salon_is_a_picture_with_what_is_bought(bot, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 9000)
    buy(bot, "zina")
    wallets.add_gift(CHAT, PLAYER, "Зоя", "granny")
    bot.scenes.clear()
    asyncio.run(guru_salon.show_salon(message(bot, "гуру салон")))
    (picture,) = bot.scenes
    assert "Салон мадам Зоя" in picture.caption and "Кабинет в подвале · куплено 1 из" in picture.caption
    assert "скептиков вдвое меньше" in picture.caption and "🥒 банка огурцов" in picture.caption
    assert labels_of(picture) == [textui.MENU_SHOP, textui.MENU_SHELF, textui.MENU_SALONS, textui.MENU_SALON]
    asyncio.run(guru_salon.show_salon(message(bot, "гуру салон")))
    assert bot.scenes[-1].photo == "salon1" and "salon:-:zina:granny" in guru_salon._card_file_ids, "тот же салон второй раз не рисуем"


def test_empty_salon_is_still_shown(bot, wallets):
    asyncio.run(guru_salon.show_salon(message(bot, "гуру салон")))
    (picture,) = bot.scenes
    assert "Каморка за гаражами" in picture.caption and "гуру лавка" in picture.caption and "Полка для подарков пуста" in picture.caption


def test_salon_command_in_reply_shows_that_players_salon(bot, wallets):
    wallets.apply(CHAT, WATCHER, "Гоша", 9000)
    buy(bot, "tea", user_id=WATCHER, owner=WATCHER)
    bot.scenes.clear()
    msg = message(bot, "гуру салон")
    msg.reply_to_message = SimpleNamespace(from_user=user(WATCHER, "Гоша"))
    asyncio.run(guru_salon.show_salon(msg))
    (picture,) = bot.scenes
    assert "Салон мадам Гоша" in picture.caption and "🫖" in picture.caption and "гуру лавка" not in picture.caption


def test_salon_falls_back_to_text_without_pictures(bot, wallets, monkeypatch):
    from aiogram.exceptions import TelegramForbiddenError

    async def refuse(**kwargs):
        raise TelegramForbiddenError(method=None, message="no photos")

    monkeypatch.setattr(bot, "send_photo", refuse)
    asyncio.run(guru_salon.show_salon(message(bot, "гуру салон")))
    assert "Салон мадам Зоя" in bot.sent[-1].text and bot.sent[-1].reply_markup is not None


@pytest.mark.parametrize("text", ["гуру полка", "Гуру  ПОДАРКИ"])
def test_shelf_command_matches(flags, text):
    assert _accepts(guru_salon.router.message, message(FakeBot(), text))


def test_shelf_command_tells_the_story_of_every_gift(bot, wallets):
    wallets.add_gift(CHAT, PLAYER, "Зоя", "granny")
    asyncio.run(guru_salon.show_shelf(message(bot, "гуру полка")))
    (shelf,) = bot.sent
    assert shelf.text.startswith("🎁 Полка мадам Зоя: 1 из 10") and shelf.reply_to_message_id == 1
    assert "🥒 Банка огурцов · от бабушки" in shelf.text and salon.GIFTS["granny"].story in shelf.text
    assert shelf.text.count("ещё не подарили") == 9 and "бинокль" not in shelf.text, "чего нет на полке, то не названо"
    assert bot.scenes == [], "полка — текст: истории в подпись к рисунку не влезут"
    assert labels_of(shelf) == [textui.MENU_SHOP, textui.MENU_WALLET, textui.MENU_SALONS, textui.MENU_SALON, textui.NAV_MENU]


def test_empty_shelf_is_still_shown(bot, wallets):
    asyncio.run(guru_salon.show_shelf(message(bot, "гуру полка")))
    assert "Полка мадам Зоя: 0 из 10" in bot.sent[-1].text and textui.SHELF_HINT in bot.sent[-1].text


def test_shelf_command_in_reply_shows_that_players_shelf(bot, wallets):
    wallets.add_gift(CHAT, PLAYER, "Зоя", "granny")
    wallets.add_gift(CHAT, WATCHER, "Гоша", "tycoon")
    msg = message(bot, "гуру полка")
    msg.reply_to_message = SimpleNamespace(from_user=user(WATCHER, "Гоша"))
    asyncio.run(guru_salon.show_shelf(msg))
    assert "Полка мадам Гоша: 1 из 10" in bot.sent[-1].text and "🪙 Золотой слиток" in bot.sent[-1].text
    assert "Банка огурцов" not in bot.sent[-1].text


def test_shelf_command_in_reply_to_a_bot_or_to_oneself_shows_own_shelf(bot, wallets):
    wallets.add_gift(CHAT, PLAYER, "Зоя", "granny")
    for author in (SimpleNamespace(id=999, is_bot=True, first_name="Бот", username=None), user(PLAYER)):
        msg = message(bot, "гуру полка")
        msg.reply_to_message = SimpleNamespace(from_user=author)
        asyncio.run(guru_salon.show_shelf(msg))
        assert "Полка мадам Зоя: 1 из 10" in bot.sent[-1].text


def test_cannot_buy_twice_or_without_money(bot, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 3000)
    buy(bot, "tea")
    assert "уже стоит" in buy(bot, "tea").answers[0]
    assert "Не хватает 18 000 ₽" in buy(bot, "reviews").answers[0]
    assert wallets.get(CHAT, PLAYER).items == ["tea"] and wallets.get(CHAT, PLAYER).balance == 0


def test_strangers_cannot_buy_from_someone_elses_shop(bot, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 5000)
    wallets.apply(CHAT, WATCHER, "Гоша", 5000)
    query = buy(bot, "tea", user_id=WATCHER, owner=PLAYER)
    assert "чужая лавка" in query.answers[0] and wallets.get(CHAT, WATCHER).items == [] and wallets.get(CHAT, PLAYER).items == []


def test_purchases_work_in_the_next_shift(bot, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 50000)
    buy(bot, "tea")
    buy(bot, "reviews")
    start(bot)
    session = current()
    assert session.client.satisfaction >= rules.SATISFACTION_START + 10 and session.clients_total == 4
    intro = next(m.text for m in bot.sent if "открывает салон" in m.text)
    assert "🫖" in intro and "Кабинет в подвале" in intro


def test_purchases_work_in_live_reception(bot, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 50000)
    buy(bot, "ball")
    start_live(bot)
    assert current().readings_left == live.LIVE_READINGS + 1


@pytest.mark.parametrize("text", ["гуру лаб", "гуру лаб приём", "гуру лаб касса", "гуру лаб стоп"])
def test_old_lab_commands_are_gone(flags, text):
    assert not _accepts(guru_salon.router.message, message(FakeBot(), text))


@pytest.mark.parametrize("text", ["гуру", "гуру приём", "гуру прием", "гуру касса", "гуру стоп"])
def test_short_commands_are_not_taken_by_earlier_routers(text):
    """«Гуру» — короткое слово: роутер, стоящий раньше, не должен забрать команду себе."""
    from datetime import datetime, timezone

    from aiogram import types

    from handlers import ROUTERS

    update = types.Message(
        message_id=1,
        date=datetime.now(timezone.utc),
        chat=types.Chat(id=CHAT, type="supergroup", title="чат"),
        from_user=types.User(id=PLAYER, is_bot=False, first_name="Зоя"),
        text=text,
    )
    earlier = ROUTERS[:ROUTERS.index(guru_salon.router)]
    taken = [
        f"{router.name}.{handler.callback.__name__}"
        for router in earlier
        for handler in router.message.handlers
        if asyncio.run(handler.check(update, bot=FakeBot()))[0]
    ]
    assert taken == []


def test_works_in_private_chat_with_the_bot(bot, events):
    assert _accepts(guru_salon.router.message, message(bot, "гуру", chat_id=PLAYER))
    start(bot, chat_id=PLAYER)
    play_shift(bot, chat_id=PLAYER)
    assert current(PLAYER) is None
    assert names(events())[0] == "start" and names(events())[-1] == "finish"


# --- партия и паузы ---------------------------------------------------------

def test_start_combines_intro_and_story_in_one_panel(bot, events, pauses):
    start(bot)

    session = current()
    assert session.host.user_id == PLAYER
    (panel,) = bot.sent
    assert "открывает салон" in panel.text and "легенды салона" in panel.text and panel.parse_mode == "HTML"
    (arrival,) = bot.scenes
    assert arrival.photo.filename == "salon.jpg" and arrival.disable_notification is True
    assert "<b>Клиент 1 из 3</b>" in panel.text and "<i>🚪" in panel.text
    assert panel.text.count("<blockquote>—") == len(session.client.story.told)
    assert session.message_id == panel.message_id and "Что уточнить" in panel.text
    assert {"📜 Диалог", textui.MENU_SALON} <= set(labels_of(panel))
    assert pauses == [] and bot.actions == []
    (record,) = events()
    assert record["event"] == "start" and record["data"]["via"] == "command" and record["data"]["rules"] == rules.RULES_VERSION


def test_client_arrives_by_text_when_the_salon_cannot_be_shown(bot, events, monkeypatch):
    from aiogram.exceptions import TelegramForbiddenError

    async def refuse(**kwargs):
        raise TelegramForbiddenError(method=None, message="no photos")

    monkeypatch.setattr(bot, "send_photo", refuse)
    start(bot)
    (panel,) = bot.sent
    assert "<b>Клиент 1 из 3</b>" in panel.text and panel.parse_mode == "HTML"
    assert panel.text.count("<blockquote>—") == len(current().client.story.told) and panel.reply_markup is not None


def test_salon_picture_shows_what_the_player_owns(bot, events, wallets, monkeypatch):
    drawn = []
    monkeypatch.setattr(guru_salon.salon_art, "render", lambda items, client, gifts: drawn.append((items, client, gifts)) or b"\xff\xd8salon")
    wallets.apply(CHAT, PLAYER, "Зоя", 9000)
    buy(bot, "tea")
    wallets.add_gift(CHAT, PLAYER, "Зоя", "granny")
    start(bot)
    assert drawn[-1] == (("tea",), current().client.kind.key, ("granny",))


def test_names_from_the_messenger_cannot_break_the_markup(bot, events):
    asyncio.run(guru_salon.start_live_reception(message(bot, "гуру приём")))
    query = callback(bot, textui.encode(live.build_view(current()), "join"), user_id=WATCHER, message_id=current().message_id)
    query.from_user.first_name = "<b>Гоша</b> & Ко"
    asyncio.run(guru_salon.salon_callback(query))
    (sit,) = bot.scenes
    assert "&lt;b&gt;Гоша&lt;/b&gt; &amp; Ко" in bot.sent[-1].text and bot.sent[-1].parse_mode == "HTML"
    assert sit.photo.filename == "salon.jpg", "в живом приёме тоже виден салон мадам"


def test_question_reuses_panel_without_pauses(bot, events, pauses):
    start(bot)
    session = current()
    old = session.message_id
    pauses.clear()
    question = session.client.story.questions[0]

    press(bot, f"c:{question.id}")

    assert bot.cleared == [] and pauses == [] and len(bot.sent) == 1
    reply = bot.sent[-1]
    assert f"— Ты: «{question.label}»" in reply.text and reply.reply_markup is not None
    assert session.message_id == reply.message_id == old
    record = events()[-1]
    assert record["event"] == "action" and record["data"]["kind"] == "question"


def test_divination_edits_ritual_into_omen(bot, events, pauses):
    start(bot)
    press(bot, "c:stop")
    pauses.clear()
    sent_before = len(bot.sent)

    press(bot, "m:horoscope")

    assert len(bot.sent) == sent_before
    edit = bot.edits[-1]
    assert edit.message_id == bot.sent[-1].message_id and "Совет звёзд" in edit.text and "Что озвучить" in edit.text
    assert edit.reply_markup is not None and pauses == []
    assert current().message_id == bot.sent[-1].message_id
    assert bot.albums == [] and bot.photos == []


def test_palm_sends_picture_then_text_with_buttons(bot, events):
    start(bot)
    press(bot, "c:stop")
    sent_before = len(bot.sent)

    press(bot, "m:palm")

    (photo,) = bot.photos
    assert photo.chat_id == CHAT and photo.photo.filename == "palm.jpg" and photo.photo.data[:2] == b"\xff\xd8"
    assert len(bot.sent) == sent_before and bot.photo_sends == 1
    text = bot.sent[-1]
    assert "Ладонь" in text.text and "Что озвучить" in text.text and text.reply_markup is not None
    assert current().message_id == text.message_id


def test_energy_sends_aura_picture_then_text_with_buttons(bot, events):
    start(bot)
    press(bot, "c:stop")
    sent_before = len(bot.sent)

    press(bot, "m:energy")

    (photo,) = bot.photos
    assert photo.chat_id == CHAT and photo.photo.filename == "aura.jpg" and photo.photo.data[:2] == b"\xff\xd8"
    assert len(bot.sent) == sent_before and bot.photo_sends == 1
    text = bot.sent[-1]
    assert "🌀" in text.text and "Что озвучить" in text.text and text.reply_markup is not None


def test_palm_is_drawn_once_per_combination(bot, events):
    start(bot)
    press(bot, "c:stop")
    offered = ("love", "work", "money")
    drawn = []
    painter = lambda marks: drawn.append(marks) or b"jpeg"
    asyncio.run(guru_salon._illustration(bot, current(), "palm:love+money+work", painter, (offered,), "palm.jpg"))
    asyncio.run(guru_salon._illustration(bot, current(), "palm:love+money+work", painter, (tuple(reversed(offered)),), "palm.jpg"))
    assert drawn == [offered] and len(bot.photos) == 1 and bot.photo_sends == 1


def test_palm_failure_does_not_stop_the_game(bot, events, monkeypatch):
    from aiogram.exceptions import TelegramForbiddenError

    async def refuse(**kwargs):
        raise TelegramForbiddenError(method=None, message="no photos")

    monkeypatch.setattr(bot, "send_photo", refuse)
    start(bot)
    press(bot, "c:stop")
    press(bot, "m:palm")
    assert current().client.phase == "interpret" and bot.sent[-1].reply_markup is not None


def test_broken_palm_drawing_does_not_stop_the_game(bot, events, monkeypatch):
    def fail(lines):
        raise OSError("шрифт потерялся")

    monkeypatch.setattr(guru_salon.palm_art, "render", fail)
    start(bot)
    press(bot, "c:stop")
    press(bot, "m:palm")
    assert bot.photos == [] and current().client.phase == "interpret" and bot.sent[-1].reply_markup is not None


def test_tarot_replaces_illustration_with_a_single_spread(bot, events, pauses):
    start(bot)
    press(bot, "c:stop")
    sent_before = len(bot.sent)

    press(bot, "m:tarot")

    assert bot.albums == [] and bot.photos[-1].photo.filename == "spread.jpg"
    assert len(bot.sent) == sent_before and bot.photo_sends == 1
    text = bot.sent[-1]
    assert "Расклад" in text.text and "Что озвучить" in text.text and text.reply_markup is not None
    assert current().message_id == text.message_id


def test_tarot_pictures_are_uploaded_once(bot, events):
    start(bot)
    press(bot, "c:stop")
    press(bot, "m:tarot")
    key = current().dialog.media_key
    assert key.startswith("spread:") and key in guru_salon._card_file_ids
    old = len(bot.media_edits)
    asyncio.run(guru_salon._illustration(bot, current(), key, lambda: pytest.fail("должен использоваться кэш"), (), "spread.jpg"))
    assert len(bot.media_edits) == old


def test_first_upload_remembers_file_ids(bot, events):
    start(bot)
    press(bot, "c:stop")
    press(bot, "m:tarot")
    assert len([key for key in guru_salon._card_file_ids if key.startswith("spread:")]) == 1


def test_failed_album_does_not_stop_the_reading(bot, events, monkeypatch):
    from aiogram.exceptions import TelegramForbiddenError

    async def refuse(**kwargs):
        raise TelegramForbiddenError(method=None, message="no media rights")

    monkeypatch.setattr(bot, "edit_message_media", refuse)
    start(bot)
    press(bot, "c:stop")
    press(bot, "m:tarot")
    assert current() is not None and current().client.phase == "interpret"
    assert "Расклад" in bot.sent[-1].text and bot.sent[-1].reply_markup is not None


def test_voiced_interpretation_shows_reaction_and_status(bot, events):
    start(bot)
    press(bot, "c:stop")
    press(bot, "m:tarot")
    tag = current().client.pending.offered[0]

    press(bot, f"i:{tag}")

    reply = bot.sent[-1]
    assert "— Ты:" in reply.text and reply.text.count("\n") >= 2
    record = events()[-1]
    assert record["data"]["kind"] == "reading" and record["data"]["voiced"] == tag


def test_constructor_edits_one_message(bot, events):
    start(bot)
    press(bot, "c:stop")
    press(bot, "go")
    constructor = current().message_id
    sent_before = len(bot.sent)

    press(bot, first_action("s:who:"))
    press(bot, first_action("s:what:"))

    assert len(bot.sent) == sent_before
    assert bot.edits[-1].message_id == constructor and "Когда?" in bot.edits[-1].text


def test_full_party_logs_everything(bot, events, clock):
    start(bot)
    session = current()
    for _ in range(3):
        clock.now += 60
        serve_client(bot)
        next_client(bot)

    records = events()
    kinds = names(records)
    assert kinds[0] == "start" and kinds[-1] == "finish" and kinds.count("client_reveal") == 3
    assert {record["session"] for record in records} == {session.session_id}
    finish = records[-1]["data"]
    for key in ("max_streak", "legend_left", "hits", "partials", "misses", "exposures", "methods_used", "duration_s"):
        assert key in finish
    summary = bot.photos[-1]
    assert summary.photo.filename == "guru.jpg" and summary.photo.data[:2] == b"\xff\xd8", "итог смены приходит дипломом"
    assert "Хотите ещё одну смену?" in bot.sent[-1].text
    labels = labels_of(bot.sent[-1])
    assert labels == [textui.AGAIN_YES, textui.MENU_LIVE, textui.MENU_CARD, textui.AGAIN_NO, textui.MENU_SALON, "📜 Диалог"]
    assert len(bot.sent) == 1 and bot.photo_sends == 1


def test_client_result_offers_report_and_next(bot, events):
    start(bot)
    serve_client(bot)
    session = current()
    assert session is not None and session.client.phase == "done"
    result = bot.sent[-1]
    labels = [button.text for row in result.reply_markup.inline_keyboard for button in row]
    assert labels == [textui.REPORT_BUTTON, "🚪 Следующий клиент", "📜 Диалог", textui.MENU_SALON]
    assert "📜" in result.text and "Легенда" in result.text and "Разбор" not in result.text


def test_report_button_shows_details_once(bot, events):
    start(bot)
    session = current()
    serve_client(bot)
    data = textui.report_data(session.session_id, 0)

    first = callback(bot, data, user_id=WATCHER, message_id=55)
    asyncio.run(guru_salon.salon_callback(first))
    assert "📋 Разбор приёма" in bot.sent[-1].text and bot.sent[-1].reply_to_message_id == 55

    second = callback(bot, data, message_id=55)
    asyncio.run(guru_salon.salon_callback(second))
    assert "уже показан" in second.answers[0]


def test_next_client_arrives_on_button(bot, events):
    start(bot)
    serve_client(bot)
    first_story = current().client.story.id
    press(bot, "next")
    assert current().client.story.id != first_story and current().client.phase == "clarify"
    assert "<b>Клиент 2 из 3</b>" in bot.sent[-1].text and len(bot.sent) == 1 and bot.photo_sends == 1


def test_spectator_cannot_play_but_is_counted(bot, events):
    start(bot)
    step = current().step
    query = press(bot, "c:stop", user_id=WATCHER)
    assert "мадам Зоя" in query.answers[0] and current().step == step
    assert names(events()) == ["start", "spectator"] and events()[-1]["user_id"] == WATCHER


def test_double_click_plays_once(bot, events):
    start(bot)
    session = current()
    question = session.client.story.questions[0]
    data = textui.encode(rules.build_view(session), f"c:{question.id}")
    first = callback(bot, data, message_id=session.message_id)
    second = callback(bot, data, message_id=session.message_id)
    asyncio.run(guru_salon.salon_callback(first))
    asyncio.run(guru_salon.salon_callback(second))
    assert names(events()) == ["start", "action"]
    assert second.answers == ["Эта кнопка уже не работает."]


def test_second_salon_in_chat_is_rejected(bot, events):
    start(bot)
    start(bot, user_id=WATCHER)
    assert current().host.user_id == PLAYER and "занят" in bot.sent[-1].text
    assert events()[-1]["event"] == "start_rejected"


def test_replay_yes_starts_new_party_and_no_closes(bot, events):
    start(bot)
    old = current().session_id
    play_shift(bot)

    yes = callback(bot, textui.again_data(old, "yes"), user_id=WATCHER)
    asyncio.run(guru_salon.salon_callback(yes))
    assert current().host.user_id == WATCHER
    answer, started = events()[-2:]
    assert answer["event"] == "replay_answer" and answer["data"]["answer"] == "yes"
    assert started["data"]["via"] == "replay" and started["data"]["previous"] == old

    no = callback(bot, textui.again_data(old, "no"), message_id=77)
    asyncio.run(guru_salon.salon_callback(no))
    assert events()[-1]["data"]["answer"] == "no" and bot.cleared[-1].message_id == 77


# --- брошенные партии -------------------------------------------------------

def test_idle_salon_is_abandoned_after_fifteen_minutes(bot, events, clock):
    start(bot)
    press(bot, "c:stop")
    session = current()

    clock.now += rules.IDLE_TIMEOUT_S - 1
    assert asyncio.run(guru_salon.sweep_idle_salons(bot)) == 0
    clock.now += 1
    assert asyncio.run(guru_salon.sweep_idle_salons(bot)) == 1

    assert current() is None
    record = events()[-1]
    assert record["event"] == "abandon" and record["session"] == session.session_id
    data = record["data"]
    assert data["reason"] == "timeout" and data["idle_s"] == 900 and data["phase"] == "divine"
    assert bot.cleared[-1].message_id == session.message_id
    assert textui.ABANDON_NOTES["timeout"] in bot.sent[-1].text and "брошен" in bot.sent[-1].text


def test_old_buttons_do_nothing_after_timeout(bot, events, clock):
    start(bot)
    session = current()
    data = textui.encode(rules.build_view(session), "c:stop")
    clock.now += rules.IDLE_TIMEOUT_S
    asyncio.run(guru_salon.sweep_idle_salons(bot))
    query = callback(bot, data, message_id=session.message_id)
    asyncio.run(guru_salon.salon_callback(query))
    assert query.answers == ["Эта кнопка уже не работает."]
    assert names(events()) == ["start", "abandon"]


def test_stop_during_rendering_interrupts_the_story(bot, events, monkeypatch):
    start_session = None

    real_thread = asyncio.to_thread

    async def stop_midway(painter, *args):
        nonlocal start_session
        session = current()
        if session is not None and painter is guru_salon.salon_art.render:
            start_session = session
            await guru_salon.stop_salon(message(bot, "гуру стоп"))
        return await real_thread(painter, *args)

    monkeypatch.setattr(guru_salon.asyncio, "to_thread", stop_midway)
    start(bot)

    assert current() is None and start_session is not None
    assert not any(start_session.client.story.told[-1] in m.text for m in bot.sent)
    assert names(events()) == ["start", "abandon"]


def test_start_over_expired_salon_abandons_it_first(bot, events, clock):
    start(bot)
    old = current()
    clock.now += rules.IDLE_TIMEOUT_S + 5
    start(bot, user_id=WATCHER)
    assert current().host.user_id == WATCHER
    assert names(events()) == ["start", "abandon", "start"] and events()[1]["session"] == old.session_id


def test_player_can_quit(bot, events):
    start(bot)
    asyncio.run(guru_salon.stop_salon(message(bot, "гуру стоп")))
    assert current() is None and events()[-1]["data"]["reason"] == "quit"
    assert textui.ABANDON_NOTES["quit"] in bot.sent[-1].text


def test_only_player_or_admin_can_quit(bot, events):
    start(bot)
    stranger = message(bot, "гуру стоп", user_id=WATCHER)
    asyncio.run(guru_salon.stop_salon(stranger))
    assert current() is not None and "только мадам Зоя" in stranger.replies[0]
    asyncio.run(guru_salon.stop_salon(message(bot, "гуру стоп", user_id=ADMIN_ID)))
    assert current() is None


def test_quit_without_salon(bot, events):
    msg = message(bot, "гуру стоп")
    asyncio.run(guru_salon.stop_salon(msg))
    assert "и так закрыт" in msg.replies[0] and events() == []


def test_shutdown_logs_unfinished_parties(bot, events):
    start(bot)
    session = current()

    async def run_and_stop():
        task = asyncio.ensure_future(guru_salon.guru_salon_timeout_loop(bot, interval=3600))
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run_and_stop())
    record = events()[-1]
    assert current() is None and record["session"] == session.session_id and record["data"]["reason"] == "restart"


def test_failed_send_does_not_leave_zombie_salon(bot, events, monkeypatch):
    from aiogram.exceptions import TelegramForbiddenError

    async def refuse(*args, **kwargs):
        raise TelegramForbiddenError(method=None, message="bot was kicked")

    monkeypatch.setattr(bot, "send_message", refuse)
    start(bot)
    assert current() is None
    assert names(events()) == ["start", "abandon"] and events()[-1]["data"]["reason"] == "send_failed"


def test_failed_send_mid_game_abandons_instead_of_hanging(bot, events, monkeypatch):
    from aiogram.exceptions import TelegramForbiddenError

    start(bot)

    async def refuse(*args, **kwargs):
        raise TelegramForbiddenError(method=None, message="bot was kicked")

    monkeypatch.setattr(bot, "edit_message_text", refuse)
    press(bot, "c:stop")
    assert current() is None and events()[-1]["data"]["reason"] == "send_failed"


# --- касса -------------------------------------------------------------------

def test_money_is_booked_after_each_client(bot, events, wallets):
    start(bot)
    session = current()
    serve_client(bot, confidence="maybe")
    assert wallets.balance(CHAT, PLAYER) == session.reports[0].fee == session.money


def test_shift_starts_with_the_saved_wallet(bot, events, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 4200)
    start(bot)
    assert current().wallet_start == 4200 and "В кассе: 4 200 ₽" in bot.sent[0].text


def test_abandoned_shift_keeps_what_was_earned(bot, events, wallets):
    start(bot)
    serve_client(bot, confidence="maybe")
    earned = wallets.balance(CHAT, PLAYER)
    asyncio.run(guru_salon.stop_salon(message(bot, "гуру стоп")))
    assert wallets.balance(CHAT, PLAYER) == earned


def test_confident_miss_takes_money_away(bot, events, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 10000)
    start(bot)
    session = current()
    client = session.client
    for slot in ("who", "what", "when"):
        client.truth[slot] = client.options[slot][1]  # игрок жмёт первые кнопки — мимо
    serve_client(bot, confidence="see")
    report = session.reports[0]
    assert report.fee < 0 and wallets.balance(CHAT, PLAYER) == 10000 + report.fee
    assert wallets.get(CHAT, PLAYER).lost == -report.fee


def test_wallet_command_shows_table(bot, events, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 1500)
    wallets.apply(CHAT, WATCHER, "Гоша", -300)
    assert _accepts(guru_salon.router.message, message(bot, "гуру касса"))
    msg = message(bot, "гуру касса", user_id=WATCHER)
    asyncio.run(guru_salon.show_wallets(msg))
    table = bot.sent[-1].text
    assert "1. Зоя — 1 500 ₽" in table and "Твоя касса: −300 ₽" in table


# --- живой приём --------------------------------------------------------------

def start_live(bot, user_id=PLAYER, chat_id=CHAT):
    msg = message(bot, "гуру приём", user_id=user_id, chat_id=chat_id)
    asyncio.run(guru_salon.start_live_reception(msg))
    return msg


def press_live(bot, action, user_id):
    session = current()
    data = textui.encode(live.build_view(session), action)
    query = callback(bot, data, user_id=user_id, message_id=session.message_id)
    asyncio.run(guru_salon.salon_callback(query))
    return query


def answer_intake(bot, user_id=WATCHER):
    for action in ("q:love", "q:tax", "q:hope"):
        press_live(bot, action, user_id)


def seat_live(bot, user_id=WATCHER):
    press_live(bot, "join", user_id)
    answer_intake(bot, user_id)


def voice_live(bot):
    press_live(bot, "pair:ha", PLAYER)
    press_live(bot, "r:t1", PLAYER)
    press_live(bot, "say:idea", PLAYER)
    press_live(bot, "feedback:yes", WATCHER)


def predict_live(bot):
    press_live(bot, "go", PLAYER)
    press_live(bot, "f:terms", PLAYER)


@pytest.mark.parametrize("text", ["гуру приём", "Гуру  ПРИЕМ"])
def test_live_command_matches(flags, text):
    assert _accepts(guru_salon.router.message, message(FakeBot(), text))


def test_live_needs_a_group(bot, events):
    msg = start_live(bot, chat_id=PLAYER)
    assert current(PLAYER) is None and "второй человек" in msg.replies[0] and events() == []


def test_live_open_call_has_a_button_for_anyone(bot, events):
    start_live(bot)
    session = current()
    assert isinstance(session, guru_salon.LiveSession) and session.message_id == bot.sent[-1].message_id
    row = bot.sent[-1].reply_markup.inline_keyboard[0]
    assert row[0].text.startswith("🙋") and "принимает живых людей" in bot.sent[-1].text
    record = events()[-1]
    assert record["event"] == "start" and record["data"]["mode"] == "live" and record["data"]["via"] == "command"


def test_live_host_cannot_be_own_client(bot, events):
    start_live(bot)
    query = press_live(bot, "join", PLAYER)
    assert "Самой себе" in query.answers[0] and current().client is None


def test_live_full_reception(bot, events, wallets, pauses):
    wallets.apply(CHAT, PLAYER, "Зоя", 100)
    start_live(bot)
    open_message = current().message_id

    press_live(bot, "join", WATCHER)
    session = current()
    assert session.client.name == "Гоша" and session.message_id == open_message and bot.cleared == []
    answer_intake(bot)
    assert "пиши прямо в чат" in bot.sent[-1].text

    press_live(bot, "m:tarot", PLAYER)
    assert bot.photos[-1].photo.filename == "spread.jpg" and "две карты" in bot.sent[-1].text
    voice_live(bot)
    assert any("— Мадам: «" in line for line in session.dialog.history)
    assert "Это про меня" in bot.sent[-1].text and "что дальше" in bot.sent[-1].text

    predict_live(bot)
    press_live(bot, "a:see", PLAYER)
    assert "назовите свои условия" in bot.sent[-1].text and "приговор" in bot.sent[-1].text
    press_live(bot, "v:hit", WATCHER)

    assert current() is None and wallets.balance(CHAT, PLAYER) == 100 + 1500
    assert wallets.balance(CHAT, WATCHER) == 0, "клиент за приём не платит и денег не получает"
    final = bot.photos[-1]
    assert final.photo.filename == "guru.jpg" and final.photo.data[:2] == b"\xff\xd8", "итог приёма приходит справкой"
    assert "+1 500 ₽" in bot.sent[-1].text and "1 600 ₽" in bot.sent[-1].text
    assert bot.sent[-1].reply_markup.inline_keyboard[0][0].text == textui.LIVE_NEW_BUTTON
    assert len(bot.sent) == 1 and bot.photo_sends == 1
    assert "Мадам переворачивает анкету" in bot.sent[-1].text and "Беда: отношения" in bot.sent[-1].text
    assert names(events())[-1] == "finish" and events()[-1]["data"]["verdict"] == "hit"


def test_live_intake_stays_secret_in_one_message(bot, events):
    start_live(bot)
    press_live(bot, "join", WATCHER)

    session = current()
    ask = bot.sent[-1]
    assert session.phase == "intake" and session.message_id == ask.message_id and "Гоша, о чём беда" in ask.text
    assert [len(row) for row in ask.reply_markup.inline_keyboard] == [2, 2, 1, 1, 1]

    step = session.step
    assert "подглядывать" in press_live(bot, "q:love", PLAYER).answers[0] and current().step == step
    assert "мадам Зоя" in press_live(bot, "q:love", 777).answers[0] and events()[-1]["event"] == "spectator"

    sent_before = len(bot.sent)
    query = press_live(bot, "q:love", WATCHER)
    assert len(bot.sent) == sent_before, "вопросы идут в том же сообщении"
    assert "отношения" in query.answers[0], "подтверждение видит только нажавший"
    edit = bot.edits[-1]
    assert edit.message_id == ask.message_id and "Заполнено: 1 из 3" in edit.text and "кто замешан" in edit.text
    assert "отношения" not in edit.text and edit.reply_markup is not None

    press_live(bot, "q:tax", WATCHER)
    press_live(bot, "q:hope", WATCHER)

    card = bot.edits[-2]
    assert card.message_id == ask.message_id and "лицом вниз" in card.text
    assert "надежда" not in card.text and current().phase == "divine" and current().message_id == bot.sent[-1].message_id
    assert "пиши прямо в чат" in bot.sent[-1].text and bot.sent[-1].reply_markup is not None, "ход переходит к мадам"
    assert [r["data"]["slot"] for r in events() if r["data"].get("kind") == "intake"] == ["sphere", "who", "emotion"]


def test_live_farewell_is_built_in_one_message(bot, events):
    start_live(bot)
    seat_live(bot)
    press_live(bot, "go", PLAYER)
    built = bot.sent[-1]
    assert "Напутствие" in built.text and "что сказать на прощание" in built.text and current().message_id == built.message_id
    sent_before = len(bot.sent)
    assert "Реквизит" in press_live(bot, "f:terms", WATCHER).answers[0] and current().phase == "farewell"
    press_live(bot, "f:terms", PLAYER)
    assert len(bot.sent) == sent_before and bot.edits[-1].message_id == built.message_id
    assert "Назовите свои условия" in bot.edits[-1].text and "как объявить" in bot.edits[-1].text



def test_live_silent_client_does_not_block_the_intake(bot, events):
    start_live(bot)
    press_live(bot, "join", WATCHER)
    ask = current().message_id

    assert "запасной выход" in press_live(bot, "skip", WATCHER).answers[0] and current().phase == "intake"
    press_live(bot, "skip", PLAYER)

    assert current().phase == "divine" and current().message_id == ask and bot.cleared == []
    assert events()[-1]["data"] == {"kind": "intake_skip", "mode": "live", "answered": 0}


def test_live_horoscope_lets_only_the_client_pick_a_sign(bot, events):
    start_live(bot)
    seat_live(bot)
    press_live(bot, "m:horoscope", PLAYER)

    session = current()
    ask = bot.sent[-1]
    assert session.phase == "sign" and session.message_id == ask.message_id and "Гоша, какой у тебя знак" in ask.text
    assert [len(row) for row in ask.reply_markup.inline_keyboard] == [3, 3, 3, 3, 1, 1, 1]

    step = session.step
    assert "клиент" in press_live(bot, "z:leo", PLAYER).answers[0] and current().step == step
    assert "мадам Зоя" in press_live(bot, "z:leo", 777).answers[0] and events()[-1]["event"] == "spectator"

    press_live(bot, "z:leo", WATCHER)
    session = current()
    assert session.sign == "Лев" and session.phase == "horizon" and session.message_id == ask.message_id and bot.cleared == []
    assert "♌ Лев" in bot.edits[-1].text and "к какому сроку" in bot.edits[-1].text
    assert bot.edits[-1].reply_markup is not None, "ход возвращается к мадам"
    record = events()[-1]
    assert record["data"]["method"] == "horoscope" and record["data"]["sign_by"] == "client"


def test_live_silent_client_does_not_lock_the_host(bot, events):
    start_live(bot)
    seat_live(bot)
    press_live(bot, "m:horoscope", PLAYER)

    assert "запасной выход" in press_live(bot, "stars", WATCHER).answers[0] and current().phase == "sign"
    press_live(bot, "stars", PLAYER)

    assert current().phase == "horizon" and current().sign and "Паспорт" in bot.edits[-1].text
    assert events()[-1]["data"]["sign_by"] == "stars"


def test_live_silent_pair_is_closed_by_the_sweep(bot, events, clock):
    start_live(bot)
    seat_live(bot)
    press_live(bot, "m:horoscope", PLAYER)
    message_id = current().message_id

    clock.now += rules.IDLE_TIMEOUT_S
    assert asyncio.run(guru_salon.sweep_idle_salons(bot)) == 1

    assert current() is None and bot.cleared[-1].message_id == message_id
    assert events()[-1]["event"] == "abandon" and events()[-1]["data"]["phase"] == "sign"


def test_live_client_cannot_touch_the_props_and_host_cannot_judge(bot, events):
    start_live(bot)
    seat_live(bot)
    step = current().step
    assert "Реквизит" in press_live(bot, "m:tarot", WATCHER).answers[0] and current().step == step
    predict_live(bot)
    press_live(bot, "a:maybe", PLAYER)
    assert "Приговор" in press_live(bot, "v:hit", PLAYER).answers[0] and current() is not None


def test_live_stranger_is_a_spectator(bot, events):
    start_live(bot)
    seat_live(bot)
    query = press_live(bot, "m:tarot", 777)
    assert "мадам Зоя" in query.answers[0] and events()[-1]["event"] == "spectator"


def test_live_swap_button_opens_new_reception_for_the_presser(bot, events):
    start_live(bot)
    old = current().session_id
    seat_live(bot)
    predict_live(bot)
    press_live(bot, "a:maybe", PLAYER)
    press_live(bot, "v:partial", WATCHER)

    query = callback(bot, textui.live_new_data(old), user_id=WATCHER, message_id=88)
    asyncio.run(guru_salon.salon_callback(query))

    assert current().host.user_id == WATCHER and current().phase == "waiting"
    record = events()[-1]
    assert record["data"]["via"] == "swap" and record["data"]["previous"] == old


def test_live_unanswered_call_closes_after_three_minutes(bot, events, clock):
    start_live(bot)
    session = current()
    clock.now += live.WAIT_TIMEOUT_S - 1
    assert asyncio.run(guru_salon.sweep_idle_salons(bot)) == 0
    clock.now += 1
    assert asyncio.run(guru_salon.sweep_idle_salons(bot)) == 1
    assert current() is None and bot.cleared[-1].message_id == session.message_id
    assert textui.LIVE_WAIT_EXPIRED in bot.sent[-1].text
    assert events()[-1]["event"] == "abandon" and events()[-1]["data"]["phase"] == "waiting"


def test_live_blocks_solo_shift_and_vice_versa(bot, events):
    start_live(bot)
    start(bot, user_id=WATCHER)
    assert isinstance(current(), guru_salon.LiveSession) and "занят" in bot.sent[-1].text


def test_live_can_be_stopped_by_either_side_without_money(bot, events, wallets):
    start_live(bot)
    seat_live(bot)
    press_live(bot, "go", PLAYER)
    asyncio.run(guru_salon.stop_salon(message(bot, "гуру стоп", user_id=WATCHER)))
    assert current() is None and textui.LIVE_ABANDON_NOTES["quit"] in bot.sent[-1].text
    assert wallets.get(CHAT, PLAYER).balance == 0 and events()[-1]["data"]["reason"] == "quit"


def test_live_shutdown_is_logged(bot, events):
    start_live(bot)

    async def run_and_stop():
        task = asyncio.ensure_future(guru_salon.guru_salon_timeout_loop(bot, interval=3600))
        await asyncio.sleep(0)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    asyncio.run(run_and_stop())
    assert current() is None and events()[-1]["data"]["reason"] == "restart" and events()[-1]["data"]["mode"] == "live"


def test_live_failed_send_does_not_leave_zombie(bot, events, monkeypatch):
    from aiogram.exceptions import TelegramForbiddenError

    async def refuse(*args, **kwargs):
        raise TelegramForbiddenError(method=None, message="bot was kicked")

    monkeypatch.setattr(bot, "send_message", refuse)
    start_live(bot)
    assert current() is None and events()[-1]["data"]["reason"] == "send_failed"


# --- меню ---------------------------------------------------------------------

def open_menu(bot, user_id=PLAYER, chat_id=CHAT):
    asyncio.run(guru_salon.show_menu(message(bot, "гуру", user_id=user_id, chat_id=chat_id)))
    return bot.sent[-1]


def press_menu(bot, action, user_id=PLAYER, chat_id=CHAT):
    query = callback(bot, textui.menu_data(action), user_id=user_id, message_id=42, chat_id=chat_id)
    asyncio.run(guru_salon.salon_callback(query))
    return query


def labels_of(sent):
    return [button.text for row in sent.reply_markup.inline_keyboard for button in row]


@pytest.mark.parametrize("text, handler", [
    ("гуру", "show_menu"), ("Гуру  МЕНЮ", "show_menu"), ("гуру смена", "start_salon"), ("гуру играть", "start_salon"),
    ("гуру карта", "show_daily_card"), ("гуру карта дня", "show_daily_card"), ("гуру приём", "start_live_reception"),
])
def test_commands_reach_their_handlers(flags, text, handler):
    msg = message(FakeBot(), text)
    matched = [h.callback.__name__ for h in guru_salon.router.message.handlers if asyncio.run(h.check(msg))[0]]
    assert matched == [handler]


def test_bare_guru_opens_the_menu_and_starts_nothing(bot, events):
    menu = open_menu(bot)
    assert current() is None, "меню не занимает чат"
    assert "Салон «Гуру»" in menu.text and menu.reply_to_message_id == 1
    assert labels_of(menu) == ["Открыть дверь", "Мой салон", "📻 Частота 03:17", "🌙 Ловец снов", "Играть в чате"]
    assert menu.reply_markup.inline_keyboard[1][1].url.endswith("?startapp=guru_dream")
    assert menu.reply_markup.inline_keyboard[1][0].url.endswith("?startapp=guru_radio")
    assert menu.reply_markup.inline_keyboard[0][0].url.endswith("?startapp=guru_door")
    query = callback(bot, "guru:classic", user_id=PLAYER, message_id=42, chat_id=CHAT)
    asyncio.run(guru_salon.salon_callback(query))
    assert textui.MENU_LIVE in edited_labels(bot.edits[-1])
    (record,) = events()
    assert record["event"] == "menu" and record["data"]["action"] == "open"


def test_menu_in_private_chat_has_no_live_reception(bot, events):
    menu = open_menu(bot, chat_id=PLAYER)
    assert textui.MENU_LIVE not in labels_of(menu) and "в группе" in menu.text
    query = press_menu(bot, "live", chat_id=PLAYER)
    assert query.answers == [textui.LIVE_NEEDS_GROUP] and current(PLAYER) is None


def test_menu_button_starts_a_shift_for_whoever_pressed(bot, events):
    open_menu(bot)
    press_menu(bot, "shift", user_id=WATCHER)
    assert current().host.user_id == WATCHER
    pressed, started = events()[-2:]
    assert pressed["event"] == "menu" and pressed["data"]["action"] == "shift" and pressed["user_id"] == WATCHER
    assert started["event"] == "start" and started["data"]["via"] == "menu"


def test_menu_button_opens_live_reception(bot, events):
    press_menu(bot, "live")
    assert isinstance(current(), guru_salon.LiveSession) and current().host.user_id == PLAYER
    assert events()[-1]["event"] == "start" and events()[-1]["data"]["via"] == "menu"


def test_buttons_under_a_picture_open_sections_as_new_messages(bot, wallets):
    # Под рисунком салона и в партии кнопки старого вида: то сообщение в текст раздела не превратить.
    wallets.apply(CHAT, PLAYER, "Зоя", 3000)
    press_menu(bot, "shop")
    assert "Лавка салона мадам Зоя" in bot.sent[-1].text and bot.sent[-1].reply_markup is not None
    press_menu(bot, "wallet")
    assert "1. Зоя — 3 000 ₽" in bot.sent[-1].text
    press_menu(bot, "salons")
    assert len(bot.sent) == 3 and current() is None
    press_menu(bot, "shelf")
    assert "Полка мадам Зоя: 0 из 10" in bot.sent[-1].text and len(bot.sent) == 4
    press_menu(bot, "salon")
    assert "Салон мадам Зоя" in bot.scenes[-1].caption and len(bot.sent) == 4
    assert all(sent.reply_to_message_id is None for sent in bot.sent), "по кнопке отвечать не на что"
    assert all(labels_of(sent)[-1] == textui.NAV_MENU for sent in bot.sent), "дальше разделы листаются в этом сообщении"
    assert bot.edits == []


def press_nav(bot, section, message_id, user_id=PLAYER, chat_id=CHAT):
    query = callback(bot, textui.nav_data(section), user_id=user_id, message_id=message_id, chat_id=chat_id)
    asyncio.run(guru_salon.salon_callback(query))
    return query


def edited_labels(edit):
    return [button.text for row in edit.reply_markup.inline_keyboard for button in row]


def test_menu_sections_open_in_the_same_message(bot, wallets, events):
    wallets.apply(CHAT, PLAYER, "Зоя", 3000)
    wallets.add_gift(CHAT, PLAYER, "Зоя", "granny")
    menu = open_menu(bot)
    expected = {"shop": "Лавка салона мадам Зоя", "wallet": "1. Зоя — 3 000 ₽",
                "shelf": "🥒 Банка огурцов · от бабушки", "salons": "Пока никто ничего не купил"}
    for section, words in expected.items():
        query = press_nav(bot, section, menu.message_id)
        edit = bot.edits[-1]
        assert words in edit.text and edit.message_id == menu.message_id and edit.chat_id == CHAT and query.answers == [None]
        assert edited_labels(edit)[-1] == textui.NAV_MENU and textui.NAV_LABELS[section] not in edited_labels(edit)
    assert len(bot.sent) == 1 and bot.scenes == [] and current() is None, "ни одного нового сообщения"
    pressed = [record["data"] for record in events() if record["event"] == "menu"][1:]
    assert [data["action"] for data in pressed] == list(expected) and all(data["inplace"] for data in pressed)


def test_menu_section_returns_to_the_menu_in_the_same_message(bot, wallets, events):
    menu = open_menu(bot)
    press_nav(bot, "shop", menu.message_id)
    press_nav(bot, "menu", menu.message_id)
    back = bot.edits[-1]
    assert back.message_id == menu.message_id and textui.MENU_SHIFT in edited_labels(back)
    assert len(bot.sent) == 1 and events()[-1]["data"]["action"] == "back"


def test_menu_section_belongs_to_whoever_pressed(bot, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 3000)
    wallets.apply(CHAT, WATCHER, "Гоша", 500)
    menu = open_menu(bot)
    press_nav(bot, "shop", menu.message_id, user_id=WATCHER)
    shop = bot.edits[-1]
    assert "Лавка салона мадам Гоша" in shop.text and "500 ₽" in shop.text
    goods = [button for row in shop.reply_markup.inline_keyboard for button in row if textui.parse(button.callback_data).kind == "buy"]
    assert goods and all(textui.parse(button.callback_data).owner == WATCHER for button in goods)
    press_nav(bot, "menu", menu.message_id, user_id=WATCHER)
    assert "Касса мадам Гоша: 500 ₽" in bot.edits[-1].text


def test_my_salon_is_always_the_picture_with_its_caption(bot, wallets, events):
    wallets.add_gift(CHAT, PLAYER, "Зоя", "granny")
    menu = open_menu(bot)
    asyncio.run(guru_salon.salon_callback(callback(bot, "guru:classic", message_id=menu.message_id)))
    classic = bot.edits[-1]
    button = next(button for row in classic.reply_markup.inline_keyboard for button in row if button.text == textui.MENU_SALON)
    assert textui.parse(button.callback_data).kind == "menu", "«Мой салон» не раздел меню: это рисунок"
    asyncio.run(guru_salon.salon_callback(callback(bot, button.callback_data, message_id=menu.message_id)))
    (picture,) = bot.scenes
    assert "Салон мадам Зоя" in picture.caption and "Подарки клиентов, 1 из 10" in picture.caption
    assert len(bot.sent) == 1 and bot.edits == [classic], "салон приходит одной картинкой с подписью"

    press_nav(bot, "shop", menu.message_id)
    assert textui.MENU_SALON in edited_labels(bot.edits[-1]), "из любого раздела до салона одно нажатие"
    press_nav(bot, "salon", menu.message_id)  # кнопка из сообщения, отправленного до объединения
    assert len(bot.scenes) == 2 and "Салон мадам Зоя" in bot.scenes[-1].caption and len(bot.edits) == 2


def test_purchase_keeps_the_way_back_to_the_menu(bot, wallets):
    wallets.apply(CHAT, PLAYER, "Зоя", 3000)
    buy(bot, "tea")
    shop = bot.edits[-1]
    assert "Чай с чабрецом · ✅" in shop.text and edited_labels(shop)[-1] == textui.NAV_MENU


def test_unknown_section_does_nothing(bot, events):
    query = callback(bot, f"{textui.CALLBACK_PREFIX}nav:nope", message_id=42)
    asyncio.run(guru_salon.salon_callback(query))
    assert bot.sent == [] and bot.edits == [] and events() == []


def test_unknown_menu_button_does_nothing(bot, events):
    query = callback(bot, f"{textui.CALLBACK_PREFIX}menu:nope", message_id=42)
    asyncio.run(guru_salon.salon_callback(query))
    assert bot.sent == [] and current() is None and events() == []


def test_private_shift_summary_does_not_offer_live_reception(bot, events):
    start(bot, chat_id=PLAYER)
    play_shift(bot, chat_id=PLAYER)
    assert labels_of(bot.sent[-1]) == [textui.AGAIN_YES, textui.MENU_CARD, textui.AGAIN_NO, textui.MENU_SALON, "📜 Диалог"]


# --- карта дня -----------------------------------------------------------------

DAY = date(2026, 11, 10)


@pytest.fixture
def today(monkeypatch):
    box = SimpleNamespace(day=DAY)
    monkeypatch.setattr(guru_salon, "_today", lambda: box.day)
    return box


def draw_card(bot, user_id=PLAYER, chat_id=CHAT):
    asyncio.run(guru_salon.show_daily_card(message(bot, "гуру карта", user_id=user_id, chat_id=chat_id)))


def test_daily_card_is_a_picture_with_a_tip(bot, events, wallets, today):
    draw_card(bot)
    card = daily.draw(PLAYER, DAY.isoformat())
    (photo,) = bot.photos
    assert photo.chat_id == CHAT and str(photo.photo.path).endswith(f"{card.card.art}.jpg")
    assert f"«{card.card.name}»" in photo.caption and card.prediction in photo.caption and "300 ₽" in photo.caption
    assert labels_of(photo) == [textui.MENU_CARD_OWN, textui.MENU_SHIFT, textui.MENU_SALON]
    assert wallets.balance(CHAT, PLAYER) == daily.TIP_BASE and current() is None
    assert guru_salon._card_file_ids[card.card.art] == "palm1", "картинка карты загружается один раз"
    record = events()[-1]
    assert record["event"] == "daily_card" and record["data"]["repeat"] is False and record["data"]["tip"] == daily.TIP_BASE
    assert record["data"]["streak"] == 1 and record["data"]["via"] == "command" and record["data"]["card"] == card.card.art


def test_second_card_the_same_day_gives_no_money(bot, events, wallets, today):
    draw_card(bot)
    draw_card(bot)
    assert len(bot.photos) == 1 and "уже вытянута" in bot.sent[-1].text
    assert wallets.balance(CHAT, PLAYER) == daily.TIP_BASE and events()[-1]["data"]["repeat"] is True


def test_daily_streak_raises_the_tip_and_a_missed_day_resets_it(bot, wallets, today):
    draw_card(bot)
    today.day += timedelta(days=1)
    draw_card(bot)
    assert wallets.balance(CHAT, PLAYER) == 300 + 400 and "Дней подряд: 2" in bot.photos[-1].caption
    today.day += timedelta(days=2)
    draw_card(bot)
    assert wallets.balance(CHAT, PLAYER) == 300 + 400 + 300 and wallets.get(CHAT, PLAYER).card_streak == 1


def test_card_button_gives_the_presser_their_own_card(bot, events, wallets, today):
    press_menu(bot, "card", user_id=WATCHER)
    assert wallets.balance(CHAT, WATCHER) == daily.TIP_BASE and wallets.balance(CHAT, PLAYER) == 0
    assert "для Гоша" in bot.photos[-1].caption and events()[-1]["data"]["via"] == "button"


def test_daily_card_does_not_disturb_a_running_shift(bot, wallets, today):
    start(bot)
    session = current()
    step, buttons = session.step, session.message_id
    draw_card(bot, user_id=WATCHER)
    assert current() is session and (session.step, session.message_id) == (step, buttons)
    assert wallets.balance(CHAT, WATCHER) == daily.TIP_BASE


def test_daily_card_falls_back_to_text_when_the_picture_fails(bot, wallets, today, monkeypatch):
    from aiogram.exceptions import TelegramBadRequest

    async def refuse(**kwargs):
        raise TelegramBadRequest(method=None, message="wrong file")

    monkeypatch.setattr(bot, "send_photo", refuse)
    draw_card(bot)
    assert "Карта дня для Зоя" in bot.sent[-1].text and labels_of(bot.sent[-1]) == [textui.MENU_CARD_OWN, textui.MENU_SHIFT, textui.MENU_SALON]
    assert wallets.balance(CHAT, PLAYER) == daily.TIP_BASE


def test_day_changes_at_moscow_midnight(monkeypatch):
    from datetime import datetime, timezone

    class Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 10, 21, 30, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(guru_salon, "datetime", Frozen)
    assert guru_salon._today() == date(2026, 11, 11)


# --- новичок -------------------------------------------------------------------

def test_first_shifts_are_protected_and_counted_once(bot, events, wallets):
    start(bot)
    session = current()
    assert session.novice and session.luck_left == rules.NOVICE_LUCK and C.NOVICE_INTRO_LINE in bot.sent[0].text
    assert all(not story.startswith("skeptic.") for story in session.plan)
    assert events()[0]["data"]["novice"] is True and wallets.get(CHAT, PLAYER).shifts == 0, "смена без клиента не считается"
    serve_client(bot)
    assert wallets.get(CHAT, PLAYER).shifts == 1
    next_client(bot)
    serve_client(bot)
    assert wallets.get(CHAT, PLAYER).shifts == 1


def test_seasoned_player_gets_no_protection(bot, events, wallets):
    for _ in range(rules.NOVICE_SHIFTS):
        wallets.count_shift(CHAT, PLAYER, "Зоя")
    start(bot)
    assert not current().novice and C.NOVICE_INTRO_LINE not in bot.sent[0].text and events()[0]["data"]["novice"] is False


def test_spectators_are_pointed_to_the_daily_card(bot, events):
    start(bot)
    assert "гуру карта" in press(bot, "c:stop", user_id=WATCHER).answers[0]


# --- справка и диплом ------------------------------------------------------------

def spy_on(monkeypatch, name):
    seen = []
    real = getattr(cert_art, name)

    def spy(paper, brand=""):
        seen.append((paper, brand))
        return real(paper, brand)

    monkeypatch.setattr(cert_art, name, spy)
    return seen


def broken_painter(*args):
    raise RuntimeError("шрифт потерялся")


def finish_live(bot, verdict="hit"):
    start_live(bot)
    seat_live(bot)
    press_live(bot, "m:tarot", PLAYER)
    voice_live(bot)
    predict_live(bot)
    press_live(bot, "a:see", PLAYER)
    press_live(bot, f"v:{verdict}", WATCHER)


def test_diploma_sums_up_the_shift_and_carries_the_brand(bot, events, monkeypatch):
    seen = spy_on(monkeypatch, "render_diploma")
    start(bot)
    session = current()
    play_shift(bot)
    ((paper, brand),) = seen
    assert brand == guru_salon.BRAND and "гуру" in brand
    assert (paper.player, paper.clients, paper.score, paper.money) == ("Зоя", 3, session.score, session.money)
    assert paper.title == rules.title(session) and not paper.exposed


def test_shift_ends_with_text_when_the_diploma_cannot_be_drawn(bot, events, monkeypatch):
    monkeypatch.setattr(cert_art, "render_diploma", broken_painter)
    start(bot)
    play_shift(bot)
    assert bot.photos == [] and "Хотите ещё одну смену?" in bot.sent[-1].text
    assert labels_of(bot.sent[-1])[0] == textui.AGAIN_YES and names(events())[-1] == "finish"


def test_shift_ends_with_text_when_telegram_refuses_the_diploma(bot, events, monkeypatch):
    from aiogram.exceptions import TelegramBadRequest

    async def refuse(**kwargs):
        raise TelegramBadRequest(method=None, message="photo too big")

    monkeypatch.setattr(bot, "send_photo", refuse)
    start(bot)
    play_shift(bot)
    assert "Хотите ещё одну смену?" in bot.sent[-1].text and textui.AGAIN_NO in labels_of(bot.sent[-1])


def test_live_certificate_names_both_sides(bot, events, monkeypatch):
    seen = spy_on(monkeypatch, "render_certificate")
    finish_live(bot)
    ((paper, brand),) = seen
    assert (paper.host, paper.client, paper.outcome, paper.confidence, paper.fee) == ("Зоя", "Гоша", "hit", "see", 1500)
    assert brand == guru_salon.BRAND and paper.prediction.startswith("Назовите свои условия")
    assert labels_of(bot.sent[-1]) == [textui.LIVE_NEW_BUTTON, textui.MENU_CARD, textui.MENU_SALON, "📜 Диалог"]


def test_live_ends_with_text_when_the_certificate_cannot_be_drawn(bot, events, monkeypatch):
    monkeypatch.setattr(cert_art, "render_certificate", broken_painter)
    finish_live(bot)
    final = bot.sent[-1]
    assert all(getattr(photo.photo, "filename", None) != "guru.jpg" for photo in bot.photos)
    assert "+1 500 ₽" in final.text and "Мадам переворачивает анкету" in final.text
    assert labels_of(final) == [textui.LIVE_NEW_BUTTON, textui.MENU_CARD, textui.MENU_SALON, "📜 Диалог"] and current() is None


def test_repeated_card_button_answers_with_a_toast_not_a_message(bot, events, wallets, today):
    press_menu(bot, "card", user_id=WATCHER)
    sent, photos = len(bot.sent), len(bot.photos)
    again = press_menu(bot, "card", user_id=WATCHER)
    assert "уже вытянута" in again.answers[0] and (len(bot.sent), len(bot.photos)) == (sent, photos)
    assert wallets.balance(CHAT, WATCHER) == daily.TIP_BASE
    assert events()[-1]["event"] == "daily_card" and events()[-1]["data"] == {"via": "button", "repeat": True}


# --- подарки клиентов -------------------------------------------------------

def test_gift_from_a_grateful_client_goes_to_the_shelf(bot, events, wallets):
    start(bot)
    session = current()
    press(bot, "c:stop")
    press(bot, "go")
    for slot in ("who", "what", "when"):
        press(bot, f"s:{slot}:{session.client.truth[slot]}")
    archetype = session.client.kind.key
    press(bot, "a:maybe")
    assert wallets.get(CHAT, PLAYER).gifts == [archetype]
    assert any("🎁" in sent.text and "1 из 10" in sent.text for sent in bot.sent)
    assert "gift" in names(events())
    press(bot, "next")
    assert bot.scenes[-1].photo.filename == "salon.jpg" and current().gifts == [archetype], "подарок уже на полке у следующего клиента"


# --- сеанс ------------------------------------------------------------------

EVADE = ("begin", "hush", "next", "hush", "next", "hush", "next", "adv:0")  # уклониться во всех трёх гаданиях


def start_seance(bot, user_id=PLAYER, chat_id=CHAT, text="гуру людмила"):
    handler = guru_salon.start_ludmila if text == "гуру людмила" else guru_salon.start_seance
    asyncio.run(handler(message(bot, text, user_id=user_id, chat_id=chat_id)))
    return current(chat_id)


def press_seance(bot, *actions, user_id=PLAYER):
    query = None
    for action in actions:
        session = current()
        data = textui.encode(seance.build_view(session), action)
        query = callback(bot, data, user_id=user_id, message_id=session.message_id)
        asyncio.run(guru_salon.salon_callback(query))
    return query


@pytest.mark.parametrize("text", ["гуру сеанс", "Гуру  ЛЮДМИЛА", "гуру клиент"])
def test_seance_command_matches(flags, text):
    assert _accepts(guru_salon.router.message, message(FakeBot(), text))


def test_seance_starts_with_the_salon_and_a_long_story(bot, events):
    session = start_seance(bot)
    assert isinstance(session, seance.Seance) and session.host.user_id == PLAYER
    assert session.story.id == seance.LUDMILA
    (intro,) = bot.sent
    assert "принимает одного клиента" in intro.text and "Правильного ответа здесь нет" in intro.text
    (arrival,) = bot.scenes
    assert "Заходит Людмила" in intro.text and intro.parse_mode == "HTML" and arrival.photo.filename == "salon.jpg"
    assert intro.text.count("<blockquote>—") == len(session.content.intro)
    assert "Что уточнить" in intro.text and session.message_id == intro.message_id
    assert textui.MENU_SEANCE not in labels_of(intro) and "📜 Что прозвучало" in labels_of(intro)
    (record,) = events()
    assert record["event"] == "start" and record["data"]["mode"] == "seance" and record["data"]["story"] == seance.LUDMILA


def test_seance_choices_change_the_message_in_place(bot, events):
    start_seance(bot)
    press_seance(bot, "begin")
    assert bot.photos[-1].photo.filename == "spread.jpg" and "Лиса и зеркала" in bot.sent[-1].text
    sent, screen = len(bot.sent), bot.sent[-1].message_id
    press_seance(bot, "st:0", "rd:0:0")
    assert len(bot.sent) == sent, "осмотр образа и выбор прочтения не плодят сообщений"
    assert [edit.message_id for edit in bot.edits[-2:]] == [screen, screen] and "Маяк на дне океана" in bot.edits[-1].text
    press_seance(bot, "st:0", "rd:0:0", "st:0", "rd:0:0")
    assert "Как это сказать" in bot.edits[-1].text and "Вот что складывается" in bot.edits[-1].text
    press_seance(bot, "tone:firm")
    assert "Карты легли ясно" in bot.sent[-1].text and "<blockquote>— Знак, который слышат?" in bot.sent[-1].text
    assert "Что дальше" in bot.sent[-1].text and len(bot.sent) == sent and bot.photo_sends == 1
    assert {"✏️ Уточнить", "🙇 Ошиблась", "🚫 Отозвать", "🖐 К ладони"} <= set(labels_of(bot.sent[-1]))


def test_seance_shows_what_the_client_does_as_a_separate_scene(bot, events):
    start_seance(bot)
    press_seance(bot, "begin", "st:0", "rd:0:1", "st:0", "rd:0:1", "st:0", "rd:0:0", "tone:firm")
    assert "Сейчас напишу им обоим" in bot.sent[-1].text and "✉️" not in bot.sent[-1].text
    assert labels_of(bot.sent[-1])[0] == "👀 Она уже печатает…"
    press_seance(bot, "scene")
    assert "🎬 Сообщение ушло" in bot.sent[-1].text and "✉️ Алла Борисовна: Милочка" in bot.sent[-1].text
    assert [record["data"]["kind"] for record in events() if record["event"] == "action"] == ["say", "scene"]


def test_seance_palm_shows_the_hand_and_then_what_was_inspected(bot, events):
    start_seance(bot)
    press_seance(bot, "begin", "hush", "next")
    assert bot.photos[-1].photo.filename == "palm.jpg" and "Какой участок осмотреть" in bot.sent[-1].text
    shown = len(bot.photos)
    press_seance(bot, "zn:0")
    assert len(bot.photos) == shown + 1 and "Линия рвётся в двух местах" in bot.sent[-1].text
    assert "<blockquote>— Мы с ним дольше двух дней не молчали" in bot.sent[-1].text
    press_seance(bot, "words")
    assert "Мириться первой" in labels_of(bot.sent[-1]) and "Что сказать о руке" in bot.sent[-1].text
    assert {"zones:", "zones:heart"} <= set(guru_salon._card_file_ids)


def test_heard_lines_open_inside_panel_and_return_to_the_game(bot, events):
    session = start_seance(bot)
    step, screen = session.step, session.message_id
    press_seance(bot, "heard")
    review = bot.sent[-1]
    assert "📜 Людмила: что прозвучало" in review.text and review.message_id == screen and review.parse_mode == "HTML"
    assert current().step == step and bot.cleared == [] and len(bot.sent) == 1
    data = next(button.callback_data for row in review.reply_markup.inline_keyboard for button in row if button.text == "↩ К приёму")
    asyncio.run(guru_salon.salon_callback(callback(bot, data, message_id=screen)))
    press_seance(bot, "q:0")
    assert "Осталось вопросов: 1" in bot.sent[-1].text


def test_seance_ends_with_an_epilogue_money_and_a_counter_of_endings(bot, events, wallets):
    start_seance(bot)
    press_seance(bot, *EVADE)
    assert current() is None
    final = bot.sent[-1]
    assert "Развязка: «Алла Борисовна принимает вызов»" in final.text and "открыто: 1 из 6" in final.text
    assert "🎬 Сообщение ушло" in final.text, "то, что она сделала без мадам, показано сценой в развязке"
    assert "🔮 Что сбылось" in final.text and "Как было на самом деле" in final.text
    assert labels_of(final)[0] == textui.MENU_SEANCE_AGAIN
    wallet = wallets.get(CHAT, PLAYER)
    assert wallet.balance == 400 and wallet.endings == ["jealous.vocal:challenge"]
    assert names(events())[-1] == "finish" and events()[-1]["data"]["ending"] == "challenge"

    press_menu(bot, "seance")
    session = current()
    assert isinstance(session, seance.Seance) and session.story.id != seance.LUDMILA, "дальше приходят другие клиенты"
    press_seance(bot, *EVADE)
    wallet = wallets.get(CHAT, PLAYER)
    assert len(wallet.endings) == 2 and wallet.endings[1].startswith(f"{session.story.id}:")
    assert f"открыто: 1 из {len(session.story.endings)}" in bot.sent[-1].text


def test_ludmila_can_be_called_by_name(bot, events, wallets):
    wallets.see_ending(CHAT, PLAYER, "Зоя", seance.ending_key(seance.LUDMILA, "own"))
    assert start_seance(bot, text="гуру людмила").story.id == seance.LUDMILA
    asyncio.run(guru_salon.stop_salon(message(bot, "гуру стоп")))
    assert start_seance(bot, text="гуру сеанс").story.id != seance.LUDMILA


def test_spectator_cannot_lead_the_seance(bot, events):
    start_seance(bot)
    query = press_seance(bot, "begin", user_id=WATCHER)
    assert "Это салон мадам Зоя" in query.answers[0] and current().phase == "questions"
    assert names(events())[-1] == "spectator"


def test_seance_times_out_and_can_be_stopped(bot, events, clock):
    start_seance(bot)
    clock.now += rules.IDLE_TIMEOUT_S + 1
    assert asyncio.run(guru_salon.sweep_idle_salons(bot)) == 1 and current() is None
    assert textui.SEANCE_ABANDON_NOTES["timeout"] in bot.sent[-1].text
    assert events()[-1]["event"] == "abandon" and events()[-1]["data"]["mode"] == "seance"

    start_seance(bot)
    asyncio.run(guru_salon.stop_salon(message(bot, "гуру стоп")))
    assert current() is None and textui.SEANCE_ABANDON_NOTES["quit"] in bot.sent[-1].text


def test_live_palm_waits_for_the_clients_hand(bot, events):
    asyncio.run(guru_salon.start_live_reception(message(bot, "гуру приём")))

    def press_live(action, user_id):
        session = current()
        query = callback(bot, textui.encode(live.build_view(session), action), user_id=user_id, message_id=session.message_id)
        asyncio.run(guru_salon.salon_callback(query))
        return query

    press_live("join", WATCHER)
    press_live("skip", PLAYER)
    press_live("m:palm", PLAYER)
    assert "какая у тебя рука" in bot.sent[-1].text and bot.photos == []
    assert "Руку показывает клиент" in press_live("h:air", PLAYER).answers[0]
    press_live("h:air", WATCHER)
    assert bot.photos[-1].photo.filename == "palm.jpg" and C.LIVE_HANDS["air"][1] in bot.sent[-1].text
    assert any(key.startswith("study:") and key.endswith(":air") for key in guru_salon._card_file_ids)


def test_live_question_and_horoscope_have_real_client_turns(bot, events):
    start_live(bot)
    seat_live(bot)
    panel = current().message_id
    press_live(bot, "ask", PLAYER)
    press_live(bot, "question:want", PLAYER)
    assert "Чего вы хотите" in bot.sent[-1].text and current().phase == "answer"
    assert "отвечает клиент" in press_live(bot, "said", PLAYER).answers[0]
    press_live(bot, "said", WATCHER)
    press_live(bot, "m:horoscope", PLAYER)
    press_live(bot, "z:leo", WATCHER)
    assert "к какому сроку" in bot.sent[-1].text
    press_live(bot, "d:event", WATCHER)
    assert "К событию" in bot.sent[-1].text and "Условия, потом ждать" in labels_of(bot.sent[-1])
    press_live(bot, "r:g2", PLAYER)
    assert "Как утверждение" in " ".join(labels_of(bot.sent[-1]))
    press_live(bot, "say:idea", PLAYER)
    assert "как тебе эта трактовка" in bot.sent[-1].text
    press_live(bot, "feedback:maybe", WATCHER)
    assert "Есть над чем подумать" in bot.sent[-1].text
    assert current().message_id == panel and len(bot.sent) == 1
    assert any(r["data"].get("kind") == "reaction" and r["data"]["reaction"] == "maybe" for r in events())


def test_live_spoken_claim_survives_client_reaction_and_cautious_farewell(bot, events, wallets):
    start_live(bot)
    seat_live(bot)
    press_live(bot, "m:tarot", PLAYER)
    press_live(bot, "pair:ha", PLAYER)
    press_live(bot, "r:t2", PLAYER)
    stale = textui.encode(live.build_view(current()), "say:claim")
    press_live(bot, "say:claim", PLAYER)
    step = current().step
    assert "отвечает клиент" in press_live(bot, "feedback:yes", PLAYER).answers[0]
    assert current().step == step
    duplicate = callback(bot, stale, user_id=PLAYER, message_id=current().message_id)
    asyncio.run(guru_salon.salon_callback(duplicate))
    assert current().step == step and len(current().voiced) == 1
    press_live(bot, "feedback:no", WATCHER)
    predict_live(bot)
    assert "Утверждение:" in bot.sent[-1].text and "Не согласен" in bot.sent[-1].text
    press_live(bot, "a:maybe", PLAYER)
    assert current().confidence == "see" and "Я отчётливо вижу" in bot.sent[-1].text
    press_live(bot, "v:miss", WATCHER)
    assert current() is None and wallets.balance(CHAT, PLAYER) == -450
    assert events()[-1]["data"]["voiced"] == [["t2", "claim"]]


# --- компактный диалог -------------------------------------------------------

def open_dialog(bot, mode="log", page=0, user_id=PLAYER, session=None):
    session = session or current()
    query = callback(bot, textui.dialog_data(session.session_id, session.step, mode, page),
                     user_id=user_id, message_id=session.message_id)
    asyncio.run(guru_salon.salon_callback(query))
    return query


def test_dialog_history_and_return_do_not_send_messages_or_make_moves(bot, events):
    start(bot)
    session = current()
    first_words = session.client.render(session.client.story.told[0])
    press(bot, "c:stop")
    screen, step, recorded = bot.sent[-1].text, session.step, len(events())
    open_dialog(bot)
    assert textui.escape(first_words) in bot.sent[-1].text
    assert "↩ К приёму" in labels_of(bot.sent[-1])
    open_dialog(bot, "screen")
    assert bot.sent[-1].text == screen
    assert session.step == step and len(events()) == recorded and len(bot.sent) == 1 and bot.photo_sends == 1


def test_finished_dialog_is_readable_without_repaying_the_fee(bot, events, wallets):
    session = start_seance(bot)
    press_seance(bot, *EVADE)
    balance, recorded = wallets.balance(CHAT, PLAYER), len(events())
    open_dialog(bot, session=session)
    assert "Заходит Людмила" in bot.sent[-1].text and current() is None
    open_dialog(bot, "screen", session=session)
    assert "Развязка:" in bot.sent[-1].text
    assert wallets.balance(CHAT, PLAYER) == balance and len(events()) == recorded
    assert len(bot.sent) == 1 and bot.photo_sends == 1


def test_dialog_rejects_spectators_and_stale_navigation(bot, events):
    start(bot)
    session = current()
    old_data = textui.dialog_data(session.session_id, session.step, "log")
    edits = len(bot.edits)
    assert "мадам Зоя" in open_dialog(bot, user_id=WATCHER).answers[0] and len(bot.edits) == edits
    press(bot, "c:stop")
    edits = len(bot.edits)
    query = callback(bot, old_data, message_id=session.message_id)
    asyncio.run(guru_salon.salon_callback(query))
    assert "устарел" in query.answers[0] and len(bot.edits) == edits


def test_deleted_panel_is_recreated_once_and_new_buttons_work(bot, events, monkeypatch):
    from aiogram.exceptions import TelegramBadRequest

    start(bot)
    session = current()
    old_id, original = session.message_id, bot.edit_message_text

    async def deleted(**kwargs):
        if kwargs["message_id"] == old_id:
            raise TelegramBadRequest(method=None, message="message to edit not found")
        return await original(**kwargs)

    monkeypatch.setattr(bot, "edit_message_text", deleted)
    press(bot, "c:stop")
    assert session.message_id != old_id and len(bot.sent) == 2
    press(bot, "go")
    assert session.client.phase == "who" and len(bot.sent) == 2 and bot.photo_sends == 1


def test_missing_illustration_is_replaced_without_recreating_the_dialog(bot, events, monkeypatch):
    from aiogram.exceptions import TelegramBadRequest

    start(bot)
    session = current()
    old_id = session.dialog.media_id

    async def deleted(**kwargs):
        raise TelegramBadRequest(method=None, message="message to edit not found")

    monkeypatch.setattr(bot, "edit_message_media", deleted)
    press(bot, "c:stop")
    press(bot, "m:tarot")
    assert session.dialog.media_id != old_id and session.client.phase == "interpret"
    assert len(bot.sent) == 1 and bot.photo_sends == 2


def test_my_salon_button_opens_the_pressers_salon_without_changing_the_game(bot, events, wallets):
    start(bot)
    session = current()
    wallets.apply(CHAT, WATCHER, "Гоша", 4000)
    wallets.buy(CHAT, WATCHER, "Гоша", "tea", 3000)
    assert textui.MENU_SALON in labels_of(bot.sent[-1])
    press_menu(bot, "salon", user_id=WATCHER)
    assert "Гоша" in bot.scenes[-1].caption and "куплено 1 из" in bot.scenes[-1].caption
    assert current() is session and session.step == 0
