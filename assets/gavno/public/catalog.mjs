export const layers = [
  { name: 'Верхний слой', short: 'Верх', material: 'Свежие кучи и помёт', tone: 'amber', odor: 28 },
  { name: 'Средний слой', short: 'Середина', material: 'Комья слежавшегося дерьма', tone: 'green', odor: 17 },
  { name: 'Глубокий слой', short: 'Глубина', material: 'Липкая навозная жижа', tone: 'blue', odor: 34 },
];

export const scraps = {
  dog: { name: 'Собачье дерьмо', icon: 'dung', note: '+47 к вони · быстро собирает мух', text: 'Пёсик маленький. А воняет, сука, на целый падъезд.', temp: 12, wet: 5, air: -15, food: 19, odor: 47 },
  cow: { name: 'Коровья лепёха', icon: 'dung', note: '+16 к влажности · много органики', text: 'Лепёха накрыла пол-ямы. Жуки обьявили выходной.', temp: 5, wet: 16, air: -8, food: 25, odor: 13 },
  chicken: { name: 'Куриное гавно', icon: 'steam', note: '+19 °C · едко пахнет', text: 'Курица снесла напалм. Опарыши охуели от щастья.', temp: 19, wet: 8, air: -13, food: 23, odor: 29 },
  goat: { name: 'Козьи катышки', icon: 'pellets', note: '+14 к воздуху · подсушивают слой', text: 'Казёл насрал горошком. Теперь хоть дышать можна.', temp: 1, wet: -10, air: 14, food: 13, odor: 4 },
  pig: { name: 'Свиная жижа', icon: 'drop', note: '+24 к влажности · −22 к воздуху', text: 'Хлюпнуло так, што у жука в норе всплыл диван.', temp: 3, wet: 24, air: -22, food: 22, odor: 23 },
  pigeon: { name: 'Голубиный высер', icon: 'steam', note: '−12 к влажности · +22 к вони', text: 'Голубь мира ёбнул точно в цель. Дышать нечем.', temp: 4, wet: -12, air: -6, food: 15, odor: 22 },
  leaves: { name: 'Сухие листья', icon: 'wind', note: '−18 к вони · забирают лишнюю влагу', text: 'Проступили сухие листья. Они впитали влагу и приглушили запах.', temp: -4, wet: -15, air: 17, food: 12, odor: -18 },
  peel: { name: 'Овощные очистки', icon: 'leaf', legacy: true, text: 'Показались размякшие овощные очистки.', temp: 8, wet: 7, air: -5, food: 22, odor: 3 },
  fish: { name: 'Тухлая рыба', icon: 'fish', legacy: true, text: 'Земля пахнет тухлой рыбой.', temp: 18, wet: 14, air: -17, food: 26, odor: 22 },
};

export const cultures = {
  beetles: { name: 'Жуки-навозники', icon: 'beetle', text: 'Через рыхлые комья лезут чёрные жуки. Один уже катит шарик.', condition: '24–45 °C, влага 42–69%, воздух от 48%, вонь до 54%.', layer: 1, tone: 'amber', sighting: 'Навозники покатили шары' },
  larvae: { name: 'Мясные опарыши', icon: 'worm', text: 'Тёплая куча кишит белыми личинками мясных мух.', condition: '40–64 °C, влага от 60%, воздух от 18%, вонь от 52%.', layer: 0, tone: 'green', sighting: 'Из дерьма полезли опарыши' },
  drainFlies: { name: 'Канализационные мушки', icon: 'moth', text: 'Из мокрой жижи выползли мелкие мушки с мохнатыми крыльями.', condition: '20–44 °C, влага от 66%, воздух до 54%, вонь 35–78%.', layer: 2, tone: 'blue', sighting: 'В жиже завелись канализационные мушки' },
  gas: { name: 'Навозный пузырь', icon: 'bubbles', text: 'Липкая плёнка надулась и закачалась. Пузырь успели поймать в банку.', condition: 'Влага от 68%, воздух до 44%, вонь от 85%.', layer: 2, tone: 'purple' },
  rescuer: {name:'Знак спасателя', icon:'flag', tone:'green', bonus:true, text:'Дерьмо осталось в яме. Все участники на месте.', condition:'Выполните три задачи до конца катастрофы.'},
  mutant: {name:'Светящийся мутант', icon:'beetle', tone:'purple', bonus:true, text:'Редкий жук с переливающимся панцирем и двойным эффектом.', condition:'Выведите редкую особь в питомнике.'},
  cup: {name:'Кубок помойки', icon:'flag', tone:'amber', bonus:true, text:'Вражеская куча повержена. Кубок остаётся у банды.', condition:'Победите в войне куч.'},
  caravan: {name:'Навозный караван', icon:'beetle', tone:'amber', bonus:true, text:'Два шара доставлены в нору. Банда делит добычу.', condition:'В эстафете разрыхлите склон и дождитесь доставки двух шаров.'},
  nursery: {name:'Белый выводок', icon:'worm', tone:'green', bonus:true, text:'Колония объела порцию до самых волокон.', condition:'В эстафете увлажните слой и дождитесь конца кормёжки.'},
  scarabBall: { name: 'Шар скарабея', icon: 'pellets', text: 'Банда наскребла полкило перегноя, а навозники скатали идеальный шар.', condition: 'Соберите 500 г перегноя и закажите шар у навозников в середине.', tone: 'amber', bonus: true },
  flyJar: { name: 'Банка дохлых мух', icon: 'fly', text: 'Пять мух. Ни одна, бля, не согласна с результатом переписи.', condition: 'Прихлопните вместе 5 мух в 3D. Вверху они появляются при вони выше 20%, в любом слое — от 68%.', tone: 'amber', bonus: true },
  mycelium: { name: 'Янтарная грибница', icon: 'mushroom', text: 'Золотистые нити проросли сквозь прелый навоз.', condition: 'Находка из старой кучи.', layer: 1, tone: 'green', legacy: true },
};

