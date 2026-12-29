"use strict";

let leagueTab = "battle", leaguePage = 0;
const leagueName = player => player.name + " · " + player.tag.slice(-4).toUpperCase();
const leagueActions = {parade:"Шествие", vigil:"Бдение", show:"Гастроли", duel:"Дуэль"};

async function openLeague(keep = false, tab = leagueTab, index = leaguePage) {
  const data = await call("league", {page:index, section:tab});
  leaguePage = index;
  leagueTab = tab;
  cityData = data;
  renderCity("league", keep);
  scheduleLeague();
}

async function playLeague(action, fields, message, tab = leagueTab) {
  dialog.close();
  try {
    cityData = await call("league", {action, ...fields, page:leaguePage, section:tab, cityRev:cityData.cityRev});
  } catch (error) {
    await openLeague(true);
    throw error;
  }
  state = await call("home");
  leagueTab = tab;
  renderCity("league");
  feel("medium");
  say(message);
  scheduleLeague();
}

function scheduleLeague() {
  clearInterval(cityTimer);
  cityTimer = setInterval(() => {
    if (page !== "business" || cityTab !== "league") return clearInterval(cityTimer);
    if (!document.hidden && !busy && !dialog.open) run(() => openLeague(true));
  }, 30000);
}

function leaguePanel() {
  const {league:l, city:c} = cityData;
  const panel = node("section", "", "league"), hero = node("div", "", "league-hero");
  const title = {covens:"Ковены", bazaar:"Чёрный рынок"}[leagueTab];
  if (title) hero.classList.add("hero-" + leagueTab);
  hero.append(node("small", leagueTab === "bazaar" ? "ЛИГА САЛОНОВ  ·  ТОРГОВЫЕ РЯДЫ" :
    l.joined ? "СЕЗОН ДО ПОНЕДЕЛЬНИКА  ·  00:00 МСК" : "ТРИ РАЙОНА  ✧  ОДНА КОРОНА В КАЖДОМ"),
    node("h2", title || "Лига салонов"));
  panel.append(hero);
  if (!l.joined) {
    const card = node("article", "", "city-card");
    card.append(cityArt(15), node("h2", "Мадам, тут свои"),
      node("p", "«Эльвира клянётся, что однажды победила здесь саму себя. Но теперь на мостах дежурят настоящие игроки»."),
      node("p", "Каждую неделю разыгрываем три короны. Ваша личная карта и выкупленные филиалы сохраняются."),
      node("p", "Участники видят ваше имя из рейтинга, доступные заведения и сотрудников. Продажа или переход возможны только с вашим согласием."),
      c.levels.some(Boolean) ? button("Вступить в лигу бесплатно", () => playLeague("join", {}, "Добро пожаловать в лигу!", title ? leagueTab : "battle"), "primary")
        : button("Сначала открыть заведение →", () => businessPage("map"), "primary"),
      button("Изменить имя в рейтинге", () => leaderboard("empire")));
    panel.append(card);
    return panel;
  }
  const left = 3 - l.used.length;
  const seals = node("div", "", "league-seals");
  seals.setAttribute("aria-label", "Печатей осталось " + left + " из 3");
  for (let i=0; i<3; i++) seals.append(node("i", i<left ? "✦" : "·", i<left ? "intact" : ""));
  hero.append(node("p", leagueName(l)));
  if (!title) hero.append(seals);
  const tabs = node("div", "", "league-tabs");
  const count = l.offers.filter(o=>o.status === "open" && o.incoming).length;
  for (const [key,label] of [["battle","Борьба"],["covens","Ковены"],["bazaar","Рынок"],["market","Салоны"],["mail","Почта" + (count ? " •" : "")]]) {
    tabs.append(button(label, ()=>openLeague(false,key), leagueTab === key ? "primary" : ""));
  }
  panel.append(tabs);
  if (leagueTab === "battle") {
    panel.append(cityLabel("Печати · " + left + " из 3", "До финала " + Math.floor(l.until/3600) + " ч " + Math.floor(l.until%3600/60) + " мин"),
      node("p", "Каждое действие можно выбрать один раз до полуночи по Москве. При равенстве очков выше тот, кто раньше сделал последний ход.", "city-note"));
    if (l.crowns && c.lastCrown !== l.day - (l.day+3)%7)
      panel.append(button("Забрать награду · +15% выручки на " + l.crowns*2 + " ч", () => playLeague("claim", {}, "Награда применена к сети"), "primary"));
    const grid = node("div", "", "league-grid");
    c.districts.forEach((d,i) => {
      const area = node("article", "", "league-area"), ranks = l.ranks[i], leader = ranks[0];
      const name = node("div", "", "league-banner");
      name.style.backgroundPosition = "center " + [12,50,95][i] + "%";
      name.append(node("small", i===l.day%3 ? "✦ СЕГОДНЯ ЯРМАРКА" : "РАЙОН 0" + (i+1)), node("h3", d.name));
      area.append(name);
      if (!leader) area.append(node("p","Корона свободна. Сделайте первый ход."));
      for (const row of ranks) {
        const line = cityLabel((row.place===1 ? "♛ " : row.place + ". ") + leagueName(row), row.score + " оч.");
        if (row.tag === l.tag) line.classList.add("league-me");
        area.append(line);
      }
      const mine = ranks.find(r=>r.tag === l.tag);
      if (leader && leader.tag !== l.tag)
        area.append(node("small","До первого места · " + (leader.score - (mine?.score || 0) + 1) + " оч."));
      if (l.champions[i]) area.append(node("small","Прошлый сезон · " + leagueName(l.champions[i])));
      const open = c.levels[2*i] || c.levels[2*i+1];
      const go = button(open ? left ? "Сделать ход →" : "Печати потрачены" : "Открыть заведение →",
        () => open ? leagueTurn(i) : businessPage("map"));
      go.disabled = open && !left;
      area.append(go);
      grid.append(area);
    });
    panel.append(grid, node("p", "Корона даёт +15% к выручке сети на два часа. Награду можно забрать в течение следующего сезона.", "city-note"));
    if (l.news.length) {
      const paper = node("article", "", "league-news");
      paper.append(node("h3", "Городские слухи"));
      for (const n of l.news) {
        const headline = {
          parade:"По улице несут портрет кассира. Шествие организует ",
          show:"Аншлаг на гастролях! Билеты продаёт ",
          vigil:"Десять свечей погасли одновременно. Бдение проводит ",
          duel:"На мосту дуэль! Вызов бросает ",
        }[n.move];
        const item = node("div");
        item.append(node("small", c.districts[n.district].name), node("p", headline + leagueName(n) + " (+" + n.points + ")" +
          (n.rival_tag ? ". Соперник · " + leagueName({name:n.rival, tag:n.rival_tag}) + " (−2)" : "")));
        paper.append(item);
      }
      panel.append(paper);
    }
  } else if (leagueTab === "covens") renderCovens(panel);
  else if (leagueTab === "bazaar") renderBazaar(panel);
  else if (leagueTab === "market") leagueMarket(panel);
  else leagueMail(panel);
  panel.append(button("Пригласить соперника", () => gameInvite(cityData.invite || "?view=guru&startapp=guru_league",
    "Приглашение в лигу", "В «Гуру» делят город. Вступай в Лигу салонов и попробуй забрать у меня корону! Мой салон · " + leagueName(l))));
  panel.append(group(button("↻ Обновить", ()=>openLeague(true)),
    button("Выйти из лиги", ()=>cityModal("Покинуть лигу?", node("p","Вы покинете ковен без возврата взносов. Открытые предложения отменятся, товар вернётся на склад. Очки и потраченные печати сохранятся до конца сезона."),
      button("Покинуть лигу", ()=>playLeague("leave", {}, "Вы покинули лигу", "battle"))))));
  return panel;
}

