"use strict";

const isRelic = id => state.relics.some(r => r.id === id);
const relicById = id => state.relics.find(r => r.id === id);
const ownRelic = r => state.salon.items.includes(r.id);
const symbols = {
  whale:"Кит", lighthouse:"Маяк", globe:"Глобус", clocks:"Часы", mechanic:"Механик",
  sunflowers:"Подсолнухи", fox:"Лиса", bricks:"Стена", snail:"Улитка", well:"Колодец",
  fishes:"Рыбы", crows:"Вороны", lemon:"Лимон", porcelain:"Фарфор", fruits:"Фрукты",
  beetle:"Жук", elephant:"Слон", asteroids:"Астероиды",
};
const terrain = {mist:"Туман", star:"Звезда", thorn:"Кошмар", start:"Начало"};
const memories = [
  ["У кита на спине светится одно окно. В такую погоду он всегда ставил лампу на подоконник.",
   "Маяк! Значит, он всё-таки возвращается? Можно мы тут остановимся?", "Оставьте ему свет. Пусть сам найдёт дорогу."],
  ["Часы спешат на семь минут. Он всегда переводил стрелки, чтобы я успела на автобус.",
   "Под машиной чьи-то ноги. А если я сейчас окликну и никто не ответит?", "Посидите у ворот. Иногда достаточно просто быть рядом."],
  ["Лиса снимает очки. У неё мамины глаза. Сыр можно было и не покупать.",
   "Кирпичи тёплые. Кажется, за стеной уже каникулы. Можно мне тоже?", "Разрешите себе пропустить один семестр."],
  ["А из колодца тянет копчёной скумбрией. Вот ведь зараза, хоть бы раз меня так позвал.",
   "На каждой рыбе ценник. Погодите, я же знаю этот почерк!", "Спросите о нём там, где торгуют рыбой."],
  ["За дольку лимона девчушка отдаёт мне свой первый снег. Я его даже на языке чувствую.",
   "А чашка со сколом. Да я из неё в детстве пил! Можно я её заберу?", "Откройте в кафе столик для тех, кому надо поговорить."],
  ["В петлице у него жук вместо запонки. И оба мне подмигивают.",
   "Хоботом он рисует на запотевшем стекле шатёр. Похоже, я разгадала намёк.", "Пригласите мужа в цирк. Посмотрите, кто удивится первым."],
];

function relicStage(r) {
  const box = node("div", "", "relic-stage");
  box.dataset.relic = r.id;
  box.append(node("i"), img(r.picture, r.name));
  return box;
}

function relicRack(featured) {
  const rack = node("div", "", "relic-rack");
  for (const r of state.relics.filter(ownRelic)) {
    const b = button("", () => inspectRelic(r.id), r.id === featured ? "fresh-relic" : "");
    b.append(img(r.picture, r.name));
    rack.append(b);
  }
  return rack;
}

function inspectRelic(id, playable = false) {
  const r = relicById(id);
  const action = playable
    ? button("Применить во сне", () => dreamMove("use", id), "primary")
    : button("К сновидениям", dreamRoom, "primary");
  modal(r.name, relicStage(r), node("p", r.note), action);
}

function relicShow(catalog, featured) {
  const el = node("section", "", "relic-show");
  const tabs = node("div", "", "relic-tabs");
  const detail = node("div", "", "relic-detail");
  function select(r) {
    for (const b of tabs.children) b.setAttribute("aria-pressed", String(b.dataset.id === r.id));
    const owned = ownRelic(r), gap = r.price - Math.max(0, state.salon.balance);
    const copy = node("div", "", "relic-copy");
    copy.append(node("small", "ЛОВЕЦ СНОВ   ✦   " + rubles(state.salon.balance) + " в кассе"),
      node("h2", r.name), node("p", r.note));
    if (owned) {
      copy.append(node("p", featured === r.id ? "✦ Покупка на вашей полке" : "✓ В коллекции"),
        button("Открыть сон", dreamRoom, "primary"));
    } else if (gap > 0) {
      copy.append(node("strong", rubles(r.price) + " · Не хватает " + rubles(gap)),
        button("К сновидениям", dreamRoom));
    } else copy.append(button("Купить · " + rubles(r.price), () => confirmPurchase(r, catalog), "primary"));
    const art = button("", () => modal(r.name, relicStage(r), node("p", r.note)), "relic-zoom");
    art.append(relicStage(r));
    detail.replaceChildren(art, copy);
  }
  state.relics.forEach(r => {
    const b = button("", () => select(r));
    b.dataset.id = r.id;
    b.append(img(r.picture, r.name), node("small", ownRelic(r) ? "✓" : rubles(r.price)));
    tabs.append(b);
  });
  select(relicById(featured) || state.relics.find(r => !ownRelic(r)) || state.relics[0]);
  el.append(detail, tabs);
  return el;
}

