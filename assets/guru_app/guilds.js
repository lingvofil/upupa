"use strict";

let covenCode = "", bazaarTab = "lots", filterItem = "";
const goodsArt = {stock:"candles", amulet:"luxury-serpent", deck:"luxury-goldendeck"};
const glyphNames = ["Месяц","Мотылёк","Перо","Врата","Часы","Змей"];
const sigilArt = key => img("display-" + (key === "serpent" ? "luxury-serpent" : key) + ".webp", "", "guild-art");
const guildCard = () => node("article", "", "city-card guild-card");
const guildNote = text => node("p", text, "city-note");
function guildInput(label, value, max, numeric=false) {
  const box = node("label", "", "guild-label"), field = node("input");
  field.value = value;
  field.autocomplete = "off";
  if (numeric) {
    field.type = "number";
    field.inputMode = "numeric";
    field.min = 1;
    field.max = max;
  } else field.maxLength = max;
  box.append(node("span", label), field);
  return {box, field};
}

function createCoven() {
  const l = cityData.league, name = guildInput("Название · от 3 до 28 знаков", "", 28);
  const icons = node("div", "", "guild-icons"), privateBox = node("label"), check = node("input");
  let sigil = l.covens.sigils[0];
  l.covens.sigils.forEach((key, i) => {
    const option = button("", () => {
      sigil = key;
      for (const b of icons.children) b.setAttribute("aria-pressed", b === option);
    });
    option.setAttribute("aria-pressed", i === 0);
    option.append(sigilArt(key), node("span",glyphNames[i]));
    icons.append(option);
  });
  check.type = "checkbox";
  privateBox.append(check, " Только по приглашению");
  cityModal("Основать ковен", name.box, icons, privateBox,
    guildNote("До шести салонов. Глава выбирает район для маяка. После первого вклада очками сменить ковен можно только в понедельник."),
    button("Создать бесплатно", () => playLeague("coven_create", {name:name.field.value, sigil, private:check.checked}, "Круг открыт"), "primary"));
}

function enterCode() {
  const input = guildInput("Код из приглашения", covenCode, 20);
  cityModal("Тайный круг", input.box,
    guildNote("Проверьте код. После первого хода за ковен он останется вашим до конца сезона."),
    button("Вступить по коду", async () => {
      await playLeague("coven_join", {code:input.field.value.trim().toLowerCase()}, "Вы в ковене");
      covenCode = "";
    },"primary"));
}

function covenInvite(g) {
  const link = (cityData.invite || "?view=guru&startapp=guru_league").replace("guru_league", "guru_coven" + (g.code ? "_" + g.code : ""));
  gameInvite(link, "Приглашение в ковен", "Ищи нас в «Гуру» · " + g.name + (g.code ? ". Код " + g.code : ""));
}

