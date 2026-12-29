"use strict";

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

let cityTab = "map", cityData, cityTimer;
const cityCash = () => cityData.balance + (cityData.city.pending?.profit || 0);
const cityLabel = (label, amount) => {
  const row = node("div", "", "city-line");
  row.append(node("span", label), node("strong", String(amount)));
  return row;
};
function cityArt(index, room = false) {
  const art = node("span", "", room ? "town-room" : "town-face");
  const cols = room ? 2 : 4;
  art.style.backgroundPosition = (index % cols * 100 / (cols - 1)) + "% " +
    (Math.floor(index / cols) * 100 / (room ? 2 : 3)) + "%";
  return art;
}

async function businessPage(tab = "map", keepScroll = false) {
  if (tab === "league") return openLeague(keepScroll);
  cityData = await call("empire");
  renderCity(tab, keepScroll);
}

async function cityAct(action, fields, tab = cityTab) {
  dialog.close();
  cityData = await call("empire", { action, ...fields, cityRev: cityData.cityRev });
  feel("medium");
  state = await call("home");
  renderCity(tab);
  if (cityData.payout) say("Прибыль в кассе · +" + rubles(cityData.payout.profit));
  if (action === "buyout") {
    const d = cityData.city.districts[fields.district];
    const win = cityData.city.districts.every(area => area.owned);
    cityModal(win ? "Город ваш!" : "Сделка закрыта", cityArt(12 + fields.district),
      node("strong", "♛  " + d.name + " · 100%", "city-win"),
      node("p", "«" + d.shop + "» теперь ваш филиал. Он приносит " + rubles(d.income) + " за смену. Оба заведения получают +25% выручки."),
      node("p", win ? "Кот принёс ключи от ратуши. На обороте нацарапано «Не забывай, кто дал тебе первый прилавок»." :
        ["«Я вам и этот разговор предсказала. Только цену занизила».", "«Шуба в стоимость сделки не входит».", "«Дети, всё отменяется. Мы теперь рантье»."][fields.district]),
      button("К владениям", () => renderCity("map"), "primary"));
  }
}

function cityOrder(title, price, action, fields, tab = cityTab) {
  const gap = price - cityCash();
  const buy = button(gap > 0 ? "Не хватает " + rubles(gap) : title + (price ? " · " + rubles(price) : ""),
    () => cityAct(action, fields, tab), "primary");
  buy.disabled = gap > 0;
  return buy;
}

