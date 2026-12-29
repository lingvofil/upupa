"""Permanent salon investments. Each completed appointment settles one selected tariff."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Line:
    title: str
    art: str
    prices: tuple[int, ...]
    bonuses: tuple[int, ...]
    costs: tuple[int, ...]
    condition: str

    def terms(self, level):
        return {"bonus": self.bonuses[level - 1], "cost": self.costs[level - 1], "condition": self.condition}


LINES = {
    "club": Line("Клуб постоянных гостей", "tea", (1800, 7500, 26000), (300, 600, 1100), (100, 160, 250),
                 "за любой завершённый приём, даже при возврате"),
    "private": Line("Закрытый кабинет", "armchair", (4200, 16000, 54000), (1400, 3100, 6200), (350, 750, 1500),
                    "только за точное попадание, которое признал довольный гость (150%)"),
    "oracle": Line("Театр видений", "ball", (3500, 12500, 41000), (800, 1700, 3300), (220, 450, 850),
                   "если вы прочли шар и гость доволен (100% или 150%)"),
}


def key(line, level):
    return f"business:{line}:{level}"


def level_of(line, purchases):
    return sum(key(line, i) in purchases for i in range(1, len(LINES[line].prices) + 1))


def upgrade(line, level, purchases, balance):
    if line not in LINES or type(level) is not int or level != level_of(line, purchases) + 1:
        raise ValueError("Выберите следующий уровень.")
    if level > len(LINES[line].prices):
        raise ValueError("Достигнут максимальный уровень.")
    if line == "oracle" and "ball" not in purchases:
        raise ValueError("Сначала купите хрустальный шар.")
    price = LINES[line].prices[level - 1]
    if balance < price:
        raise ValueError("В кассе не хватает денег.")
    return key(line, level), price


def book(line, purchases):
    if line not in LINES or not (level := level_of(line, purchases)):
        raise ValueError("Это направление ещё не открыто.")
    return {"id": line, "title": LINES[line].title, "level": level, **LINES[line].terms(level)}


def settle(record, contract, vision):
    line = contract["id"]
    rate = record["payment"]["rate"]
    success = {"club": True, "private": rate == 150, "oracle": vision and rate >= 100}[line]
    delta = (contract["bonus"] if success else 0) - contract["cost"]
    record["fee"] += delta
    record["business"] = {**contract, "success": success, "delta": delta}


def portfolio(purchases, history):
    result = []
    for line, spec in LINES.items():
        level = level_of(line, purchases)
        invested = sum(purchases.get(key(line, i), 0) for i in range(1, level + 1))
        returns = [row["delta"] for row in history if row["line"] == line]
        result.append({"id": line, "title": spec.title, "art": f"object-{spec.art}.jpg",
                       "level": level, "invested": invested, "visits": len(returns), "net": sum(returns) - invested,
                       "locked": line == "oracle" and "ball" not in purchases,
                       "tiers": [{"price": price, **spec.terms(i)} for i, price in enumerate(spec.prices, 1)]})
    return result