function renderCovens(panel) {
  const {city:c,league:l} = cityData, g = l.covens;
  const act = (action,fields,msg) => playLeague("coven_"+action, {guild:g.id, day:l.day, ...fields},msg);
  if (g.prize) panel.append(button("Забрать короны · +15% на " + g.prize*3 + " ч",()=>act("claim",{},"Награда ковена получена"),"primary"));
  if (!g.id) {
    panel.append(guildNote("Соберите до шести салонов. Ходы в Лиге приносят очки и вам, и вашему ковену. За победу в районе участники получают усиление выручки."));
    if (g.bound) panel.append(guildNote("До понедельника можно вернуться только в свой ковен, если он ещё существует."));
    else panel.append(group(button("Основать ковен",createCoven,"primary"),button(covenCode ? "Открыть приглашение ✦" : "Ввести код",enterCode)));
    if (!g.public.length && !g.bound) panel.append(guildNote("Пока нет открытых ковенов. Станьте первым основателем."));
    for (const clan of g.public) {
      const row = button("", () => cityModal(clan.name, sigilArt(clan.sigil),
        guildNote("После первого результативного хода сменить ковен можно только со следующего сезона."),
        button("Вступить бесплатно", () => act("join",{guild:clan.id},"Вы в ковене"),"primary")), "guild-row");
      row.append(sigilArt(clan.sigil),node("strong",clan.name),node("span",clan.size + " / " + g.limit));
      row.disabled = !g.bound && clan.size >= g.limit;
      panel.append(row);
    }
  } else {
    const card = guildCard(), captain = g.members[0].me;
    card.append(sigilArt(g.sigil), node("h3",g.name), guildNote((captain?"Вы глава":"Глава · "+leagueName(g.members[0])) +
      " · Мест занято " + g.size + "/" + g.limit),cityLabel("Общая казна",rubles(g.funds)));
    if (g.focus != null) card.append(node("strong","Маяк · " + c.districts[g.focus].name + " · +2 до полуночи"));
    card.append(group(button("Внести в казну",()=>cityModal("Общая казна",guildNote("Взносы безвозвратные. Глава может тратить их только на маяк."),
      ...[250,500,1000].map(amount=>button("Внести "+rubles(amount),()=>act("fund",{amount},"Казна пополнена"))))),
      button("Пригласить",()=>covenInvite(g))));
    if (g.code) card.append(guildNote("Код для вступления · " + g.code));
    const details = node("details");
    details.append(node("summary","Состав и взносы · " + g.members.length));
    for (const m of g.members) details.append(cityLabel((m.me?"Вы · ":"")+leagueName(m),m.score+" оч. / "+rubles(m.donated)));
    details.append(guildNote("Покинувшие круг участники с очками сохраняют место до конца сезона. Глава передаёт роль старейшему участнику."),
      button("Покинуть ковен",()=>cityModal("Покинуть ковен?",guildNote("Взносы останутся в казне. Если вы последний участник, ковен закроется. После вклада очками другой круг доступен только с понедельника."),
        button("Выйти",()=>act("leave",{},"Вы вышли из ковена")))));
    card.append(details);
    panel.append(card,guildNote("Каждый ваш ход в «Борьбе» приносит столько же очков ковену. Глава может зажечь один маяк за "+rubles(g.beacon)+" в день. До полуночи он добавляет 2 командных очка за каждый следующий ход и обряд в выбранном районе."));
    const rite = guildCard();
    rite.append(node("h3","Обряд двух теней"),guildNote("По амулету от двух разных участников. Первая тень приносит 3 очка, вторая ещё 12. У каждого одна попытка в день. Нужен бизнес в выбранном районе."),
      button("Амулеты · "+ (c.amulet||0) +"   /   На рынок →",()=>openLeague(false,"bazaar")));
    panel.append(rite);
  }
  const grid = node("div","","league-grid");
  c.districts.forEach((d,i)=>{
    const card = node("article","","league-area"), banner = node("div","","league-banner");
    banner.style.backgroundPosition = "center " + [12,50,95][i] + "%";
    banner.append(node("small",g.focus===i?"✦ МАЯК ГОРИТ":"КОМАНДНЫЙ ЗАЧЁТ"),node("h3",d.name));
    card.append(banner);
    if (!g.ranks[i].length) card.append(guildNote("Пока никто не занял район."));
    for (const r of g.ranks[i]) {
      const row = cityLabel((r.place===1?"♛ ":r.place+". ")+r.name,r.score+" оч.");
      row.classList.add("guild-rank");
      row.prepend(sigilArt(r.sigil));
      if (r.guild===g.id) row.classList.add("league-me");
      card.append(row);
    }
    if (g.id) {
      const rites = g.rites[i], mine = g.rites.flat().some(m=>m.me);
      const leader = g.ranks[i][0], ours = g.ranks[i].find(r=>r.guild===g.id);
      if (leader && leader.guild !== g.id)
        card.append(guildNote("До лидерства · " + (leader.score - (ours?.score || 0) + 1) + " оч."));
      if (ours?.players === 1) card.append(guildNote("Для награды здесь нужен ход ещё одного участника."));
      card.append(node("small", rites.length ? (rites.length===2?"✦ Обряд завершён · ":"✧ Нужен напарник · ") + rites.map(leagueName).join(" + ") : "Обряд · 0 из 2"));
      if (!mine && rites.length < 2 && (c.levels[i*2] || c.levels[i*2+1])) {
        const use = button(rites.length?"Завершить · 1 амулет":"Начать · 1 амулет",()=>act("rite",{district:i},"Тень заняла место в круге"),"primary");
        use.disabled = !c.amulet;
        card.append(use);
      }
      if (g.members[0].me && g.focus == null) {
        const light = button("Маяк · "+rubles(g.beacon),()=>cityModal(d.name,guildNote("Выбор района до полуночи. С казны спишется "+rubles(g.beacon)+"."),
          button("Зажечь маяк",()=>act("light",{district:i},"Маяк горит"),"primary")));
        light.disabled = g.funds < g.beacon;
        card.append(light);
      }
    }
    grid.append(card);
  });
  panel.append(grid,guildNote("Если в победившем ковене очки за район набрали хотя бы двое, каждый, кто принёс очки, получает +15% к выручке на 3 часа. Заберите награду на следующей неделе. При равенстве выше тот, кто набрал очки раньше."));
}