function renderCity(tab, keepScroll = false) {
  clearInterval(cityTimer);
  cityTab = tab;
  const c = cityData.city, el = node("section", "", "empire"),
    head = node("div", "", "city-head"), title = node("div"), wallet = node("div"),
    nav = node("nav", "", "city-nav"), content = node("div", "", "city-content"),
    pane = node("div", "", "city-pane"), map = node("div", "", "city-map");
  cityData.deadline ??= Date.now() + c.seconds * 1000;
  title.append(node("small", "ГУРУ  /  ВЛАДЕНИЯ"), node("h1", "Моя империя"));
  wallet.append(node("small", "КАССА"), node("strong", rubles(cityData.balance)));
  head.append(title, wallet);
  for (const [key, name] of [["map","Город"],["crew","Команда"],["rivals","Районы"],["league",cityData.incoming ? "Лига •" : "Лига"],["books","Отчёт"]]) {
    const link = button(name, () => key === "league" ? openLeague(false) :
      tab === "league" ? businessPage(key) : renderCity(key));
    link.setAttribute("aria-pressed", key === tab);
    nav.append(link);
  }
  el.dataset.tab = tab;
  if (tab === "league") {
    el.append(head, nav, leaguePanel());
    mount("business", el, keepScroll);
    return;
  }
  map.append(img("empire-city.webp", "Ночной город и шесть заведений"));
  for (let i = 0; i < 24; i++) {
    const spark = node("i", "", "city-spark");
    spark.style.cssText = "left:" + ((i*43+7)%96) + "%;top:" + ((i*23+19)%96) + "%;animation-delay:-" + i*0.7 + "s";
    map.append(spark);
  }
  c.sites.forEach((site, i) => {
    const level = c.levels[i], pin = button("", () => citySite(i), "city-pin");
    pin.dataset.level = level;
    pin.style.left = (i%2 ? 76 : 24) + "%";
    pin.style.top = [22, 24, 50, 50, 81, 82][i] + "%";
    pin.append(node("b", level ? "✦".repeat(level) : "＋"), node("span", site.name),
      node("small", level ? "Ур. " + level : site.cost ? rubles(site.cost) : "Бесплатно"));
    map.append(pin);
  });
  c.districts.forEach((d,i) => {
    const rival = button("", () => cityDeal(i), "city-seal");
    rival.style.top = [19, 47, 78][i] + "%";
    rival.style.setProperty("--share", d.share + "%");
    rival.setAttribute("aria-label", d.name + " · " + d.rival + " · " + d.share + "%");
    rival.append(cityArt(12+i), node("b", d.owned ? "♛" : d.share + "%"));
    if (d.owned || (d.share >= 60 && c.levels[i*2] && c.levels[i*2+1])) rival.classList.add("ready");
    map.append(rival);
  });
  const foot = node("div", "", "city-key");
  foot.append(node("span", "✦  " + c.levels.filter(Boolean).length + " из 6"),
    node("span", "♛  Районы · " + c.districts.filter(d => d.share >= 51).length + " / 3"));
  map.append(foot);
  const dashboard = node("div", "", "city-dashboard"), collect = button("", () => cityAct("collect", {}, "books"), "primary");
  dashboard.append(cityLabel("Прогноз за 15 мин", "+" + rubles(c.preview.profit)));
  if (c.pending) {
    collect.textContent = "Забрать " + rubles(c.pending.profit) + " · смен " + c.pending.shifts;
    dashboard.append(collect);
  }
  if (c.levels.some(Boolean)) {
    const clock = node("span", "До конца смены · " + c.seconds + " с");
    const tick = () => {
      if (!el.isConnected) return clearInterval(cityTimer);
      const left = Math.max(0, Math.ceil((cityData.deadline - Date.now()) / 1000));
      clock.textContent = "До конца смены " + Math.floor(left / 60) + " мин " + left % 60 + " с";
      if (!left && !busy && !dialog.open && !document.hidden) {
        clearInterval(cityTimer);
        run(() => businessPage(cityTab, true));
      }
    };
    dashboard.append(clock);
    cityTimer = setInterval(tick, 1000);
    requestAnimationFrame(() => { if (el.isConnected) tick(); });
  }
  pane.append(dashboard);
  if (cityData.incoming) pane.append(button("✉ Предложения игроков · " + cityData.incoming,
    () => openLeague(false, "mail"), "city-event"));
  if (c.story) pane.append(button("✉  " + c.story[0] + "  →", cityEvent, "city-event"));
  if (tab === "map") {
    const intro = node("article", "", "city-card");
    intro.append(cityArt(15), node("h2", c.levels.some(Boolean) ? "Сводка с крыш" : "Ключи от города"),
      node("p", c.levels.some(Boolean)
        ? c.districts.every(d=>d.owned) ? "«Мадам, город наш. Можем наконец поставить памятник мне?»"
          : "«На мостах дежурят конкуренты. Нажмите на портрет, чтобы узнать условия сделки»."
        : "«Мадам, на рынке освободился прилавок. Денег не просят. Сказали, прошлый хозяин до сих пор выходит по пятницам»."));
    if (!c.levels[0]) intro.append(button("Открыть прилавок бесплатно", () => citySite(0), "primary"));
    else intro.append(cityLabel("Стоимость сети", rubles(c.worth)),
      cityLabel("Сотрудники", Object.keys(c.team).length + " / " + c.staff.length),
      button("Карта влияния →", () => renderCity("rivals")));
    pane.append(intro, node("p", "Заведения работают до " + c.offline + " ч без вас. Прибыль можно забрать кнопкой или получить автоматически при сделке. Приёмы идут отдельно.", "city-note"));
    if (c.levels[0] && !c.levels[1]) pane.append(button("Следующий шаг · Свечная", () => citySite(1)));
  } else if (tab === "rivals") cityRivals(pane);
  else if (tab === "crew") cityTeam(pane);
  else cityBooks(pane);
  pane.append(group(button("Топ империй", () => leaderboard("empire")), button("← В салон", refreshSalon)));
  content.append(map, pane);
  el.append(head, nav, content);
  mount("business", el, keepScroll);
}

function cityModal(title, ...children) {
  const body = node("div", "", "city-modal");
  body.append(...children);
  modal(title, body);
  dialog.scrollTop = 0;
}

