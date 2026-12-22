"""A path through a client's dream. Coordinates and rewards are server-owned."""
import random

from games.guru import salon

GROUP = "dreams"
ENDING_FEES = {2: 150, 3: 350}
RELICS = {key: salon.Item(key, icon, name, name, price, GROUP, note, salon.NO_PERKS)
          for key, icon, name, price, note in (
              ("feather", "🪶", "Перо рассвета", 450, "Один раз пройдите по диагонали между картами."),
              ("moth", "🦋", "Полуночный мотылёк", 1700, "Превратите все кошмары в звёзды до конца сна."),
              ("hourglass", "⌛", "Песок вчерашнего дня", 4600, "Добавьте два шага к запасу сна."),
              ("portal", "🌀", "Дверь без дома", 12500, "Один раз перейдите на любую свободную карту."),
              ("crescent", "🌙", "Серп из лунного серебра", 32000, "Удвойте очки за все собранные звёзды."),
          )}

# Visitor, opening, ordered images, early and complete conclusions.
TALES = (
    ("romantic.pilot", "Мира", "Он улетел в четверг. С тех пор каждый четверг мне снится море над крышами. Боюсь увидеть, куда он плыл.",
     ("whale", "lighthouse", "globe"),
     "Мира оставляет свет на кухне. Впервые за год она ждёт его без чемодана в прихожей.",
     "На глобусе Мира находит их собственный дом. Утром покупает билет. На этот раз летит она."),
    ("granny.garage", "Зоя", "В гараже покойного мужа тикает мотор. Ключ у меня на шее, а открыть боюсь. Вдруг он там всё ещё чинит свою развалюху?",
     ("clocks", "mechanic", "sunflowers"),
     "Зоя садится у ворот. Весь вечер они с соседом спорят, как правильно выставить зажигание.",
     "За машиной выросли подсолнухи. Зоя звонит внуку. «Саша, у деда тут целое лето осталось»."),
    ("student.expel", "Тимур", "Каждую ночь я сдаю экзамен в пустом зале. На месте декана сидит лиса. И ведь я ей уже дважды заносил сыр.",
     ("fox", "bricks", "snail"),
     "Тимур решает взять академический отпуск. Лисе на всякий случай оставляет свой номер.",
     "За стеной улитка несёт на себе университет. Тимур смеётся. «Так вот почему я всё время опаздываю!»"),
    ("desperate.cat", "Борис", "Кот пропал месяц назад. Ночью я слышу, как он скребётся со дна колодца. У нас на районе одни многоэтажки.",
     ("well", "fishes", "crows"),
     "Борис расклеивает объявления у рыбного рынка. Продавщица узнаёт наглеца по описанию.",
     "Вороны слетаются на чердак. Борис идёт за ними и возвращается с котом и тремя чужими котятами."),
    ("businessman.raf", "Аркадий", "Во сне у меня кондитерская. Люди платят воспоминаниями. Вчера я отдал всю сдачу за один запах.",
     ("lemon", "porcelain", "fruits"),
     "Аркадий вспоминает мамину чашку. В меню появляется чай с лимоном за одно доброе слово.",
     "Оказывается, это запах грушевого варенья. Аркадий закрывает кафе на выходные и едет к маме."),
    ("jealous.detective", "Таисия", "Слежу за мужем третью ночь. Залезает в шкаф, а выходит из него маленький, с хоботом. Мне бы понять, куда он девает костюм.",
     ("beetle", "elephant", "asteroids"),
     "Таисия покупает на двоих билеты в цирк. Муж молча достаёт из шкафа два билета на тот же ряд.",
     "Среди астероидов висит его пиджак. Таисия просыпается и впервые рассказывает мужу свой сон. Теперь они оба хотят продолжения."),
)


def adjacent(a, b):
    return sum(abs(x - y) for x, y in zip(divmod(a, 4), divmod(b, 4))) == 1