const stockOf = item => cityData.city[item] || 0;
const held = item => cityData.city.listed?.[item] || 0;
const freeSpace = item => cityData.league.bazaar.goods[item][1] - stockOf(item) - held(item);
const bazaarAction = (action,fields,msg)=>playLeague("bazaar_"+action,fields,msg);

function postLot(item) {
  const market = cityData.league.bazaar, [name,,limit] = market.goods[item];
  const qty = guildInput("Количество · доступно " + stockOf(item), 1, stockOf(item), true),
    price = guildInput("Цена за штуку · до " + rubles(limit), {stock:22,amulet:180,deck:600}[item], limit, true),
    output = node("strong"), post = button("Выставить на 24 часа",()=>bazaarAction("post",
      {item,qty:qty.field.valueAsNumber,price:price.field.valueAsNumber},"Лот выставлен"),"primary");
  function update() {
    const q=qty.field.valueAsNumber, p=price.field.valueAsNumber, total=q*p;
    post.disabled=!(Number.isInteger(q)&&q>0&&q<=stockOf(item)&&Number.isInteger(p)&&p>0&&p<=limit&&total>=2);
    output.textContent=post.disabled?"Проверьте цену и количество. Минимум за лот 2 ₽.":"После комиссии получите "+rubles(total-Math.ceil(total/20));
  }
  qty.field.oninput=price.field.oninput=update;
  update();
  cityModal(name,qty.box,price.box,output,guildNote("Продаётся вся партия. Пока товар на рынке, он занимает место на складе. Вернуть можно в любой момент до продажи."),post);
}

function bazaarWorkshop(panel, market) {
  for (const [item,[title,cap]] of Object.entries(market.goods)) {
    const card=guildCard();
    card.append(sigilArt(goodsArt[item]),node("h3",title),guildNote("Доступно "+stockOf(item)+" · На рынке "+held(item)+" · Вместимость "+cap));
    if(item==="stock") {
      const keep=cityData.city.keep || 0;
      card.append(guildNote("Свечная отливает свечи, лавка продаёт их автоматически. Выберите, сколько оставить для себя."),
        group(...[0,10,20,40].map(n=>button((keep===n?"✓ ":"")+n,()=>bazaarAction("keep",{keep:n},"Запас сохранён"),keep===n?"primary":""))));
    } else {
      const [source,qty,cost]=market.recipes[item];
      const make=button("Создать · "+qty+(source==="stock"?" свечи":" амулета")+" + "+rubles(cost),()=>bazaarAction("craft",{item},"Изделие готово"));
      make.disabled=stockOf(source)<qty||cityCash()<cost||freeSpace(item)<1;
      card.append(guildNote(item==="deck"?"Раскройте колоду для +15% к выручке на 4 смены. Время усилений складывается.":"Амулеты нужны ковену для обряда и мастеру для создания колод."),make);
      if (item==="deck" && stockOf(item)) card.append(button("Раскрыть одну колоду",()=>bazaarAction("read",{},"Усиление на четыре смены добавлено")));
    }
    const sell=button("Продать партию",()=>postLot(item),"primary");
    sell.disabled=!stockOf(item)||market.lots.filter(a=>a.mine).length>=market.limit;
    card.append(sell);
    panel.append(card);
  }
}