function leagueTurn(district) {
  const {league:l,city:c} = cityData, top = l.ranks[district][0];
  const crew = Object.values(c.team).filter(w=>Math.floor(w.site/2) === district);
  const actions = node("div", "", "city-stack");
  const challenge = top && top.tag !== l.tag && top.score >= 2;
  for (const [move,points,note,allowed] of [
    ["parade",l.day%3 === district ? 7 : 5,"Бесплатно. В день ярмарки на 2 очка больше.",true],
    ["show",6+Math.max(0,...crew.map(w=>w.skill)),"Нужен сотрудник в районе. Каждый курс лучшего артиста даёт ещё одно очко.",crew.length],
    ["vigil",9,"Потратить 10 свечей. На складе " + c.stock + ".",c.stock>=10],
    ["duel",7,challenge ? "Отнять ещё 2 очка у лидера · " + leagueName(top) : "Нужен чужой лидер с двумя очками.",challenge],
  ]) {
    const used = l.used.includes(move);
    const option = button("", ()=>playLeague("campaign",{district,move,day:l.day,target:top?.tag}, leagueActions[move] + " · +" + points + " оч."), "league-option");
    option.append(node("strong", leagueActions[move] + (used ? " · Уже сыграно" : " · +" + points)), node("span", note));
    option.disabled = used || !allowed;
    actions.append(option);
  }
  cityModal(c.districts[district].name, node("p", "Один ход расходует одну печать."), actions);
}

