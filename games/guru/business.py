"""Private city simulation. Only whole server-time shifts can generate money."""
from copy import deepcopy
import secrets

SHIFT = 900
# name, activity, opening cost, receipts per shift, rent
SITES = (
    ("Прилавок", "Амулеты от сглаза и нежелательных звонков.", 0, 38, 8),
    ("Свечная", "Отливает свечи из воска. Остатки уходят в лавку.", 2800, 74, 16),
    ("Лавка", "Продаёт колоды, обереги и свечи из своей мастерской.", 8500, 142, 35),
    ("Салон", "Вторая смена гадает без вас. Кофейную гущу берут у соседей.", 24000, 285, 78),
    ("Школа", "Обучает тарологов и продлевает работу всей сети без вас.", 72000, 510, 120),
    ("Бани", "Центр снятия порчи. В особо тяжёлых случаях топят дважды.", 185000, 960, 240),
)
UPGRADES = ((1200, 4500), (5000, 12500), (13000, 31000), (36000, 84000),
            (105000, 240000), (265000, 590000))
# name, speciality, hiring cost, wages, character
STAFF = (
    ("Ангелина", 3, 900, 6, "Я карты не путаю. Это у вас два будущих."),
    ("Аркадий", 5, 7200, 15, "Маг в пятом поколении. Папа был электриком, это считается."),
    ("Светлана", 2, 2600, 9, "У мёртвых спрошу лично, где накладная."),
    ("Влад", 0, 550, 4, "На каждый амулет дам гарантию до первой беды."),
    ("Баба Агафья", 5, 9200, 16, "Порчу снимаю веником. Иногда прямо с вешалки."),
    ("Федот", 1, 1250, 7, "Мои свечи горят даже на родительском собрании."),
    ("Лейла", 3, 4600, 12, "Судьбу вижу в деталях. Оплату тоже."),
    ("Роза", 0, 750, 5, "Берите два. Один будет оберегать второй."),
    ("Профессор Лунь", 4, 8500, 14, "Пересдача прорицания была вчера. Кто знал, тот пришёл."),
    ("Белла", 4, 6300, 13, "Научу слышать голоса даже на задней парте."),
    ("Сева", 1, 1650, 8, "Воск помнит всё. Особенно мои отпечатки."),
    ("Зинаида", 2, 3200, 10, "Без чека в прошлую жизнь не возвращаем."),
)
DISTRICTS = (
    ("Сенной рынок", "Эльвира", "Ванга рядом", 18000, 80, "Я тут ваши листовки уже лет пять как предвидела."),
    ("Лунная набережная", "Барон Фома", "Таро на районе", 115000, 380, "У меня даже колода краплёная. Звёздами."),
    ("Верхний город", "Аделаида", "Порча и сыновья", 650000, 1700, "Район мой по завещанию. Завещание ещё пишут."),
)
EVENTS = (
    ("Кот занял кассу", "За фото с кассиром уже выстроилась очередь. Сам кассир требует шпроты.",
     "Устроить фотосессию", "Отдать коту ключи от склада"),
    ("Ретроградная доставка", "Курьер привёз заказ, который вы сделаете в четверг.",
     "Позвать местную газету", "Принять груз из будущего"),
    ("Скандал в эфире", "Блогерша объявила вас шарлатанами. Зрители просят адрес.",
     "Дать адрес и схему проезда", "Обменять интервью на партию воска"),
    ("Ночной аудит", "Дух ревизора требует показать белую магию и белую бухгалтерию.",
     "Открыть двери для публики", "Вызвать дух кладовщика"),
    ("Пропала тень", "Клиент забыл тень у прилавка. Теперь она работает за двоих.",
     "Поставить тень у витрины", "Отправить тень в свечную"),
)
PRICES = ((5, 12), (3, 22), (1, 48))
AD_COSTS = (350, 1700, 6500)


def new(now):
    return dict(last=now, levels=[0]*6, team={}, districts=[
        dict(share=0, ads=0, owned=False) for _ in DISTRICTS],
        stock=0, price=1, turns=0, event=None, news=0, earned=0, spent=0,
        worth=0, report=None, boost=0)