function citySite(i) {
  const c = cityData.city, level = c.levels[i], s = c.sites[i], area = c.districts[Math.floor(i/2)];
  const body = node("div", "", "city-stack");
  body.append(cityArt(i, true), node("small", area.name + "  /  " + (level ? "Уровень " + level + " из 3" : "Свободно")),
    node("p", s.note), cityLabel("Базовая выручка за 15 мин", rubles(s.sales*(level || 1))),
    cityLabel("Аренда", "−" + rubles(s.rent*(level || 1))));
  if (i === 4) body.append(node("p", "Первый уровень даёт 24 ч автономной работы, третий — 48 ч. Обучение вдвое дешевле."));
  if (i === 1 || i === 2) body.append(cityLabel("Свечи на складе", c.stock + " / 80"),
    node("small", "На рынке · " + (c.listed?.stock || 0) + "  /  Запас от автопродажи · " + (c.keep || 0)),
    button("Чёрный рынок и запас →", () => openLeague(false, "bazaar")));
  if (i === 1) body.append(node("p", "За смену отливаем " + 2*(level || 1) + " шт. Воск закупается автоматически по 4 ₽ на свечу. Полный склад останавливает отливку."));
  if (level && i === 2) {
    body.append(node("p", "Цена одной свечи и спрос за смену"));
    c.prices.forEach(([qty, price], index) => {
      const pick = button((c.price === index ? "✓ " : "") + rubles(price) + " · до " + qty*level + " шт.",
        () => cityAct("price", {price:index}), c.price === index ? "primary" : "");
      pick.disabled = c.price === index;
      body.append(pick);
    });
  }
  if (level) {
    const workers = Object.keys(c.team).filter(k => c.team[k].site === i);
    body.append(cityLabel("В смене", workers.length + " / " + Math.min(level, 2)));
    for (const k of workers) body.append(button(c.staff[k][0] + " →", () => cityPerson(Number(k))));
    if (workers.length < Math.min(level,2)) body.append(button("Подобрать сотрудника", () => renderCity("crew")));
  }
  if (level < 3) {
    if (level) body.append(node("p", "Следующий уровень добавит " + rubles(s.sales - s.rent) + " за смену до премий" + (level === 1 ? " и второе место в команде." : ".")));
    body.append(cityOrder(level ? "Улучшить" : "Открыть", s.cost, "build", {site:i, level}));
  }
  cityModal(s.name, body);
}

function cityTeam(pane) {
  const c = cityData.city;
  pane.append(node("p", "Каждый сотрудник добавляет 22% к базовой выручке, по специальности — 50%. Зарплата списывается раз в смену. Переводы бесплатны.", "city-note"));
  c.staff.map((_,i)=>i).sort((a,b)=>Number(!!c.team[b])-Number(!!c.team[a])).forEach(i => {
    const [name, specialty, price, wage] = c.staff[i], w = c.team[i];
    const card = button("", () => cityPerson(i), "city-worker"), info = node("span");
    info.append(node("strong", name), node("small", w ? c.sites[w.site].name + (w.manager ? " · Управляет" : " · Курсы " + w.skill + "/3") : c.sites[specialty].name + " · " + rubles(wage) + "/смена"));
    card.append(cityArt(i), info, node("b", w ? "→" : rubles(price)));
    pane.append(card);
  });
}

function cityPerson(i) {
  const c = cityData.city, [name, specialty, price, wage, quote] = c.staff[i], w = c.team[i];
  const body = node("div", "", "city-stack");
  body.append(cityArt(i), node("p", "«" + quote + "»"), cityLabel("Специальность", c.sites[specialty].name),
    cityLabel("Зарплата за 15 мин", rubles(w?.manager ? 2*wage : wage)));
  if (w) {
    body.append(cityLabel("Работает", c.sites[w.site].name),
      cityLabel("Лояльность", w.loyalty + "%"),
      node("small", "От 80% ещё +15% выручки. За смену по специальности +1, вне её −1. У управляющих всегда +2."),
      cityLabel("Курсы · " + w.skill + "/3", "Опыт · " + w.xp + " смен"));
    if (w.skill && !w.manager) body.append(button("Назначить управляющим · +2 силы, зарплата навсегда ×2", () => cityAct("promote", {person:i})));
    if (w.skill < 3) {
      body.append(node("p", "Каждый курс даёт ещё 10% к базовой выручке и +1 к силе района. Расходует 4 смены опыта."));
      if (w.xp >= 4) body.append(cityOrder("Обучить", w.tuition, "train", {person:i}));
    }
  }
  let slots = 0;
  c.levels.forEach((level, site) => {
    if (w?.site === site || Object.values(c.team).filter(v=>v.site === site).length >= Math.min(level,2)) return;
    slots++;
    const percent = (site === specialty ? 50 : 22) + (w?.skill || 0)*10 + (w?.loyalty >= 80 ? 15 : 0);
    body.append(cityOrder((w ? "Перевести" : "Нанять") + " · " + c.sites[site].name + " +" + percent + "%",
      w ? 0 : price, w ? "transfer" : "hire", {person:i,site}));
  });
  if (!slots) body.append(button("Нужны места · К заведениям", () => renderCity("map")));
  cityModal(name, body);
}