function renderBazaar(panel) {
  const market=cityData.league.bazaar;
  const own=market.lots.filter(a=>a.mine);
  const nav=node("div","","bazaar-nav");
  for (const [key,label] of [["lots","Торги"],["work","Мастерская"],["mine","Мои · "+own.length]]) {
    nav.append(button(label,()=>{bazaarTab=key;return openLeague(false,"bazaar");},key===bazaarTab?"primary":""));
  }
  panel.append(nav,guildNote("Цена за штуку от продавца. Покупка целиком, комиссия с продавца 5% с округлением вверх. До четырёх лотов на 24 часа."));
  if (bazaarTab==="work") return bazaarWorkshop(panel, market);
  if (bazaarTab==="lots") {
    const filters = node("div","","bazaar-filter");
    for (const [key,[label]] of Object.entries({"":["Всё"],...market.goods})) {
      filters.append(button(label,()=>{filterItem=key;return openLeague(false,"bazaar");},filterItem===key?"primary":""));
    }
    panel.append(filters);
  }
  const rows=bazaarTab==="mine"?own:market.lots.filter(a=>!a.mine&&(!filterItem||a.item===filterItem));
  if (!rows.length) panel.append(guildNote(bazaarTab==="mine" ? "У вас нет выставленных лотов." :
    "Нет подходящих лотов. В мастерской можно изготовить и выставить свои товары."));
  const grid=node("div","","bazaar-lots");
  for (const lot of rows) {
    const card=guildCard(), name=market.goods[lot.item][0];
    const minutes = Math.ceil(lot.left/60);
    const remaining = minutes ? (minutes>=60 ? Math.floor(minutes/60)+" ч " : "") + minutes%60+" мин" : "Срок истёк";
    card.append(sigilArt(goodsArt[lot.item]),node("h3",name+" × "+lot.qty),guildNote((lot.mine?"Ваш лот":leagueName(lot))+" · "+remaining),
      cityLabel("За штуку",rubles(lot.price)),cityLabel(lot.mine?"После комиссии":"Вся партия",rubles(lot.mine?lot.net:lot.total)));
    if (lot.mine) card.append(button(lot.left?"Снять с продажи":"Вернуть на склад",()=>bazaarAction("cancel",{token:lot.token},"Товар возвращён")));
    else {
      const reason=freeSpace(lot.item)<lot.qty?"Не хватает места":cityCash()<lot.total?"Не хватает денег":"";
      const buy=button(reason||"Купить · "+rubles(lot.total),()=>cityModal(name+" × "+lot.qty,
        guildNote("Продавец · "+leagueName(lot)),cityLabel("Останется в кассе",rubles(cityCash()-lot.total)),
        button("Купить за "+rubles(lot.total),()=>bazaarAction("buy",{token:lot.token},"Партия поступила на склад"),"primary")),"primary");
      buy.disabled=!!reason;
      card.append(buy);
    }
    grid.append(card);
  }
  if (rows.length) panel.append(grid);
  if (bazaarTab==="mine") {
    panel.append(node("h3","Последние сделки"));
    if (!market.history.length) panel.append(guildNote("Здесь появятся покупки и продажи."));
    for (const h of market.history) panel.append(cityLabel(market.goods[h.item][0]+" × "+h.qty+" · "+leagueName(h),(h.amount>0?"+":"")+rubles(h.amount)));
  }
}
