"""Развитие салона: что можно купить за деньги из кассы и что это даёт. Без Telegram.

Покупка остаётся навсегда и работает со следующей партии. Ядро получает список ключей
купленного и превращает его в ``Perks``; где хранятся покупки, оно не знает.

Кроме покупок в салоне копятся подарки клиентов (``GIFTS``): по одному на тип клиента,
достаётся за попадание. Подарки ничего не дают, кроме места на полке: это коллекция.
У каждого своя история; полку целиком, с пустыми местами, отдаёт ``shelf``.

В живом приёме клиент — человек, поэтому настроение и реклама там не работают. Действуют
надбавка к заработку, дополнительный вопрос и повтор одного гадания. Инструменты
не раскрывают анкету и не подбирают трактовки под человека.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Iterable, Mapping

_NO_QUALITY: Mapping[str, float] = MappingProxyType({})


@dataclass(frozen=True)
class Perks:
    fee: float = 0.0  # надбавка к заработку, доля
    clients: int = 0  # лишние клиенты в смене
    questions: int = 0  # лишние уточнения на клиента
    readings: int = 0  # лишние гадания на клиента
    quality: Mapping[str, float] = field(default_factory=lambda: _NO_QUALITY)  # метод → чаще верные толкования
    accuracy: float = 0.0  # реакции клиента честнее
    deadline: float = 0.0  # гороскоп подсказывает срок, с такой вероятностью верный
    trust: int = 0  # стартовое доверие
    satisfaction: int = 0  # стартовое довольство
    soft_questions: bool = False  # вопросы не портят настроение, скептик записывает их реже
    skeptic: float = 1.0  # множитель шанса скептика
    forgive: int = 0  # сколько разоблачений за смену обходятся без штрафа и потери легенды
    rituals: tuple[str, ...] = ()  # реплики при входе клиента; {name} — его имя


NO_PERKS = Perks()


@dataclass(frozen=True)
class Item:
    key: str
    emoji: str
    name: str
    short: str  # подпись на кнопке
    price: int
    group: str
    note: str  # что даёт
    perks: Perks


TOOL_QUALITY = 0.6  # хороший инструмент почти всегда оставляет два толкования, и верное среди них
PROPS = "props"
PROMO = "promo"
COMFORT = "comfort"
COLLECTION = "collection"
LUXURY = "luxury"
GROUP_TITLES = MappingProxyType({PROPS: "🔮 Реквизит: точнее гадать", PROMO: "📣 Реклама: больше клиентов и денег", COMFORT: "🛋 Уют: настроение клиента"})

ITEMS: Mapping[str, Item] = MappingProxyType({item.key: item for item in (
    Item("deck", "🃏", "Колода с золотым обрезом", "Колода", 3500, PROPS,
         "Таро почти всегда указывает верно", Perks(quality=MappingProxyType({"tarot": TOOL_QUALITY}))),
    Item("loupe", "🔍", "Лупа хироманта", "Лупа", 2500, PROPS,
         "ладонь почти всегда читается верно", Perks(quality=MappingProxyType({"palm": TOOL_QUALITY}))),
    Item("almanac", "🌙", "Лунный альманах", "Альманах", 5000, PROPS,
         "гороскоп точнее и подсказывает срок",
         Perks(quality=MappingProxyType({"horoscope": TOOL_QUALITY}), deadline=0.75)),
    Item("bowl", "🥣", "Поющая чаша", "Чаша", 2500, PROPS,
         "энергетика почти всегда звучит верно", Perks(quality=MappingProxyType({"energy": TOOL_QUALITY}))),
    Item("ledger", "📒", "Тетрадка сплетен", "Тетрадка", 12000, PROPS,
         "ещё один вопрос клиенту", Perks(questions=1)),
    Item("ball", "🔮", "Настоящий хрустальный шар", "Шар", 7000, PROPS,
         "ещё одно гадание на клиента", Perks(readings=1)),
    Item("mirror", "🪞", "Зеркало за спиной клиента", "Зеркало", 5000, PROPS,
         "реакции клиента честнее", Perks(accuracy=0.15)),
    Item("flyers", "📰", "Объявления на подъездах", "Объявления", 4000, PROMO,
         "заработок +10%", Perks(fee=0.10)),
    Item("neon", "💡", "Неоновая вывеска «МАГИЯ»", "Вывеска", 8000, PROMO,
         "заработок ещё +15%", Perks(fee=0.15)),
    Item("reviews", "⭐", "Купленные отзывы", "Отзывы", 18000, PROMO,
         "четвёртый клиент в смену", Perks(clients=1)),
    Item("zina", "🚪", "Тётя Зина на входе", "Тётя Зина", 2500, PROMO,
         "скептиков пускает вдвое реже", Perks(skeptic=0.5)),
    Item("candles", "🕯", "Свечи с запахом денег", "Свечи", 2500, COMFORT,
         "клиент сразу доверяет больше", Perks(trust=15, rituals=("🕯 На столе горят свечи. {name} перестаёт оглядываться.",))),
    Item("tea", "🫖", "Чай с чабрецом", "Чай", 3000, COMFORT,
         "сеанс нравится сильнее", Perks(satisfaction=18, rituals=("🫖 Мадам наливает чай с чабрецом. {name} греет руки о чашку.",))),
    Item("armchair", "🛋", "Кресло, из которого трудно встать", "Кресло", 4000, COMFORT,
         "вопросы не портят настроение клиента",
         Perks(soft_questions=True, satisfaction=6, rituals=("🛋 {name} садится в кресло и понимает, что встать будет непросто.",))),
    Item("cat", "🐈‍⬛", "Чёрный кот", "Кот", 6000, COMFORT,
         "первое разоблачение за смену обходится без штрафа и потери легенды",
         Perks(forgive=1, rituals=("🐈‍⬛ Чёрный кот забирается клиенту на колени. Сопротивление бесполезно.",))),
)})

COLLECTION_ITEMS = MappingProxyType({key: Item(key, emoji, name, name, price, COLLECTION, note, NO_PERKS)
         for key, emoji, name, price, note in (
             ("atlas", "🌌", "Атлас звёзд Байера", 18000, "Репринт с медных досок. На полях видны пометки прежней владелицы."),
             ("silk", "🪡", "Шёлковая скатерть для расклада", 24000, "Плотный шёлк цвета тёмного мха с вышивкой по краю."),
             ("cabinet", "🗄", "Ореховый шкаф для реликвий", 36000, "Стеклянные дверцы, старые латунные ключи и место для драгоценных мелочей."),
             ("clock", "🕰", "Каминные часы из бронзы", 48000, "Механизм заводится ключом. На четверть часа отбивает два негромких удара."),
             ("tapestry", "🌠", "Гобелен «Ночное небо»", 64000, "На тёмной шерсти вышиты созвездия и едва заметная линия горизонта."),
             ("astrolabe", "🧭", "Астролябия мастера из Толедо", 90000, "В бронзовом диске прорезаны дуги. Край отполирован пальцами прежних хозяев."),
             ("orrery", "🪐", "Механический планетарий", 140000, "Ручная заводка приводит в движение латунные планеты. Открывает большой кабинет."),
         )})
LUXURY_ITEMS = MappingProxyType({key: Item(key, emoji, name, name, price, LUXURY, note, NO_PERKS)
         for key, emoji, name, price, note in (
             ("luxury-serpent", "💍", "Перстень Змеиного Совета", 18500,
              "Изумруд вырезан из одного куска. Его обвивает змея с крошечными золотыми чешуйками."),
             ("luxury-nightingale", "🐦", "Заводной соловей", 68000,
              "Латунная птица с часовым механизмом в резной клетке. Говорят, её пение заводит даже часы."),
             ("luxury-obsidian", "🪞", "Обсидиановое зеркало ночи", 250000,
              "Чёрное стекло обрамлено солнечными лучами из позолоченной бронзы. При свете свечи видны звёзды."),
             ("luxury-goldendeck", "🃏", "Колода из чистого золота", 750000,
              "Двадцать две пластины ручной чеканки лежат в футляре, обитом шёлком. Каждая весит как семейная тайна."),
             ("luxury-celestial", "🌌", "Небесная сфера императорского двора", 3500000,
              "Латунные орбиты, планеты из самоцветов и механизм, который пережил трёх хранителей дворца."),
             ("luxury-throne", "👑", "Трон Верховной Прорицательницы", 12000000,
              "Синяя парча, золочёное дерево и корона солнца над спинкой. Достоин салона, известного на весь мир."),
         )})
ALL_ITEMS = MappingProxyType({**ITEMS, **COLLECTION_ITEMS, **LUXURY_ITEMS})

# Реплика в чат при покупке. Игрок для клиентов — «мадам» независимо от пола.
PURCHASE_LINES: Mapping[str, str] = MappingProxyType({
    "deck": "🃏 Мадам {name} купила колоду с золотым обрезом. Карты теперь врут реже, а стоят как почка.",
    "loupe": "🔍 Мадам {name} купила лупу хироманта. На ладонях теперь видно даже долги.",
    "almanac": "🌙 Мадам {name} купила лунный альманах. Звёзды наконец-то называют сроки.",
    "bowl": "🥣 Мадам {name} купила поющую чашу. Соседи уже стучат.",
    "ledger": "📒 Мадам {name} купила тетрадку сплетен. Теперь есть о чём спросить.",
    "ball": "🔮 Мадам {name} купила настоящий хрустальный шар. Старый оказался плафоном.",
    "mirror": "🪞 Мадам {name} купила зеркало за спиной клиента. Врать лицом стало труднее.",
    "flyers": "📰 Мадам {name} купила объявления на подъездах. «Верну мужа, сниму порчу, оформлю вычет».",
    "neon": "💡 Мадам {name} купила неоновую вывеску «МАГИЯ». Буква Г уже мигает.",
    "reviews": "⭐ Мадам {name} купила отзывы. Двенадцать человек довольны, трое из них существуют.",
    "zina": "🚪 Мадам {name} купила тётю Зину. Скептиков теперь разворачивают прямо на лестнице.",
    "candles": "🕯 Мадам {name} купила свечи с запахом денег. Клиенты доверяют, ещё не сев.",
    "tea": "🫖 Мадам {name} купила чай с чабрецом. Сеанс нравится даже тем, кто не любит чабрец.",
    "armchair": "🛋 Мадам {name} купила кресло, из которого трудно встать. Вопросы теперь терпят: деваться некуда.",
    "cat": "🐈‍⬛ Мадам {name} купила чёрного кота. Кот пока не в курсе.",
})

GUEST = "guest"  # клиент без примет на рисунке салона: живой человек из чата


@dataclass(frozen=True)
class Gift:
    """Подарок благодарного клиента. Ключ — тип клиента: от каждого типа подарок один."""

    key: str
    emoji: str
    name: str
    line: str  # как клиент его оставляет; {name} — имя клиента
    giver: str  # тип клиента в родительном падеже: «от кого» на полке
    story: str  # история вещи для просмотра полки: одна-две фразы, без имени и пола клиента


GIFTS: Mapping[str, Gift] = MappingProxyType({gift.key: gift for gift in (
    Gift("skeptic", "📓", "блокнот скептика", "{name} молча кладёт на стол свой блокнот. Последняя запись зачёркнута.",
         "скептика", "Сорок страниц о том, как мадам это делает. На последней одно слово, «совпадение», и оно зачёркнуто трижды."),
    Gift("jealous", "🔭", "бинокль", "{name} оставляет бинокль: «Мне больше не надо. Теперь у меня есть вы».",
         "ревнивой", "Три года смотрел в чужие окна и ни разу не увидел ничего хорошего. На полке отдыхает: смотрит в стену."),
    Gift("businessman", "📇", "визитка с золотым тиснением", "{name} кладёт визитку с золотым тиснением: «Звоните. Только не в конце квартала».",
         "бизнесмена", "Золото на ней настоящее, а должность уже третья. Номер просили никому не давать, особенно налоговой."),
    Gift("romantic", "🌹", "засушенная роза", "{name} достаёт из книжки засушенную розу и оставляет на память.",
         "влюблённой", "Лежала в книжке с первого свидания на случай, если всё кончится плохо. Не кончилось, и роза осталась без работы."),
    Gift("granny", "🥒", "банка огурцов", "{name} ставит на стол трёхлитровую банку огурцов. Отказаться нельзя.",
         "бабушки", "Засол позапрошлого года, рецепт не выдаётся даже под гипнозом. Банку велено вернуть."),
    Gift("blogger", "💡", "кольцевая лампа", "{name} дарит кольцевую лампу: «Вам нужен свет получше. И отметьте меня».",
         "блогерши", "В её свете плафон от люстры сходит за хрустальный шар. Отметить кого-нибудь в ответ мадам так и не собралась."),
    Gift("conspiracy", "🛸", "шапочка из фольги", "{name} снимает шапочку из фольги: «Вам нужнее. Вас уже слушают».",
         "конспиролога", "Три слоя, блестящей стороной наружу. С тех пор как она на полке, телефон в салоне ловит хуже: значит, работает."),
    Gift("student", "📘", "зачётка", "{name} забывает на столе зачётку. Возвращаться за ней явно не собирается.",
         "студента", "Внутри сплошное «удовл.», и то вымоленное. Обратно за ней никто не пришёл: видимо, сбылось что-то поважнее сессии."),
    Gift("tycoon", "🪙", "золотой слиток", "{name} оставляет на чай небольшой слиток. Проба 999, сдачи не надо.",
         "олигарха", "Оставлен на чай, проба 999. Разменять его негде во всём районе, поэтому он просто лежит и немного прогибает полку."),
    Gift("desperate", "🧲", "подкова на удачу", "{name} снимает с шеи подкову на удачу: «Мне она уже помогла».",
         "отчаявшегося", "Годами висела на шее концами вниз, и удача из неё вытекала. Мадам положила её как надо: теперь копит."),
)})
GIFT_LINE = "🎁 {line} Подарок встаёт на полку: {count} из {total}."
GIFTS_COMPLETE_LINE = "🏛 Полка заполнена: в салоне теперь музей благодарных клиентов."

METHOD_TITLES = MappingProxyType({"tarot": "Таро", "palm": "ладонь", "horoscope": "гороскоп", "energy": "энергетика"})

RANKS = (
    (12, "Храм всех религий сразу"),
    (8, "Академия тайных наук"),
    (4, "Салон на втором этаже"),
    (1, "Кабинет в подвале"),
    (0, "Каморка за гаражами"),
)


def owned_items(keys: Iterable[str], *, catalog: Mapping[str, Item] = ITEMS) -> tuple[Item, ...]:
    """Купленное в порядке витрины. Неизвестные ключи (старый файл) пропускаются."""
    wanted = set(keys)
    return tuple(item for item in catalog.values() if item.key in wanted)


def owned_gifts(keys: Iterable[str]) -> tuple[Gift, ...]:
    """Подарки в порядке полки. Неизвестные ключи пропускаются."""
    wanted = set(keys)
    return tuple(gift for gift in GIFTS.values() if gift.key in wanted)


def shelf(keys: Iterable[str]) -> tuple[tuple[Gift, bool], ...]:
    """Вся полка по порядку: каждый подарок и стоит ли он уже у мадам."""
    wanted = set(keys)
    return tuple((gift, gift.key in wanted) for gift in GIFTS.values())


def gift_icons(keys: Iterable[str]) -> str:
    return " ".join(gift.emoji for gift in owned_gifts(keys))


def perks_of(keys: Iterable[str]) -> Perks:
    """Сложить эффекты купленного."""
    items = owned_items(keys)
    quality: dict[str, float] = {}
    for item in items:
        for method, bonus in item.perks.quality.items():
            quality[method] = quality.get(method, 0.0) + bonus
    skeptic = 1.0
    for item in items:
        skeptic *= item.perks.skeptic
    return Perks(
        fee=sum(item.perks.fee for item in items),
        clients=sum(item.perks.clients for item in items),
        questions=sum(item.perks.questions for item in items),
        readings=sum(item.perks.readings for item in items),
        quality=MappingProxyType(quality),
        accuracy=sum(item.perks.accuracy for item in items),
        deadline=max((item.perks.deadline for item in items), default=0.0),
        trust=sum(item.perks.trust for item in items),
        satisfaction=sum(item.perks.satisfaction for item in items),
        soft_questions=any(item.perks.soft_questions for item in items),
        skeptic=skeptic,
        forgive=sum(item.perks.forgive for item in items),
        rituals=tuple(line for item in items for line in item.perks.rituals),
    )


def rank(count: int) -> str:
    return next(title for threshold, title in RANKS if count >= threshold)


def room_rank(keys: Iterable[str]) -> str:
    owned = set(keys) & ALL_ITEMS.keys()
    return rank(max(12, len(owned)) if "orrery" in owned else len(owned))


def describe(keys: Iterable[str]) -> str | None:
    """Строка о салоне для начала смены. Пока ничего не куплено, сказать нечего."""
    items = owned_items(keys, catalog=ALL_ITEMS)
    if not items:
        return None
    owned = [item.key for item in items]
    return f"🏠 {room_rank(owned)}: {icons(owned)}"


def icons(keys: Iterable[str]) -> str:
    return " ".join(item.emoji for item in owned_items(keys, catalog=ALL_ITEMS))


def effects(keys: Iterable[str]) -> list[str]:
    """Что приносит всё купленное вместе, короткими фразами."""
    perks = perks_of(keys)
    result: list[str] = []
    if perks.fee:
        result.append(f"заработок +{round(perks.fee * 100)}%")
    if perks.clients:
        result.append(f"клиентов в смену +{perks.clients}")
    if perks.questions:
        result.append(f"вопросов +{perks.questions}")
    if perks.readings:
        result.append(f"гаданий +{perks.readings}")
    if perks.quality:
        result.append("точнее: " + ", ".join(title for method, title in METHOD_TITLES.items() if method in perks.quality))
    if perks.deadline:
        result.append("гороскоп называет срок")
    if perks.accuracy:
        result.append("реакции честнее")
    if perks.trust:
        result.append(f"доверие +{perks.trust}")
    if perks.satisfaction:
        result.append(f"довольство +{perks.satisfaction}")
    if perks.soft_questions:
        result.append("вопросы не портят настроение")
    if perks.skeptic < 1:
        result.append("скептиков вдвое меньше")
    if perks.forgive:
        result.append("кот прикрывает разоблачение")
    return result


def refusal(key: str, balance: int, keys: Iterable[str], *, catalog: Mapping[str, Item] = ITEMS) -> str | None:
    """Почему купить нельзя; ``None``, если можно."""
    item = catalog.get(key)
    if item is None:
        return "Такого в лавке нет."
    if key in set(keys):
        return f"{item.name} уже стоит в салоне."
    if max(balance, 0) < item.price:
        return f"Не хватает {item.price - max(balance, 0):,} ₽.".replace(",", " ")
    return None