function cityRivals(pane) {
  const c = cityData.city;
  pane.append(node("p", "От 51% влияния район даёт +25% выручки. При 60% можно выкупить конкурента и закрепить район навсегда.", "city-note"));
  c.districts.forEach((d,i) => {
    const card = node("article", "", "city-card"), bar = node("progress");
    bar.max = 100;
    bar.value = d.share;
    bar.setAttribute("aria-label", "Влияние в районе " + d.name);
    card.append(cityArt(12+i), node("h2", d.name), node("p", d.rival + " · «" + d.shop + "»"),
      cityLabel(d.owned ? "♛ Выкуплен" : d.share >= 51 ? "Под контролем" : "Ваше влияние", d.share + "%"), bar);
    if (d.owned) card.append(cityLabel("Филиал за смену", "+" + rubles(d.income)));
    else {
      const diff = d.attack ? Math.min(95-d.share, Math.max(-d.share,-4,Math.min(6,d.attack-d.defence))) : 0;
      card.append(cityLabel("Сила " + d.attack + " против " + d.defence, (diff > 0 ? "+" : "") + diff + " п. за смену"),
        button("Переговоры и реклама →", () => cityDeal(i)));
    }
    pane.append(card);
  });
}

function cityDeal(i) {
  const c = cityData.city, d = c.districts[i], body = node("div", "", "city-stack");
  body.append(cityArt(12+i), node("p", "«" + d.quote + "»"), cityLabel(d.name, d.share + "%"),
    cityLabel("Ваша сила", d.attack + " против " + d.defence),
    node("p", "Каждый уровень заведения даёт 2 силы, сотрудник и каждый его курс — ещё по 1. Разница сил меняет влияние за смену от −4 до +6 пунктов. У соперника каждые 6 часов акция на 2 часа (+4 силы)."));
  for (const site of [2*i,2*i+1]) body.append(button(c.sites[site].name + (c.levels[site] ? " · Ур. " + c.levels[site] : " · Открыть →"), () => citySite(site)));
  if (d.owned) {
    body.append(node("p", "Филиал «" + d.shop + "» приносит " + rubles(d.income) + " за смену. Район закреплён за вами."));
    return cityModal("Район выкуплен", body);
  }
  if (d.ads) body.append(cityLabel("Реклама +6 силы", "Смен осталось · " + d.ads));
  else if (d.attack) body.append(cityOrder("Реклама +6 на 3 ч", d.adCost, "ads", {district:i}));
  body.append(node("p", "Выкуп «" + d.shop + "» за " + rubles(d.cost) + " даст 100% влияния и " + rubles(d.income) + " за смену."));
  if (d.share >= 60 && c.levels[2*i] && c.levels[2*i+1]) body.append(cityOrder("Выкупить", d.cost, "buyout", {district:i}));
  else body.append(node("small", "Для выкупа откройте оба заведения и наберите 60% влияния."));
  cityModal(d.rival, body);
}

function cityBooks(pane) {
  const c = cityData.city, r = c.pending || c.report;
  const report = node("article", "", "city-card");
  report.append(node("h2", c.pending ? "К зачислению" : "Последний расчёт"));
  if (r) {
    for (const [label, value] of [["Смен", r.shifts], ["Выручка", rubles(r.sales)], ["Филиалы", rubles(r.branches)],
      ["Аренда", rubles(-r.rent)], ["Зарплаты", rubles(-r.wages)], ["Воск", rubles(-r.wax)],
      ["Свечи · отлито / продано", r.made + " / " + r.sold], ["Прибыль", rubles(r.profit)]]) report.append(cityLabel(label, value));
  } else report.append(node("p", "Откройте заведение. Первая смена закончится через 15 минут."));
  pane.append(report, cityLabel("Свечи на складе", c.stock + " / 80"), cityLabel("Стоимость сети", rubles(c.worth)),
    cityLabel("Всего зачислено", rubles(c.earned - (c.pending?.profit || 0))),
    cityLabel("Вложения и реклама", rubles(c.spent)), cityLabel("Итог с учётом вложений", rubles(c.earned - c.spent)),
    node("p", "Расчёт идёт по времени сервера. Лимит без вас — " + c.offline + " ч. Школа продлевает работу сети до 48 ч.", "city-note"));
  if (c.boost) pane.append(cityLabel("Огласка +15%", c.boost + " смен"));
}

function cityEvent() {
  const c = cityData.city, [title, description, publicity, goods] = c.story;
  const supply = button(goods + " · 20 свечей", () => cityAct("event", {choice:1}));
  supply.disabled = c.stock + (c.listed?.stock || 0) > 60;
  cityModal(title, cityArt(15), node("p", description),
    button(publicity + " · +15% выручки на 2 ч", () => cityAct("event", {choice:0}), "primary"),
    supply, node("small", "На складе " + c.stock + " из 80 свечей. Для поставки нужно 20 свободных мест."));
}