def create(index, rng=None):
    rng = rng or random.SystemRandom()
    # Reserve one guaranteed six-step solution, then shuffle the detours.
    while True:
        path = [rng.randrange(16)]
        while len(path) < 7:
            options = [n for n in range(16) if n not in path and adjacent(path[-1], n)]
            if not options:
                break
            path.append(rng.choice(options))
        if len(path) == 7:
            break
    board = ["mist"] * 16
    board[path[0]] = "start"
    for pos, art in zip((2, 4, 6), TALES[index][3]):
        board[path[pos]] = art
    for pos in rng.sample([1, 3, 5], 2):
        board[path[pos]] = "star"
    for cell, kind in zip(rng.sample([i for i in range(16) if i not in path], 7),
                          ["thorn"] * 3 + ["star"] * 4):
        board[cell] = kind
    return dict(index=index, board=board, path=path[:1], steps=7, found=0, stars=0,
                used=None, armed=None, result=None)


def options(game):
    current = game["path"][-1]
    if not game["steps"] or game["found"] == 3 or game["result"]:
        return []
    def reachable(n):
        if game["armed"] == "portal":
            return True
        if game["armed"] == "feather":
            return abs(n // 4 - current // 4) == abs(n % 4 - current % 4) == 1
        return adjacent(current, n)
    targets = TALES[game["index"]][3]
    return [n for n, card in enumerate(game["board"]) if n not in game["path"] and reachable(n)
            and (card not in targets or card == targets[game["found"]])]


def unavailable(game):
    blocked = {}
    for key in ("feather", "portal"):
        if not options(dict(game, armed=key)):
            blocked[key] = "Нет свободной диагонали" if key == "feather" else "Нет доступной карты"
    if not any(card == "thorn" and i not in game["path"] for i, card in enumerate(game["board"])) or not game["steps"] or game["found"] == 3:
        blocked["moth"] = "Впереди нет кошмаров"
    if not options(dict(game, steps=game["steps"]+2, armed=None)):
        blocked["hourglass"] = "Продлить путь отсюда нельзя"
    if not game["stars"] and not options(dict(game, armed=None)):
        blocked["crescent"] = "Нет собранных звёзд"
    return blocked


def score(game):
    base = (0, 0, 450, 1200)[game["found"]]
    return base + game["stars"] * (300 if game["used"] == "crescent" else 150) if base else 0


def ending_fee(game, album):
    key = f'{game["index"]}-{game["found"]}'
    return 0 if key in album else ENDING_FEES.get(game["found"], 0)


def entitled_income(album):
    return sum(fee for index in range(len(TALES)) for ending, fee in ENDING_FEES.items()
               if f"{index}-{ending}" in album)


def corrected_income(income, album):
    return min(income, entitled_income(album))


def play(game, action, value, owned):
    if game["result"]:
        raise ValueError("Сон уже завершён.")
    if action == "step" and type(value) is int and value in options(game):
        kind = game["board"][value]
        game["path"].append(value)
        game["steps"] = max(0, game["steps"] - (2 if kind == "thorn" else 1))
        game["found"] += int(kind in TALES[game["index"]][3])
        game["stars"] += int(kind == "star")
        if game["armed"]:
            game["used"], game["armed"] = game["armed"], None
    elif action == "use" and value in RELICS and value in owned and not game["used"]:
        reason = unavailable(game).get(value)
        if reason:
            raise ValueError(reason)
        game["armed"] = None
        if value in ("feather", "portal"):
            game["armed"] = value
            return
        if value == "hourglass":
            game["steps"] += 2
        if value == "moth":
            game["board"] = ["star" if c == "thorn" else c for c in game["board"]]
        game["used"] = value
    elif action == "cancel" and game["armed"]:
        game["armed"] = None
    elif action == "wake":
        game["result"] = {"score": score(game), "ending": game["found"]}
    else:
        raise ValueError("Так пройти нельзя.")


def view(game, album=None):
    if not game:
        return None
    face, name, intro, targets, early, full = TALES[game["index"]]
    result = game["result"]
    message = None
    if result:
        message = {2: early, 3: full}.get(game["found"], "Сон растаял. «Дайте мне ещё минутку. Я почти помню…»")
    # Older completed games stored score and currency as the same amount.
    if result and "score" not in result:
        result = dict(result, score=result["fee"], fee=0)
    return dict(game, result=result, fee=ending_fee(game, album or {}), score=score(game),
                name=name, face=face, intro=intro, targets=targets, options=options(game),
                blocked=unavailable(game), message=message)