def capacity(city):
    return (12, 24, 24, 48)[city["levels"][4]] * 4


def power(city, d):
    area = city["districts"][d]
    levels = sum(city["levels"][2*d:2*d+2])
    staff = sum(1 + worker["skill"] + 2 * worker["manager"]
                for worker in city["team"].values() if worker["site"] // 2 == d)
    attack = levels*2 + staff + (6 if area["ads"] else 0)
    # Opponents run a two-hour promotion every six hours.
    defence = 4 + 2*d + (4 if (city["turns"] + 8*d) % 24 >= 16 else 0)
    return attack, defence


def shift(city):
    report = dict(sales=0, rent=0, wages=0, wax=0, made=0, sold=0, branches=0)
    for d, area in enumerate(city["districts"]):
        attack, defence = power(city, d)
        if area["owned"]:
            report["branches"] += DISTRICTS[d][4]
        elif attack:
            area["share"] = min(95, max(0, area["share"] + max(-4, min(6, attack - defence))))
        area["ads"] = max(0, area["ads"] - 1)
    for i, level in enumerate(city["levels"]):
        if not level:
            continue
        area = city["districts"][i//2]
        bonus = (25 if area["share"] >= 51 else 0) + (15 if city["boost"] else 0)
        wages = 0
        for key, worker in city["team"].items():
            if worker["site"] != i:
                continue
            _, specialty, _, pay, _ = STAFF[int(key)]
            wages += pay * (2 if worker["manager"] else 1)
            bonus += 22 + 10*worker["skill"] + (28 if specialty == i else 0)
            bonus += 15 if worker["loyalty"] >= 80 else 0
            worker["loyalty"] = min(100, max(0, worker["loyalty"] +
                                             (2 if worker["manager"] else 1 if specialty == i else -1)))
            worker["xp"] += 1
        revenue = SITES[i][3] * level * (100 + bonus) // 100
        rent = SITES[i][4] * level
        report["sales"] += revenue
        report["rent"] += rent
        report["wages"] += wages
        if i == 1:
            made = min(level*2, 80 - city["stock"] - city.get("listed", {}).get("stock", 0))
            city["stock"] += made
            report["wax"] = made*4
            report["made"] = made
        if i == 2:
            demand, price = PRICES[city["price"]]
            sold = min(max(0, city["stock"] - city.get("keep", 0)), demand * level)
            city["stock"] -= sold
            report["sales"] += sold * price
            report["sold"] = sold
    city["boost"] = max(0, city["boost"] - 1)
    city["turns"] += 1
    report["profit"] = report["sales"] + report["branches"] - report["rent"] - report["wages"] - report["wax"]
    return report


def advance(city, now):
    if not any(city["levels"]):
        return None
    elapsed = max(0, (now - city["last"]) // SHIFT)
    if not elapsed:
        return None
    count = min(elapsed, capacity(city))
    totals = {"shifts": count}
    for _ in range(count):
        for key, value in shift(city).items():
            totals[key] = totals.get(key, 0) + value
    city["last"] += elapsed * SHIFT
    city["earned"] += totals["profit"]
    city["report"] = totals
    return totals


def index(command, name, size):
    value = command.get(name)
    if type(value) is not int or not 0 <= value < size:
        raise ValueError("Такого варианта нет.")
    return value


def act(city, cmd, balance, now):
    """Called under the wallet write lock. Failed commands discard the entire projection."""
    report = advance(city, now)
    action = cmd.get("action")
    price = 0
    levels = city["levels"]
    team = city["team"]
    if action == "collect":
        if not report:
            raise ValueError("Смена ещё не закончилась.")
    elif action == "build":
        i = index(cmd, "site", 6)
        level = levels[i]
        if level == 3 or cmd.get("level") != level:
            raise ValueError("Проверьте уровень заведения.")
        price = UPGRADES[i][level-1] if level else SITES[i][2]
        if not any(levels):
            city["last"] = now
        levels[i] += 1
    elif action in ("hire", "transfer", "train", "promote"):
        n = index(cmd, "person", len(STAFF))
        worker = team.get(str(n))
        if action == "promote":
            if not worker or worker["manager"] or not worker["skill"]:
                raise ValueError("Управляющему нужен хотя бы один курс.")
            worker["manager"] = True
        elif action == "train":
            if not worker or worker["skill"] >= 3 or worker["xp"] < 4:
                raise ValueError("Для обучения нужны четыре смены. Максимум три курса.")
            price = tuition(worker, levels)
            worker["tuitionPaid"] = worker.get("tuitionPaid", 250*worker["skill"]*(worker["skill"]+1)) + price
            worker["skill"] += 1
            worker["xp"] -= 4
        else:
            i = index(cmd, "site", 6)
            if not levels[i] or sum(w["site"] == i for w in team.values()) >= min(2, levels[i]):
                raise ValueError("Нет свободной должности.")
            if action == "hire" and not worker:
                price = STAFF[n][2]
                team[str(n)] = dict(site=i, xp=0, skill=0, loyalty=50, manager=False)
            elif action == "transfer" and worker and worker["site"] != i:
                worker["site"] = i
            else:
                raise ValueError("Проверьте назначение.")
    elif action == "price" and levels[2]:
        city["price"] = index(cmd, "price", len(PRICES))
    elif action in ("ads", "buyout"):
        d = index(cmd, "district", 3)
        area = city["districts"][d]
        if area["owned"] or not any(levels[2*d:2*d+2]):
            raise ValueError("Здесь нет действующей конкуренции.")
        if action == "ads":
            if area["ads"]:
                raise ValueError("Реклама уже идёт.")
            price = AD_COSTS[d]
            area["ads"] = 12
        else:
            if area["share"] < 60 or not all(levels[2*d:2*d+2]):
                raise ValueError("Нужны оба заведения и минимум 60% влияния.")
            price = DISTRICTS[d][3]
            area.update(share=100, owned=True, ads=0)
    elif action == "event" and city["event"] is not None:
        if index(cmd, "choice", 2) == 0:
            city["boost"] += 8
        else:
            if city["stock"] + city.get("listed", {}).get("stock", 0) > 60:
                raise ValueError("Освободите 20 мест на складе.")
            city["stock"] += 20
        city["event"] = None
        city["news"] = city["turns"]
    else:
        raise ValueError("Действие недоступно.")
    if price > max(0, balance + (report["profit"] if report else 0)):
        raise ValueError("В кассе не хватает денег.")
    city["spent"] += price
    if action in ("build", "buyout", "hire", "train"):
        city["worth"] += price
    if city["event"] is None and city["turns"] - city["news"] >= 8:
        city["event"] = secrets.randbelow(len(EVENTS))
    return report


def tuition(worker, levels):
    return (worker["skill"] + 1) * (500 if levels[4] else 1000)


def view(saved, now):
    city = deepcopy(saved)
    pending = advance(city, now)
    preview = shift(deepcopy(city))
    for d, area in enumerate(city["districts"]):
        name, rival, shop, cost, income, quote = DISTRICTS[d]
        attack, defence = power(city, d)
        area.update(name=name, rival=rival, shop=shop, cost=cost, income=income, quote=quote,
                    attack=attack, defence=defence, adCost=AD_COSTS[d])
    for worker in city["team"].values():
        worker["tuition"] = tuition(worker, city["levels"])
    sites = []
    for i, (name, note, cost, sales, rent) in enumerate(SITES):
        level = city["levels"][i]
        sites.append(dict(name=name, note=note, cost=([cost, *UPGRADES[i], None])[level], sales=sales, rent=rent))
    return dict(**city, sites=sites, staff=STAFF, prices=PRICES, pending=pending, preview=preview,
                offline=capacity(city)//4, seconds=city["last"] + SHIFT - now,
                story=EVENTS[city["event"]] if city["event"] is not None else None)
