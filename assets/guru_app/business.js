"use strict";

function signedMoney(value) {
  return (value > 0 ? "+" : "") + rubles(value);
}

function termsText(tier) {
  return "Премия " + rubles(tier.bonus) + " " + tier.condition + ". Расходы за приём " + rubles(tier.cost) + ".";
}

function chooseTariff() {
  async function book(line) {
    state = await call("start", { line });
    session();
  }
  const options = group(button("Обычный приём · Без расходов", () => book(null)));
  for (const line of state.salon.business) {
    if (!line.level) continue;
    const tier = line.tiers[line.level - 1];
    const option = button("", () => book(line.id), "tariff");
    option.append(node("strong", line.title), node("span", termsText(tier)),
      node("b", "К гонорару " + signedMoney(tier.bonus - tier.cost)
        + (line.id === "club" ? "" : " или −" + rubles(tier.cost))));
    options.append(option);
  }
  modal("Как принять гостя?", node("p", "Выберите одно направление. Расчёт в конце сеанса."), options);
}

function businessPage(focusLine) {
  const el = panel("Развитие бизнеса"), grid = node("div", "", "ventures"),
    { balance, business } = state.salon;
  el.append(node("p", "Касса · " + rubles(balance), "salon-balance"),
    node("p", "Развивайте несколько направлений и выбирайте одно перед каждым приёмом. Новый уровень заменяет предыдущий. Текущий сеанс идёт на прежних условиях."),
    group(button("← В салон", salon), button(state.current ? "Продолжить приём" : "Принять гостя", start, "primary")), grid);
  let focusCard;
  for (const line of business) {
    const card = node("article", "", "venture"), next = line.tiers[line.level],
      current = line.tiers[line.level - 1], title = node("div", "", "venture-title");
    if (line.id === focusLine) focusCard = card;
    title.append(img(line.art, ""), node("small", "УРОВЕНЬ  " + line.level + " / " + line.tiers.length), node("h2", line.title));
    card.append(title);
    if (current) card.append(node("p", termsText(current)),
      node("p", "Приёмов · " + line.visits + "   /   Вложено · " + rubles(line.invested)),
      node("strong", "Итог с учётом вложений " + signedMoney(line.net)));
    const tiers = node("div", "", "venture-tiers");
    for (const [i, t] of line.tiers.entries()) {
      const row = node("div", "", i === line.level ? "upcoming" : "");
      row.append(node("span", ["Ⅰ", "Ⅱ", "Ⅲ"][i]), node("span", i < line.level ? "✓" : rubles(t.price)),
        node("b", signedMoney(t.bonus - t.cost)));
      tiers.append(row);
    }
    card.append(node("small", "Уровень  /  Цена  /  При успехе"), tiers);
    if (next) {
      card.append(node("p", (current ? "После улучшения. " : "") + termsText(next)));
      const gap = next.price - balance;
      if (line.locked) card.append(button("Нужен шар · В лавку →", buyCrystal));
      else if (gap > 0) card.append(node("strong", "Не хватает " + rubles(gap)));
      else card.append(button((current ? "Улучшить · " : "Открыть · ") + rubles(next.price), () =>
        modal(line.title, node("p", "Уровень " + (line.level + 1) + ". " + termsText(next)),
          node("p", "В кассе останется " + rubles(balance - next.price)),
          group(button("Вложить " + rubles(next.price), async () => {
            dialog.close();
            state = await call("invest", { line: line.id, level: line.level + 1 });
            businessPage(line.id);
            say(line.title + " · Уровень " + (line.level + 1));
          }, "primary"), button("Отмена", () => dialog.close()))), "primary"));
    } else card.append(node("strong", "✦ Максимальный уровень"));
    grid.append(card);
  }
  mount("business", el);
  focusCard?.scrollIntoView({ block: "nearest" });
}

async function buyCrystal() {
  const catalog = await call("shop");
  const ball = catalog.shop.flatMap(g => g.items).find(i => i.id === "ball");
  if (state.salon.balance >= ball.price) return confirmPurchase(ball, catalog, () => businessPage("oracle"));
  modal(ball.name, img(ball.picture, ball.name, "object-preview"), node("p", ball.note),
    node("p", "Цена " + rubles(ball.price) + " · Не хватает " + rubles(ball.price - state.salon.balance)));
}

function crystal(visions) {
  const panel = node("div", "", "crystal-panel"), orb = node("div", "", "crystal"),
    runes = node("div", "", "crystal-runes"), topic = node("strong"), slider = node("input"),
    hint = node("span"), reveal = button("Прочесть видение", () => move(selected.id), "primary");
  let selected, target;
  slider.type = "range";
  slider.min = 0;
  slider.max = 100;
  slider.setAttribute("aria-label", "Положение луны");
  hint.setAttribute("aria-live", "polite");
  function focusMoon() {
    const distance = slider.value - target;
    orb.style.setProperty("--offset", distance * 0.75 + "%");
    const ready = Math.abs(distance) <= 4;
    if (ready && reveal.disabled) feel("light");
    orb.classList.toggle("aligned", ready);
    reveal.disabled = !ready;
    hint.textContent = ready ? "Затмение. Голос совсем близко." : distance < 0 ? "Сдвиньте луну вправо →" : "← Сдвиньте луну влево";
  }
  function select(v, index) {
    selected = v;
    target = [28, 73, 16, 86][Number(v.id.split(":")[1])];
    slider.value = 50;
    topic.textContent = v.label;
    Array.from(runes.children).forEach((b, i) => b.setAttribute("aria-pressed", i === index));
    focusMoon();
  }
  visions.forEach((v, i) => {
    const rune = button(["☽", "✧", "☉", "♢"][i], () => select(v, i));
    rune.setAttribute("aria-label", v.label);
    runes.append(rune);
  });
  slider.oninput = focusMoon;
  panel.append(node("p", "Выберите знак и закройте свет луной. Шар ответит один раз, сохранив ваши вопросы."),
    runes, topic, orb, slider, hint, reveal);
  select(visions[0], 0);
  modal("Хрустальный шар", panel);
  dialog.scrollTop = 0;
}