async function dreamMove(action, value) {
  state = await call("dream", {action, value});
  feel(action === "wake" ? "medium" : "light");
  dreamRoom(action === "step" || action === "use" || action === "cancel");
}

function dreamAlbum() {
  const lines = [];
  for (const row of state.album) {
    lines.push(node("h3", row.name + " · " + row.score + " очков"), node("p", row.text));
  }
  if (!lines.length) lines.push(node("p", "Разбудите гостя после двух или трёх образов. У каждого есть два разных утра."));
  modal("Книга снов", node("p", "Заработано за все сны · " + rubles(state.dreamIncome)),
    button("Рейтинг ловцов снов", () => leaderboard("dreams")), ...lines);
}

function dreamHelp() {
  modal("Как вести сон",
    node("p", "Начните на светящейся точке. Идите по соседним клеткам вверх, вниз, вправо или влево. Вернуться на пройденную карту нельзя."),
    node("p", "Соберите картины в порядке номеров. За новую развязку с двумя образами гость заплатит 150 ₽, с тремя — 350 ₽. Каждая развязка оплачивается один раз."),
    node("p", "✦ Звезда добавит 150 очков в рейтинг. Кошмар ✹ стоит два шага. Туман и остальные карты стоят один."),
    node("p", "После второго образа можно разбудить гостя. Если зашли в тупик, заработанное сохранится при пробуждении. В каждом сне можно применить один купленный артефакт. Он останется в коллекции."),
    button("Понятно", () => dialog.close(), "primary"));
}

function dreamBoard(g) {
  const board = node("div", "", "sleep-board");
  const pos = g.path.at(-1);
  g.board.forEach((card, i) => {
    const order = g.targets.indexOf(card), visited = g.path.includes(i);
    const b = button("", () => dreamMove("step", i), "sleep-cell " + card);
    b.disabled = !g.options.includes(i);
    b.setAttribute("aria-label", (terrain[card] || symbols[card]) + " · ряд " + (1 + Math.floor(i/4)) + ", место " + (i%4 + 1));
    if (order >= 0) {
      b.append(img("card-" + card + ".jpg", ""), node("b", String(order+1)));
      if (order === g.found) b.classList.add("target");
    } else b.append(node("span", {mist:"·", star:"✦", thorn:"✹", start:"◎"}[card]));
    if (visited) b.classList.add("crossed");
    if (pos === i) b.classList.add("here");
    board.append(b);
  });
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 400 400");
  const points = g.path.map(i => [50+i%4*100,50+Math.floor(i/4)*100].join(","));
  for (let i=1; i<points.length; i++) {
    const line = document.createElementNS(svg.namespaceURI, "polyline");
    line.setAttribute("points", points[i-1] + " " + points[i]);
    line.setAttribute("pathLength", "1");
    svg.append(line);
  }
  board.append(svg);
  return board;
}