export const targets = Object.keys(cultures).filter((key) => !cultures[key].legacy && !cultures[key].bonus);
export const insects = targets.filter((key) => cultures[key].sighting);

export const tools = {
  loosen: ['wind', 'green', 'Взрыхлить гавно', '+20 воздух · −16 вонь · −7 влага · −4 °C'],
  water: ['drop', 'blue', 'Подлить воды', '+12 влага · −2 °C'],
  rake: ['layers', 'green', 'Разгрести бугор', 'Разнести половину крупнейшего бугра по соседним участкам · +8 воздух'],
  brood: ['worm', 'purple', 'Подселить опарышей', '100 г перегноя · двойная скорость разложения на 3 такта'],
  roll: ['pellets', 'amber', 'Скатать шар скарабея', '500 г перегноя · нужны жуки в середине · трофей в банки'],
  press: ['layers', 'amber', 'Утоптать в кашу', '−20 воздух · +10 вонь · +4 °C'],
  drain: ['drop', 'purple', 'Спустить жижу', '−18 влага · −8 вонь · +6 воздух'],
  ferment: ['steam', 'amber', 'Запустить брожение', '−8 органика · +9 °C · +14 вонь · −6 воздух'],
  transfer: ['arrow', 'green', 'Перебросить комья', '15 органики, 8 влаги и 6 вони в следующий слой по кругу'],
};
export const GOAL = 6;
export const TICK_MS = 2 * 60 * 60 * 1000;
export const SWARM_AT = 68;

export const flyCount = (index, odor) => odor >= SWARM_AT ? 8 : index === 0 && odor > 20 ? 2 : 0;

// Twelve slopes around a central summit. Amounts are in game grams.
export const SUMMIT = 12;
export const portionGrams = { dog: 420, cow: 950, chicken: 280, goat: 320, pig: 740, pigeon: 190, leaves: 230, peel: 340, fish: 450 };
export const grams = mass => mass.reduce((a,b) => a+b, 0);

// A second ring holds material that has slid to the foot of each slope.
export const FOOT = SUMMIT + 1;
export const BAIT_MS = 45000;

// Shared by SQLite snapshots and the renderer. The most severe slide leaves
// 28% on site, so even both beetles together with the larvae fit that budget.
export const BEETLE_START = [3600, 10500];
export const ROLL_MS = 3300;
export const HAUL_MS = 5000;
export const FEAST_MS = 32000;
export function feeding(scrap, elapsed) {
  const size = scrap === 'leaves' ? 0 : (portionGrams[scrap] ?? 0);
  const bites = Math.min(24, Math.max(0, Math.floor((elapsed - 3200) / 1200)));
  const eaten = Math.floor(Math.floor(size * .14) * bites / 24);
  const ball = Math.floor(size * .06);
  const loads = BEETLE_START.map(start => Math.floor(ball * Math.min(1, Math.max(0, (elapsed-start)/ROLL_MS))));
  const carried = loads[0]+loads[1];
  const delivered = size ? BEETLE_START.filter(start=>elapsed>=start+ROLL_MS+HAUL_MS).length : 0;
  return {eaten, carried, delivered, loads, total:eaten+carried};
}

export const incidents = {
  slide: {name:'Оползень', icon:'layers', tasks:['Разгрести завал','Укрепить склон','Отвести жижу']},
  flood: {name:'Потоп', icon:'drop', tasks:['Пробить слив','Разрыхлить дно','Засыпать сухим помётом']},
  swarm: {name:'Нашествие мух', icon:'fly', tasks:['Развесить ловушки','Проветрить яму','Закрыть приманку']},
};
export const traits = {
  dig: ['Землекоп','+20 г перегноя при разложении корма'],
  guard: ['Сторож','+1 такт на спасение кучи'],
  scout: ['Налётчик','+1 очко за первый успешный налёт в бою'],
};
export const tactics = {
  farm: ['Заготовка','dung','+3 очка, если нет налёта'],
  raid: ['Заслать паразитов','worm','Срыв заготовки и +4 очка против неё'],
  guard: ['Карантин','layers','+1 очко или +4 против паразитов'],
};