function leagueMarket(panel) {
  const l = cityData.league;
  panel.append(node("p","Выберите соперника и предложите сделку. На ответ даётся 24 часа. Продавец получает сумму за вычетом 5% комиссии.", "city-note"));
  if (!l.rivals.length) panel.append(node("p", "Других салонов на этой странице пока нет."));
  for (const rival of l.rivals) {
    const card = button("", ()=>leagueShop(rival), "league-option");
    const count = rival.assets.filter(a=>a.kind==="site").length;
    card.append(node("strong",leagueName(rival)),node("span","Заведений на продажу · " + count + "   /   Сотрудников · " + (rival.assets.length-count)));
    panel.append(card);
  }
  if (l.page) panel.append(button("← Назад",()=>openLeague(false,"market",l.page-1)));
  if (l.more) panel.append(button("Дальше →",()=>openLeague(false,"market",l.page+1)));
  panel.append(node("p","Доступны пустующие заведения вне выкупленных районов. Последнее заведение и бесплатный прилавок остаются за хозяином. Стоимость сделки устанавливает город.", "city-note"));
}

function lotName(o) {
  const c = cityData.city;
  if (o.kind === "site") return c.sites[o.asset].name + " · Ур. " + o.grade;
  return c.staff[o.asset][0] + (o.grade >= 4 ? " · Управляет" : "") + " · Курсы " + o.grade%4;
}

function leagueShop(rival) {
  const body = node("div", "", "city-stack"), c = cityData.city;
  if (!rival.assets.length) body.append(node("p","Свободных заведений и сотрудников нет."));
  for (const a of rival.assets) {
    const staff = a.kind === "staff", duplicate = staff ? c.team[a.asset] : c.levels[a.asset];
    const tile = button("", ()=>leagueBid(rival,a), "league-lot");
    tile.append(cityArt(a.asset,!staff), node("span",lotName(a) + " · " + (duplicate ? "Уже есть" : rubles(a.price))));
    tile.disabled = !!duplicate;
    body.append(tile);
  }
  cityModal(leagueName(rival),body);
}

function leagueBid(rival, lot) {
  const c = cityData.city, staff = lot.kind === "staff", body = node("div", "", "city-stack");
  const offer = dest => playLeague("offer", {...lot,dest,tag:rival.tag}, "Предложение отправлено", "mail");
  body.append(cityArt(lot.asset,!staff),node("p", leagueName(rival) + " · " + rubles(lot.price)),
    node("p", "Деньги спишутся при согласии владельца. До этого можно отозвать предложение. Если денег или мест не хватит, сделка не состоится."));
  if (cityCash() < lot.price) body.append(node("p","Не хватает " + rubles(lot.price-cityCash())));
  else if (!staff) body.append(button("Предложить выкуп · " + rubles(lot.price),()=>offer(null),"primary"));
  else {
    body.append(node("p","Зарплата за смену · " + rubles(c.staff[lot.asset][3]*(lot.grade>=4 ? 2 : 1))));
    c.levels.forEach((level,i)=>{
      if (Object.values(c.team).filter(w=>w.site===i).length < Math.min(level,2))
        body.append(button("Переманить · " + c.sites[i].name,()=>offer(i),"primary"));
    });
    if (!body.querySelector("button")) body.append(node("p","В команде нет свободных мест."));
  }
  cityModal(lotName(lot), body);
}

function leagueMail(panel) {
  const labels = {sold:"Сделка закрыта", expired:"Срок истёк", declined:"Отказ", withdrawn:"Снято", cancelled:"Отозвано"};
  const offers = cityData.league.offers;
  if (!offers.length) panel.append(node("p","За последние двое суток писем нет. Загляните в салоны соперников."));
  for (const o of offers) {
    const card = node("article", "", "city-card"), net = o.price - Math.ceil(o.price/20);
    const respond = action => playLeague(action, {token:o.token}, action === "accept" ? "Сделка закрыта" : "Предложение закрыто");
    card.append(node("small", (o.incoming ? "От кого · " : "Кому · ") + leagueName(o)), node("h2", lotName(o)),
      cityLabel(o.incoming ? "Вам после комиссии" : "Цена", rubles(o.incoming ? net : o.price)));
    if (o.kind === "staff") card.append(node("p","Новое место · " + cityData.city.sites[o.dest].name));
    if (o.status === "open") {
      card.append(node("p","Осталось " + Math.ceil(o.left/60) + " мин"));
      if (o.incoming) card.append(button("Рассмотреть →", ()=>cityModal(lotName(o),
        node("p","Вы передадите " + (o.kind==="site" ? "заведение" : "сотрудника со всем опытом") + " игроку " + leagueName(o) + ". Отменить сделку после передачи нельзя."),
        cityLabel("Цена",rubles(o.price)),cityLabel("Комиссия",rubles(o.price-net)),
        button("Передать за " + rubles(net),()=>respond("accept"),"primary")), "primary"));
      card.append(button(o.incoming ? "Отказать" : "Отозвать",()=>respond("cancel")));
    } else card.append(node("strong",labels[o.status]));
    panel.append(card);
  }
}