function dreamRoom(keep = false) {
  const g = state.dream, owned = state.relics.filter(ownRelic);
  const el = node("section", "", "sleep");
  if (g && !g.result && keep === true) el.classList.add("sleep-turn");
  const nav = node("nav");
  nav.append(button("← Гуру", door), button("Книга · " + state.album.length + "/" + state.dreamCount, dreamAlbum),
    button("Лавка · " + rubles(state.salon.balance), shop));
  el.append(nav);
  const body = node("div", "", "sleep-body");
  const story = node("article", "", "sleep-story");
  if (!g || g.result) {
    body.classList.add("sleep-intro");
    const art = node("div", "", "sleep-cover");
    art.append(img(g ? portraitFile(g.face) : "card-whale.jpg", ""));
    story.append(node("small", g ? "УТРО   ✦   " + g.name : "НОЧНАЯ ПРАКТИКА   ✦   6 ИСТОРИЙ"),
      node("h1", g ? (g.result.fee ? "+" + rubles(g.result.fee) : "На рассвете") : "Ловец снов"),
      node("p", g ? g.message : "У Миры над домом плывёт кит. У вас семь шагов, чтобы провести её через сон. Соедините три образа по порядку и решите, когда её разбудить."),
      node("p", g ? (g.result.score ? g.result.score + " очков · " + (g.result.fee ? "Гонорар " + rubles(g.result.fee) : "Эта развязка уже оплачена") : "Гонорар 0 ₽") + " · Касса " + rubles(state.salon.balance) : "За каждую новую развязку — 150 или 350 ₽. Звёзды дают очки для рейтинга.", "sleep-note"),
      button(g ? (g.result.ending >= 2 ? "Следующий сон →" : "Попробовать снова") : "Войти в сон →", () => dreamMove("begin"), "primary"),
      button(g?.result.ending >= 2 ? "Заглянуть в лавку" : "Как играть", g?.result.ending >= 2 ? shop : dreamHelp));
    body.append(art, story);
  } else {
    const guest = node("div", "", "sleep-guest");
    guest.append(img(portraitFile(g.face), ""), node("strong", g.name), button("Правила", dreamHelp));
    const lines = memories[g.index];
    story.append(guest, node("p", g.found === 0 ? g.intro : g.found === 3
      ? "Всё вижу. Теперь можно открывать глаза?" : lines[g.found-1], "dream-voice"));
    const trail = node("div", "", "sleep-trail");
    g.targets.forEach((key,i) => trail.append(node("span", (i<g.found ? "✓" : i+1) + " " + symbols[key],
      i === g.found ? "next" : "")));
    story.append(trail);
    const play = node("div", "", "sleep-play");
    const fee = g.fee;
    const stats = node("div", "", "sleep-stats");
    stats.append(node("strong", "Шаги · " + g.steps), node("strong", "✦ " + g.stars),
      node("strong", g.score + " оч."), node("strong", rubles(fee)));
    const hint = g.found >= 2 && !fee ? (g.found === 2 && g.options.length
      ? "Этот финал уже оплачен. Можно пройти дальше к третьему образу."
      : "Этот финал уже оплачен. Можно улучшить рекорд.") :
      g.found === 3 ? "Все образы собраны. Пора будить гостя." :
      !g.options.length ? "Путь закончился. Можно выйти из сна." :
      g.armed ? relicById(g.armed).note :
      g.found === 2 ? "Дайте совет сейчас или ведите дальше к третьему образу." :
      "Идите от огонька к карте " + (g.found+1) + ".   ✦ +" + (g.used === "crescent" ? 300 : 150) + " оч.   ✹ −2 шага";
    play.append(stats, dreamBoard(g), node("p", hint, "sleep-note"));
    const wake = () => dreamMove("wake");
    const actions = node("div", "", "sleep-actions");
    if (g.armed) actions.append(button("Отменить переход", () => dreamMove("cancel")));
    else if (g.used) actions.append(node("small", "✦ " + relicById(g.used).name));
    else actions.append(button("Артефакт", () => {
      const tools = owned.map(r => {
        const b = button("", () => inspectRelic(r.id, true), "dream-link");
        b.append(img(r.picture, ""), node("span", r.name));
        if (g.blocked[r.id]) {
          b.disabled = true;
          b.append(node("small", g.blocked[r.id]));
        }
        return b;
      });
      modal("Один на сон", node("p", owned.length ? "Выберите предмет, чтобы узнать его действие." : "В лавке есть пять артефактов. Любой сон можно пройти и без них."),
        ...tools, button("В лавку", shop));
    }));
    const advise = () => modal("Ваш совет", node("p", lines[2]),
      button("Сказать и разбудить · " + rubles(fee), wake, "primary"),
      button("Вернуться в сон", () => dialog.close()));
    actions.append(button(g.found >= 2 ? (g.found === 2 ? "Совет · " : "Разбудить · ") + rubles(fee) : "Прервать сон", g.found === 3 ? wake : g.found === 2 ? advise :
      () => modal("Разбудить гостя?", node("p", "Сейчас вы уйдёте без гонорара. При новой попытке карты лягут иначе."),
        button("Прервать сон", wake), button("Продолжить", () => dialog.close())), g.found >= 2 ? "primary" : ""));
    play.append(actions);
    body.append(story, play);
  }
  el.append(body);
  mount("dream", el, keep === true);
}
