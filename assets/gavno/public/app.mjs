import { incidents, traits, tactics, cultures, feeding, SUMMIT, grams, portionGrams, flyCount, GOAL, layers, scraps, SWARM_AT, targets, tools } from './catalog.mjs';

const paths = {
  layers: '<path d="m12 3 9 5-9 5-9-5 9-5ZM3 12l9 5 9-5M3 16l9 5 9-5"/>',
  group: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2m20 0v-2a4 4 0 0 0-3-3.9M15 3.2a4 4 0 0 1 0 7.6"/><circle cx="9" cy="7" r="4"/>',
  book: '<path d="M12 7a4 4 0 0 0-4-4H3v16h5a4 4 0 0 1 4 2 4 4 0 0 1 4-2h5V3h-5a4 4 0 0 0-4 4Zm0 0v14"/>',
  leaf: '<path d="M20.8 3.2C14 3 6 5 5 11c-1 5 3 8 7 7 6-1 8-8 8.8-14.8ZM3 21l10-10"/>',
  wind: '<path d="M3 8h12a2.5 2.5 0 1 0-2.5-2.5M2 12h17a2.5 2.5 0 1 1-2.4 3.2M4 16h6a2.5 2.5 0 1 1-2.5 2.5"/>',
  thermometer: '<path d="M10 14.5V5a2 2 0 0 1 4 0v9.5a4 4 0 1 1-4 0ZM12 10v7"/>',
  drop: '<path d="M12 2C10 6 5 11 5 15a7 7 0 0 0 14 0c0-4-5-9-7-13ZM8 15a4 4 0 0 0 2 3.3"/>',
  mushroom: '<path d="M3 13a9 9 0 1 1 18 0H3Zm7 0-1 6c0 2 6 2 6 0l-1-6M8 9h.01M15 7h.01M16 11h.01"/>',
  worm: '<path d="M3 15c4 6 8 4 9-1l1-5c1-5 6-5 8-2M6 16l1 3m5-8 3 1m1-6 1 3m3-1h.01"/>',
  clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  zap: '<path d="m13 2-9 12h7l-1 8 10-12h-7l1-8Z"/>',
  flag: '<path d="M5 21V3m0 1c6-5 8 5 14 0v11c-6 5-8-5-14 0"/>',
  secret: '<path d="M2 12s4-6 10-6 10 6 10 6-4 6-10 6S2 12 2 12Zm1 8L21 4"/><circle cx="12" cy="12" r="2"/>',
  fish: '<path d="M3 12s3-5 8-5c4 0 6 3 6 3l4-3v10l-4-3s-2 3-6 3c-5 0-8-5-8-5Zm5 0h.01"/>',
  dung: '<path d="M7 10c-1-3 2-4 4-4 2 0 3-1 2-3 3 1 4 3 3 6 4 0 5 3 3 5 4 1 4 6 0 6H5c-4 0-4-5 0-6-1-2 0-4 2-4Zm0 0h5M5 14h10"/>',
  pellets: '<circle cx="7" cy="8" r="3"/><circle cx="17" cy="9" r="3.4"/><circle cx="11" cy="17" r="4"/>',
  steam: '<path d="M6 20c-5-5 5-6 0-12m6 12c-5-7 5-9 0-16m6 16c-5-5 5-6 0-12"/>',
  fly: '<path d="M11 10C8 3 2 4 3 9c0 3 5 6 8 4m2-3c3-7 9-6 8-1 0 3-5 6-8 4"/><ellipse cx="12" cy="13.5" rx="2.4" ry="6"/>',
  beetle: '<ellipse cx="12" cy="13" rx="5" ry="7"/><path d="M12 9v11M9 6V4l-2-2m8 4V4l2-2m-9 8L4 9m4 5H3m5 3-4 3m12-10 4-1m-4 5h5m-5 3 4 3"/>',
  moth: '<path d="M12 17C6 19 2 15 3 9c1-5 6-5 9 2 3-7 8-7 9-2 1 6-3 10-9 8Zm0-6v8m0-9-3-6m3 6 3-6"/>',
  jar: '<path d="M8 3h8v4H8zm1 4v2l-3 3v8c0 1 1 2 2 2h8c1 0 2-1 2-2v-8l-3-3V7m-9 7h12"/>',
  bubbles: '<circle cx="9" cy="14" r="5"/><circle cx="18" cy="7" r="3.5"/><circle cx="19" cy="17" r="2.5"/>',
  plus: '<path d="M12 5v14M5 12h14"/>',
  arrow: '<path d="M4 12h15m-6-6 6 6-6 6"/>',
  chevron: '<path d="m9 6 6 6-6 6"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  share: '<path d="M12 15V3m-4 4 4-4 4 4M5 12v8h14v-8"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
};
const icon = (name, size = 20) => `<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.55" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] ?? paths.layers}</svg>`;
const escape = (value) => String(value).replace(/[&<>"']/g, (character) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[character]);
const telegram = window.Telegram?.WebApp;
const nav = document.getElementById('nav');
const main = document.getElementById('main');
const dialog = document.getElementById('dialog');
const profile = document.getElementById('profile');
const toast = document.getElementById('toast');
const date = new Intl.DateTimeFormat('ru', { timeZone: 'Europe/Moscow', hour: '2-digit', minute: '2-digit' });
const tabs = [ ['pit', 'dung', 'Куча'], ['group', 'group', 'Банда'], ['lab','beetle','Мутанты'], ['war','flag','Войны'], ['catalog', 'jar', 'Банки'] ];
let view;
let page = 'pit';
let layer = 0;
let scrap = 'dog';
let action;
let toastTimer;
let busy = false;
let fetchedAt = 0;
let currentPit;
let initialError;
let returnReport;
let hiddenAt;
let tickReport;
const sceneChanges = new Map();
const buried = new Map();
const changeNames = { feed: 'Свежий подброс', water: 'Вода впиталась', loosen: 'Комья разворошены', reveal: 'Подброс разложился', hatch: 'Кто-то завёлся', swarm: 'Рой изменился' };
const clockCommands = ['advance'];
const cutawayImage = '/game/gavno/assets/insect-dung-cutaway.webp';

function reportTick(before, after, type, events) {
  const metrics = { temp: ['Тепло', '°'], wet: ['Влага', ' п.п.'], air: ['Воздух', ' п.п.'], odor: ['Вонь', ' п.п.'] };
  return {
    title: 'За 2 часа · +' + (after.humus - before.humus) + ' г перегноя',
    ready: after.ready && !before.ready,
    rows: after.layers.map((ground, index) => {
      const deltas = Object.entries(metrics).flatMap(([key, [label, unit]]) => {
        const diff = ground[key] - before.layers[index][key];
        return diff ? [`${label} ${diff > 0 ? '+' : '−'}${Math.abs(diff)}${unit}`] : [];
      });
      const material = events.find((event) => event.visual?.layer === index && event.visual.kind === 'reveal');
      const life = after.fauna[index] !== before.fauna[index];
      const notes = [ground.loss ? 'Убыло ' + ground.loss + ' г' : '',
        ground.eaten ? 'Из них съели ' + ground.eaten + ' г, унесли ' + ground.carried + ' г' : '', material ? `Разложилось: ${scraps[ground.deposit]?.name.toLowerCase()}` : '',
        life ? (after.fauna[index] ? `Появились: ${cultures[after.fauna[index]].name.toLowerCase()}` : 'Насекомые ушли') : '',
        before.layers[index].odor < SWARM_AT && ground.odor >= SWARM_AT ? 'Слетелись мухи' : ''].filter(Boolean);
      return { index, deltas, notes };
    }),
  };
}

function tickReportMarkup() {
  if (!tickReport) return '';
  return `<section class="tick-report" aria-label="Изменения за промотку"><div class="tick-report-title"><h2>${tickReport.title}</h2></div>
    ${tickReport.rows.map(({ index, deltas, notes }) => `<button class="tick-row" data-layer="${index}" data-jump><strong>${layers[index].short}</strong><span>${notes.length ? `<b>${notes.map(escape).join(' · ')}</b>` : ''}${deltas.join(' · ') || (notes.length ? '' : 'Без заметных изменений')}</span>${icon('chevron', 14)}</button>`).join('')}
    ${tickReport.ready ? '<p>Добыча готова. Её можно поймать в банку в разделе «Кого ловим».</p>' : ''}</section>`;
}

function hint(message) {
  toast.textContent = message;
  toast.classList.add('visible');
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => toast.classList.remove('visible'), 3400);
}

function timeLeft(finish) {
  const minutes = Math.max(0, Math.ceil((finish - view.now - (Date.now() - fetchedAt)) / 60000));
  if (!minutes) return 'сейчас';
  const hours = Math.floor(minutes / 60);
  return `${hours ? `${hours} ч ` : ''}${minutes % 60 || hours === 0 ? `${minutes % 60} мин` : ''}`.trim();
}

function refreshTime() {
  for (const element of document.querySelectorAll('[data-next]')) {
    element.textContent = timeLeft(view.nextTick);
  }
}

function membersLabel(count) {
  const suffix = count % 100 >= 11 && count % 100 <= 14 ? 'ов' : ({1: '', 2: 'а', 3: 'а', 4: 'а'})[count % 10] ?? 'ов';
  return `${count} участник${suffix}`;
}

function mission() {
  const target = cultures[view.target];
  const amount = Math.min(GOAL, view.goal.total);
  return `<section class="card mission"><div class="panel-heading"><span class="mini-icon green">${icon('flag', 17)}</span><h2>Кого ловим</h2><span class="tag cycle">ЦИКЛ ${view.cycle}</span></div>
    <div class="mission-content"><h3>${target.name}</h3><p>${layers[target.layer].name}. ${target.condition}</p>
    <div class="progress-label"><span>Вклад банды</span><strong>${amount} / ${GOAL}</strong></div>
    <div class="progress" role="progressbar" aria-label="Вклад банды" aria-valuemin="0" aria-valuemax="${GOAL}" aria-valuenow="${amount}"><i style="--progress:${amount / GOAL * 100}%"></i></div>
    <p class="helper">${view.ready ? 'Добыча готова. Банку сюда.' : `${view.demo ? 'Можно одному' : Math.min(2, view.goal.people) + ' / 2 участника'} · органика от 10%`}</p>
    ${view.ready ? `<button class="button primary full" data-command="harvest">${icon('jar', 17)} Поймать в банку</button>` : `<button class="text-button" data-page="group">Выбрать, кого ловить дальше ${icon('arrow', 15)}</button>`}</div></section>`;
}

function journal() {
  return `<section class="card journal"><div class="panel-heading"><span class="mini-icon amber">${icon('book', 17)}</span><h2>Что в куче творится</h2></div>
    <ul class="journal-list">${view.log.slice(0, 6).map((event) => `<li><span class="mini-icon ${event.icon === 'secret' ? 'purple' : 'neutral'}">${icon(event.icon, 17)}</span>
    <div><strong>${event.visual ? `<button class="journal-jump" data-layer="${event.visual.layer}" data-jump>${escape(event.title)}</button>` : escape(event.title)}</strong><p>${escape(event.detail)}</p></div><time datetime="${new Date(event.at).toISOString()}">${date.format(event.at)}</time></li>`).join('')}</ul></section>`;
}

let heap;
const heapReady = import('./heap.mjs').then(({ createHeap }) => createHeap(index => update({type:'swat', layer:index}))).catch(error => {
  console.warn('3D недоступно', error);
  return null;
});

function syncScene() {
  const cutaway = main.querySelector('.cross-section');
  if (!cutaway) return;
  const camera = cutaway.querySelector('.cutaway-camera');
  camera.dataset.focus = layer;
  if (heap) {
    camera.replaceChildren(heap.canvas);
    camera.classList.add('volume');
    heap.update(view, layer, sceneChanges.get(layer));
    const residents = main.querySelector('.residents strong');
    if(view.fauna[layer] !== 'larvae') {
      residents.textContent = residents.textContent === 'Пока никого' ? 'Опарыши' : residents.textContent + ' и опарыши';
    }
    cutaway.querySelector('.scene-label').textContent = '360° · Тяни для поворота';
    const visitors = view.bait[layer];
    const flies = flyCount(layer,view.layers[layer].odor) || visitors;
    if(visitors && !/мух|муш/i.test(residents.textContent)) residents.textContent += ' и мухи';
    const movement=view.terrain[layer].flow;
    if(movement && movement.id && sceneChanges.get(layer)?.kind==='feed') {
      const elapsed=performance.now()-sceneChanges.get(layer).at;
      const badge=cutaway.querySelector('.slide-notice');
      if(elapsed<7000) {
        badge.textContent=movement.collapse ? 'Обвал! Съехало '+movement.moved+' г' : 'Сползает '+movement.moved+' г';
        badge.classList.toggle('collapse',movement.collapse);
        badge.hidden=elapsed<1200;
        if(badge.hidden) setTimeout(()=>{badge.hidden=false;},1200-elapsed);
        setTimeout(()=>{badge.hidden=true;},7000-elapsed);
      }
    }
    cutaway.querySelector('.scene-trace').textContent = flies ? `Тапни по мухе · В банке ${view.caught}/5` : sceneChanges.get(layer)?.label ?? '';
    return;
  }
  const selectedChange = sceneChanges.get(layer);
  const trace = scraps[view.layers[layer].deposit];
  cutaway.querySelector('.scene-trace').textContent = selectedChange?.label ?? (trace ? `В слое: ${trace.name.toLowerCase()}` : '');
  for (const [index, band] of camera.querySelectorAll('.cutaway-band').entries()) {
    const ground = view.layers[index];
    const slice = camera.querySelectorAll('.mound-slice')[index];
    slice.style.setProperty('--girth', ground.life >= 35 ? '1.07' : '1.035');
    band.style.setProperty('--wet', Math.max(0, (ground.wet - 36) / 90));
    band.style.setProperty('--stink', Math.max(0, (ground.odor - 20) / 100));
    band.style.setProperty('--crumbs', Math.max(0, (ground.air - 30) / 100));
    band.dataset.deposit = ground.food >= 10 ? (ground.deposit ?? '') : '';
    band.classList.toggle('buried', (buried.get(index) ?? 0) > view.tick);
    const species = view.fauna[index] ?? '';
    const swarm = ground.odor >= SWARM_AT;
    const creatures = band.querySelector('.creatures');
    const population = `${species}:${swarm}`;
    if (creatures.dataset.population !== population) {
      creatures.dataset.population = population;
      creatures.innerHTML = (species ? Array.from({ length: 3 }, () => `<i class="critter ${species}"><b></b></i>`).join('') : '')
        + (swarm ? `<span class="swarm-flies">${icon('fly', 24)}${icon('fly', 17)}${icon('fly', 22)}</span>` : '');
    }
    const effect = band.querySelector('.scene-effect');
    const change = sceneChanges.get(index);
    if (change && effect.dataset.event !== change.id) {
      effect.dataset.event = change.id;
      const fresh = performance.now() - change.at < 1900;
      effect.innerHTML = fresh ? `<div class="particles ${change.kind}" data-scrap="${escape(change.scrap ?? '')}">${change.kind === 'feed' ? '<b class="thrown-scrap"></b>' : ''}${'<i></i>'.repeat(8)}</div>` : '';
      if (fresh) {
        slice.removeAttribute('data-motion');
        requestAnimationFrame(() => requestAnimationFrame(() => {
          slice.dataset.motion = change.kind;
        }));
      }
    }
  }
}

function relayCard() {
  const run=view.relay;
  const title=run?.route ? cultures[run.route].name : 'Навозная эстафета';
  const step=!run?1:run.helper?3:2;
  let text, buttons='';
  if(!run) {
    text='Открыто подкинь корм. Напарник польёт или разрыхлит слой. Ты или третий игрок сможете забрать трофей и перегной.';
    buttons='<button class="button secondary" data-relay="start">Выбрать корм для банды</button>';
  } else {
    const team=escape(run.starter)+(run.helper?' → '+escape(run.helper):'');
    text=layers[run.layer].name+' · '+team+'. ';
    if(!run.helper) {
      text+=run.canAct?'Выбери, кому помочь. Рыхление подсушит слой, полив охладит его.':'Передай ход другу. Ему нужно выбрать жуков или опарышей.';
      if(run.canAct) buttons=`<button class="button secondary" data-relay="loosen">${icon('beetle',17)} Взрыхлить · +100 г</button><button class="button secondary" data-relay="water">${icon('worm',17)} Полить · +150 г</button>`;
    } else {
      const reward=(run.route==='caravan'?100:150)+run.bonus;
      text+=(run.route==='caravan'?'Цель — два шара в норе. ':'Цель — накормить выводок. ')+(run.canAct?'Забери трофей и '+reward+' г перегноя.':'Финиш принимает другой участник.');
      if(run.canAct) buttons='<button class="button primary" disabled data-relay="finish">Забрать награду</button>';
    }
    if(!run.canAct && !view.demo) buttons='<button class="button secondary" data-dialog="invite">Позвать напарника</button>';
  }
  return `<section class="relay"><header>${icon('group',18)}<strong>${title}</strong><small>ЭТАП ${step}/3</small></header><p>${text}</p><div>${buttons}</div>${view.demo?'<small>В демо можно пройти все роли одному.</small>':'<small>Если финиширует третий участник, банда получает ещё 50 г.</small>'}</section>`;
}

function paintFeast() {
  if(!view || document.hidden) return;
  const now=view.now+Date.now()-fetchedAt;
  const finish=main.querySelector('[data-relay="finish"]');
  if(finish && view.relay) {
    const seconds=Math.max(0,Math.ceil((view.relay.readyAt-now)/1000));
    finish.disabled=seconds>0;
    finish.textContent=seconds?'До финиша · '+seconds+' с':'Забрать награду';
  }
  const patch=view.terrain[layer];
  const meter=main.querySelector('[data-feast]');
  if(!patch.work || !meter) return;
  const job=feeding(patch.last,now-patch.work.at);
  const remaining=grams(patch.mass)+patch.work.total-job.total;
  for(const node of main.querySelectorAll('[data-mass]')) node.textContent=remaining+' г';
  meter.textContent='Опарыши −'+job.eaten+' г · Жуки −'+job.carried+' г · В норе '+job.delivered+'/2';
}
setInterval(paintFeast,250);

function scene() {
  const selected = view.layers[layer];
  const swarm = selected.odor >= SWARM_AT;
  const resident = cultures[view.fauna[layer]];
  const stats = [[swarm ? 'fly' : 'steam', 'purple', 'Вонь', `${selected.odor}%`], ['thermometer', 'amber', 'Температура', `${selected.temp}°C`], ['drop', 'blue', 'Влажность', `${selected.wet}%`], ['wind', 'green', 'Воздух', `${selected.air}%`]];
  return `<section class="card habitat" aria-label="Куча в разрезе"><div class="cross-section ${swarm ? 'swarming' : ''}">
    <div class="cutaway-camera"><img src="${cutawayImage}" alt="Разрез навозной кучи с тремя слоями" fetchpriority="high">
    <span class="mound-motion" aria-hidden="true">${layers.map(() => `<i class="mound-slice"><img src="${cutawayImage}" alt=""></i>`).join('')}</span>
    ${layers.map(() => '<div class="cutaway-band" aria-hidden="true"><div class="terrain"></div><div class="deposit"></div><div class="creatures"></div><div class="scene-effect"></div></div>').join('')}</div>
    <span class="scene-label">${icon('layers', 14)} КУЧА В РАЗРЕЗЕ</span>
    ${swarm ? `<span class="swarm-label">${icon('fly', 16)} РОЙ МУХ</span>` : ''}
    <div class="layer-buttons" role="group" aria-label="Слои ямы">${layers.map((area, index) => `<button class="layer-button ${area.tone}" aria-pressed="${index === layer}" data-layer="${index}" aria-label="${area.name}"><i></i><span>${area.short}</span>${sceneChanges.has(index) && index !== layer ? '<b class="layer-change" title="Есть изменения"></b>' : ''}</button>`).join('')}</div>
    <span class="slide-notice" role="status"></span><span class="scene-trace"></span>
    <div class="scene-bottom"><span><i class="pulse"></i>${layers[layer].material}</span><span>Гниёт <b data-mass>${grams(view.terrain[layer].mass)} г</b></span></div>
    </div><dl class="stats">${stats.map(([symbol, tone, label, value]) => `<div><span class="mini-icon ${tone}">${icon(symbol, 20)}</span><div><dt>${label}</dt><dd>${value}</dd></div></div>`).join('')}</dl>
    <div class="residents"><span class="mini-icon ${resident?.tone ?? 'neutral'}">${icon(resident?.icon ?? 'beetle', 18)}</span><div><small>КТО КОПОШИТСЯ</small><strong>${resident?.name ?? (swarm ? 'Рой мух' : layer === 0 && selected.odor > 20 ? 'Залётные мухи' : 'Пока никого')}</strong></div></div>${view.terrain[layer].work?'<div class="feast" data-feast></div>':''}${tickReportMarkup()}${relayCard()}</section>`;
}

function controls() {
  const choices = [['feed', 'dung', 'amber', 'Кинуть гавна', 'Три лепёхи на один склон могут вызвать обвал'], ...Object.entries(tools).map(([key, data]) => [key, ...data])];
  const target = cultures[view.target];
  const text = view.ready ? 'Добыча готова. Поймай её в банку и начни новый цикл.'
    : view.pending ? `Подбросов в очереди · ${view.pending}. При разложении куча осядет.`
    : 'Выбирай слой и действуй сколько хочешь. Условия для добычи проверяются при разложении.';
  return `<section class="card controls"><div class="panel-heading"><span class="mini-icon amber">${icon('plus', 19)}</span><h2>Действия</h2></div>
    <p class="action-guide">${text}</p>
    ${view.ready ? '<button class="button primary full" data-command="harvest">Поймать в банку</button>' : `<button class="goal-link" data-layer="${target.layer}" data-jump>${target.name} · ${layers[target.layer].short} · ${Math.min(GOAL,view.goal.total)}/${GOAL}<small>${target.condition} Органика от 10%.${view.demo ? '' : ' Нужны двое.'}</small></button>`}
    <div class="biomass"><span>Из подбросов <b data-mass>${grams(view.terrain[layer].mass)} г</b></span><span>Перегной банды <b>${view.humus} г</b></span>
    <small>${view.layers[layer].brood ? 'Опарыши ускоряют распад ×2 · осталось тактов ' + view.layers[layer].brood : 'Здесь вес подбросов без основы кучи. Половина осевшей массы идёт в перегной.'}</small></div>
    <div class="selected-layer ${layers[layer].tone}"><i></i><span>${layers[layer].name}</span><small>Органика ${view.layers[layer].food}%<br>Активность ${view.layers[layer].life}%</small></div>
    ${view.demo ? `<div class="demo-time"><button class="button secondary full" data-command="advance">${icon('clock', 17)} Промотать 2 игровых часа</button><small>В демо можно ускорить разложение и посмотреть, что изменилось.</small></div>` : `<div class="cycle-clock">${icon('clock', 17)}<span>До разложения<strong data-next="tick"></strong></span></div>`}
    <div class="action-list">${choices.map(([key, emblem, tone, title, desc]) => `<button class="action ${key === 'feed' ? 'featured' : ''}" data-action="${key}">
      <span class="mini-icon ${tone}">${icon(emblem, 21)}</span><span><strong>${title}</strong><small>${desc}</small></span>${icon('chevron', 16)}</button>`).join('')}</div>
</section>`;
}

function pitPage() {
  const report = returnReport ? `<aside class="return-report card"><span class="mini-icon green">${icon('clock', 17)}</span><div><strong>Пока ты где-то шлялся</strong><p>${escape(returnReport)}</p></div><button class="close" data-dismiss-report aria-label="Скрыть отчёт">${icon('close', 17)}</button></aside>` : '';
  return `${report}<div class="pit-grid">${scene()}${controls()}${journal()}${mission()}</div>`;
}

function groupPage() {
  return `<div class="secondary-grid"><section class="card interior"><div class="panel-heading"><span class="mini-icon green">${icon('group', 19)}</span><h2>Участники</h2><span class="tag">${view.members.length}</span></div>
    <ul class="people">${view.members.map((member) => `<li><span class="person-avatar">${escape(member.name[0] ?? 'С')}</span><strong>${escape(member.name)}</strong>${member.me ? `<small>Твой вклад · ${view.me.total}</small>` : member.sample ? '<small>Демонстрационный игрок</small>' : ''}</li>`).join('')}</ul>
    ${relayCard()}<div class="interior-body group-actions">${view.demo ? `<button class="button primary" data-dialog="create">${icon('plus', 17)} Создать общую яму</button>` : `<button class="button primary" data-dialog="invite">${icon('share', 17)} Пригласить друзей</button>`}
    <button class="button secondary" data-dialog="join">Войти по коду</button>${view.demo ? '' : '<button class="text-button" data-command="demo">Открыть пробную яму</button>'}</div></section>
    <section class="card interior"><div class="panel-heading"><span class="mini-icon amber">${icon('flag', 19)}</span><h2>Кого ловим дальше</h2></div>
    <div class="interior-body"><p>Банда решает, что ловить в следующем цикле. Голос можно поменять, пока добычу не сунули в банку. При равенстве голосов цели идут по кругу.</p><div class="action-list">${targets.map((key) => {
    const item = cultures[key];
    return `<button class="action choice" aria-pressed="${view.myVote === key}" data-choice="${key}"><span class="mini-icon ${item.tone}">${icon(item.icon)}</span><span><strong>${item.name}</strong><small>${item.condition}</small></span><span class="vote-count">${view.votes[key]} ${view.myVote === key ? icon('check', 13) : ''}</span></button>`;
  }).join('')}</div></div></section>${mission()}${journal()}</div>`;
}

function catalogPage() {
  const listed = Object.entries(cultures).filter(([key, item]) => !item.legacy || view.collection[key]);
  return `<section class="card interior"><div class="panel-heading"><span class="mini-icon green">${icon('jar', 19)}</span><h2>Добыча банды</h2><span class="tag">${listed.filter(([key]) => view.collection[key]).length} / ${listed.length}</span></div>
    <div class="catalog">${listed.map(([key, item]) => `<article class="specimen ${item.tone}"><span class="specimen-icon">${icon(item.icon, 46)}</span><span class="tag">${view.collection[key] ? `В БАНКЕ · ${view.collection[key]}` : 'ЕЩЁ В КУЧЕ'}</span><h3>${item.name}</h3><p>${view.collection[key] ? item.text : item.condition}</p></article>`).join('')}</div></section>`;
}

function disasterPanel() {
  const d=view.disaster;
  if(!d && page!=='group') return '';
  if(!d) return `<section class="card interior mode">
    <h2>Навозная катастрофа</h2>
    <p>${view.rescueResult??'В яме спокойно.'} При обвале, влажности от 93% или вони от 85% после разложения начнётся спасение.</p>
    ${view.demo?`<p>Тренировка · ${layers[layer].name}. Вызови беду и закрой три задачи.</p>
    <div class="moves">${Object.entries(incidents).map(([k,v])=>`<button class="button secondary" data-drill="${k}">${icon(v.icon,18)} ${v.name}</button>`).join('')}</div>`:'<p>Потребуются минимум два спасателя. На всё три такта по два часа.</p>'}
    </section>`;
  const event=incidents[d.kind];
  return `<section class="card interior mode crisis">
    <h2>${icon(event.icon,21)} ${event.name} · ${layers[d.layer].name} · ${d.helpers.filter(Boolean).length}/3</h2>
    <p>Осталось тактов до провала — ${d.end-view.tick}. За спасение +150 г и знак в банки. При провале −25 активности и −10 органики.</p>
    <div class="moves">${event.tasks.map((label,i)=>`<button class="button ${d.helpers[i]?'secondary':'primary'}" data-task="${i}" ${!d.allowed||d.helpers[i]?'disabled':''}>${d.helpers[i]?'✓ '+escape(d.helpers[i])+' · ':''}${label}</button>`).join('')}</div>
    ${!view.demo?`<p>${d.allowed?'Спасайте вдвоём или всей бандой.':'Последнюю задачу должен закрыть напарник.'} <button class="text-button" data-dialog="invite">Позвать своих</button></p>`:''}
    </section>`;
}

function portrait(b) {
  return `<svg class="portrait" viewBox="-58 -55 116 110" style="color:${b.color}" aria-hidden="true">
    <defs><radialGradient id="shell${b.id}" cx=".37" cy=".29" r=".72"><stop stop-color="#fff5bb"/><stop offset=".23" stop-color="currentColor"/><stop offset="1" stop-color="#100f09"/></radialGradient></defs>
    ${[1,-1].map(x=>`<g transform="scale(${x} 1)" stroke-linejoin="round" fill="none" stroke="#97815a" stroke-width="3">
    <path d="M8 -24L26 -36L30 -50M14 -10L33 -24L48 -16M15 5L38 0L45 14M12 19L32 27L33 44L42 48M5 -31L10 -44L18 -48"/></g>`).join('')}
    <g fill="url(#shell${b.id})" stroke="#131409" stroke-width="2">
    <ellipse cy="-30" rx="12" ry="10"/><ellipse cy="10" rx="24" ry="31"/><path d="M0 -16V40"/><ellipse cy="-16" rx="21" ry="13"/></g></svg>`;
}

function labPage() {
  const e=view.egg, first=view.colony.find(b=>b.id===e?.first);
  const step=e?.second?'Кладка зреет':e?'Выберите навык':'Выберите панцирь';
  return `<section class="card interior mode">
    <div class="eyebrow">СЕЛЕКЦИЯ · ${view.humus} Г ПЕРЕГНОЯ</div>
    <h2>${step}</h2>
    <p>${e?.second?first.name+' × '+view.colony.find(b=>b.id===e.second).name+'. Новый вожак вылупится при следующем разложении.':e?escape(e.owner)+' выбрал жука «'+first.name+'». '+(e.canPair?'Теперь выбери другого жука для передачи навыка.':'Второго родителя выбирает напарник.'):'Первый жук передаёт цвет, второй — навык. '+(view.demo?'В демо обоих выбираешь ты.':'Каждого выбирает отдельный игрок.')+' '+(view.breedCost?'Цена кладки — 60 г.':'Первая кладка бесплатно.')}</p>
    <p>Шанс удвоить силу навыка — 20%. После четырёх обычных кладок мутант гарантирован. Работает навык вожака.</p>
    ${e?.second && view.demo?'<button class="button primary" data-command="advance">Вылупить · +2 часа</button>':''}
    ${e?.mine&&!e.second?'<button class="button secondary" data-bug="cancelBreed" data-id="'+e.first+'">Отменить выбор</button>':''}
    ${e&&!e.canPair&&!e.second?'<button class="button primary" data-dialog="invite">Позвать напарника</button>':''}
    </section><div class="brood">${[...view.colony].reverse().map(b=>`<article class="card interior mode specimen-bug ${b.rare?'rare':''}">
    ${portrait(b)}<div class="eyebrow">${view.leader===b.id?'ВОЖАК · ':''}${b.rare?'МУТАНТ ×2 · ':''}№${b.id} · ${b.generation?'РОДИТЕЛИ '+b.parents.join(' × '):'ОСНОВАТЕЛЬ'}</div>
    <h2>${b.name}</h2><p>${traits[b.skill][1].replace(/\d+/,n=>n*(b.rare?2:1))}</p>
    <div class="moves"><button class="button primary" data-bug="breed" data-id="${b.id}" ${e?.second||e?.first===b.id||e&&!e.canPair||view.humus<view.breedCost?'disabled':''}>${e?.first===b.id?'✓ Панцирь':e?'Передать навык':'Передать цвет'}</button>
    ${view.leader!==b.id?`<button class="button secondary" data-bug="equip" data-id="${b.id}">В вожаки</button>`:''}</div></article>`).join('')}</div>`;
}

function warPage() {
  const w=view.war;
  const turn=t=>t.move?tactics[t.move][0]+' +'+t.points:'Пропуск';
  const rules=`<section class="card interior mode"><h2>Как обосрать соперника</h2>
    <p>Три раунда по два часа. Первый ход от каждой банды решает за всех. Ходы раскрываются вместе. Пропуск даёт ноль.</p>
    <p>Налёт срывает заготовку и заражает кучу на следующий раунд. Паразиты съедят одно очко, если не объявить карантин.</p>
    <p>Победа приносит кубок и 200 г перегноя. Ничья — 50 г каждой куче. Бонус налётчика фиксируется при входе в бой.</p></section>`;
  const choices=`<div class="orders">${Object.entries(tactics).map(([k,[name,symbol,detail]])=>`<button class="button secondary" data-war="play" data-tactic="${k}" ${!w?.rival||w.pending||w.result?'disabled':''}>${icon(symbol,24)}<span>${name}<small>${detail}</small></span></button>`).join('')}</div>`;
  const deadline=w?new Date(w.deadline).toLocaleTimeString('ru',{hour:'2-digit',minute:'2-digit'}):'';
  let content;
  if(!w) content=`<h2>${view.demo?'Сточная гвардия':'Вызвать другую банду'}</h2>
    <p>${view.demo?'Тренировка с ботом. Для войны между чатами создай общую кучу во вкладке «Банда».':'Передай сопернику только код боя. Ссылку на свою кучу оставь для банды.'}</p>
    <button class="button primary" data-war="host">${view.demo?'Начать тренировку':'Создать вызов'}</button>
    ${view.demo?'':`<form class="moves" data-form="battle"><input name="value" maxlength="8" minlength="8" required placeholder="Код соперника" aria-label="Код соперника"><button class="button secondary">Принять вызов</button></form>`}`;
  else if(!w.rival) content=`<h2>Код боя до ${deadline}</h2><div class="score">${w.code}</div><p>Отправь его другой банде. Пусть введут код в «Войнах» своей общей кучи.</p><button class="button secondary" data-war="cancel">Отозвать вызов</button>`;
  else content=`<h2>${escape(view.name)} × ${escape(w.rival)}</h2><div class="score">${w.score} — ${w.enemy}</div>
    <h2>${w.result??'Раунд '+(w.history.length+1)+' из 3 · до '+deadline}</h2>
    ${w.history.map(([a,b],i)=>`<p>${i+1}. ${turn(a)} / ${turn(b)}</p>`).join('')}
    ${w.result?'<button class="button primary" data-war="close">Завершить бой</button>':`<p>${w.pending==='hidden'?'Банда уже сходила. Ждём противника.':w.pending?'Выбрано «'+tactics[w.pending][0]+'». Ждём противника.':w.ready?'Соперник сходил. Твой ход!':'Выбери тайный ход.'} ${w.scout?'Бонус налёта +'+w.scout:''}</p>
    ${w.infested?'<p class="danger">Пиздец, паразиты! Карантин спасёт очко.</p>':''}`}`;
  return `<div class="secondary-grid"><section class="card interior mode battle"><div class="eyebrow">ВОЙНЫ КУЧ · КУБКОВ ${view.collection.cup??0}</div>${content}</section><div>${rules}${choices}</div></div>`;
}


function render() {
  if (!view) return;
  const battleInput=main.querySelector('[data-form=battle] input');
  const editing=battleInput && document.activeElement===battleInput;
  const camera = main.querySelector('.cutaway-camera');
  nav.innerHTML = tabs.map(([key, emblem, label]) => `<button data-page="${key}" ${page === key ? 'aria-current="page"' : ''}>${icon(emblem, 18)}<span>${label}</span></button>`).join('');
  profile.hidden = false;
  profile.setAttribute('aria-label', `${view.me.name} · Банда`);
  profile.innerHTML = `<span class="person-avatar">${escape(view.me.name[0] ?? 'С')}</span><span>${escape(view.me.name)}<small>ГАВНОВЕД</small></span>`;
  const title = page === 'pit' ? view.name : tabs.find(t=>t[0]===page)[2];
  const subtitle = page === 'pit' ? `${membersLabel(view.members.length)}<i></i>Симулятар гавна` : escape(view.name);
  const eyebrow = view.demo ? 'ПРОБНАЯ КУЧА' : 'ОБЩАЯ КУЧА';
  const cta = view.demo ? 'Новая куча' : 'Пригласить друзей';
  main.innerHTML = `<div class="intro"><div><div class="eyebrow"><i></i>${eyebrow}</div><h1>${escape(title)}</h1><div class="subtitle">${subtitle}</div></div>
    ${page === 'pit' ? `<button class="button secondary intro-button" data-dialog="${view.demo ? 'create' : 'invite'}">${icon(view.demo ? 'plus' : 'share', 17)} ${cta}</button>` : ''}</div>
    ${page === 'pit' ? disasterPanel()+(view.war?.infested?'<button class="button secondary mode danger" data-page="war">Паразиты на куче! Перейти к бою</button>':'')+pitPage() : page === 'group' ? disasterPanel()+groupPage() : page==='lab'?labPage():page==='war'?warPage():catalogPage()}`;
  if (page === 'pit') {
    if (camera) main.querySelector('.cutaway-camera').replaceWith(camera);
    syncScene();
  }
  const nextInput=main.querySelector('[data-form=battle] input');
  if(battleInput && nextInput) {
    nextInput.value=battleInput.value;
    if(editing) nextInput.focus({preventScroll:true});
  }
  refreshTime();
  paintFeast();
}

function showPage(next) {
  page = next;
  render();
  window.scrollTo(0, 0);
}

async function request(command) {
  const headers = {};
  if (telegram?.initData) headers['X-Telegram-Init-Data'] = telegram.initData;
  const options = { headers };
  if (command) {
    headers['Content-Type'] = 'application/json';
    options.method = 'POST';
    options.body = JSON.stringify(command);
  }
  const response = await fetch('/game?view=gavno', options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

function trackVisit(next) {
  try {
    const key = `gavno-last-visit:${next.key}`;
    const last = JSON.parse(localStorage.getItem(key) ?? 'null');
    const returned = !view || currentPit !== next.key || (hiddenAt && Date.now() - hiddenAt >= 60000);
    if (returned && last && (next.tick > last.tick || next.log[0]?.id > last.event)) {
      const event = next.log.find((entry) => entry.id > last.event);
      returnReport = event ? event.title : 'Прошло разложение. Проверь, как изменилась вонь в слоях.';
    }
    if (!document.hidden) {
      localStorage.setItem(key, JSON.stringify({ tick: next.tick, event: next.log[0]?.id ?? 0 }));
      hiddenAt = null;
    }
  } catch { /* A browser with storage disabled can still play. */ }
}

async function update(command, { quiet = false, goToPit = false } = {}) {
  if (busy) return;
  busy = true;
  document.body.setAttribute('aria-busy', 'true');
  try {
    const result = await request(command && { ...command, world: currentPit });
    const { now, ...next } = result.view;
    const { now: previousNow, ...previous } = view ?? {};
    const changed = JSON.stringify(next) !== JSON.stringify(previous);
    const lastEventId = previous.log?.[0]?.id ?? 0;
    const events = next.log.filter((event) => event.id > lastEventId);
    if (currentPit !== result.view.key) {
      returnReport = null;
      tickReport = null;
      sceneChanges.clear();
      buried.clear();
    } else {
      for (const event of events.slice().reverse()) {
        if (!event.visual) continue;
        const { layer: index, kind, spot, scrap } = event.visual;
        sceneChanges.set(index, { kind, spot, scrap, id: String(event.id), label: event.title, at: performance.now() });
      }
      if (command && !quiet && !clockCommands.includes(command.type)) tickReport = null;
      if (command?.type === 'feed') buried.set(command.layer, next.tick + 1);
      if (['feed', ...Object.keys(tools)].includes(command?.type)) {
        sceneChanges.set(command.layer, { kind: command.type, scrap: command.scrap, spot:command.spot, id: `self-${next.log[0]?.id}`, label: changeNames[command.type] ?? tools[command.type][2], at: performance.now() });
      }
      if (clockCommands.includes(command?.type)) {
        tickReport = reportTick(previous, next, command.type, events);
        for (const [index, ground] of next.layers.entries()) {
          if (events.some((event) => event.visual?.layer === index)) continue;
          if (JSON.stringify(ground) !== JSON.stringify(previous.layers[index])) {
            sceneChanges.set(index, { kind: 'settle', id: `tick-${next.tick}`, label: 'Слой осел при разложении', at: performance.now() });
          }
        }
      }
    }
    trackVisit(result.view);
    view = result.view;
    currentPit = view.key;
    fetchedAt = Date.now();
    if (command && !quiet) {
      dialog.close();
      telegram?.HapticFeedback?.notificationOccurred('success');
    }
    if (goToPit) showPage('pit');
    else if (changed) render();
    else refreshTime();
    if (clockCommands.includes(command?.type)) {
      main.querySelector('.cross-section')?.scrollIntoView({ block: 'start' });
    } else if (['feed', ...Object.keys(tools)].includes(command?.type)) {
      main.querySelector('.cross-section')?.scrollIntoView({ block: 'nearest' });
    }
    if (!quiet && result.notice) {
      const noticed = command?.type === 'advance' ? (events.find((event) => event.icon === 'fly') ?? events[0]) : null;
      hint(events.find(e=>e.title.startsWith('Вылупился'))?.title ?? noticed?.title ?? result.notice);
    }
    return true;
  } catch (error) {
    if (!view) {
      const label = escape(error.message);
      main.innerHTML = `<p class="loading">${label} <button class="text-button" data-command="retry">Повторить</button></p>`;
      initialError = command;
    } else if (!quiet && dialog.open) {
      dialog.querySelector('.form-error').textContent = error.message;
    } else if (!quiet) hint(error.message);
    return false;
  } finally {
    busy = false;
    document.body.setAttribute('aria-busy', 'false');
  }
}

function popup(title, content) {
  dialog.innerHTML = `<div class="modal-heading"><h2 id="modal-title">${title}</h2><button class="close" data-close aria-label="Закрыть">${icon('close')}</button></div>${content}<p class="form-error" role="alert"></p>`;
  dialog.setAttribute('aria-labelledby', 'modal-title');
  if (!dialog.open) dialog.showModal();
}

function openAction(type,relay=false) {
  action = type;
  const title = relay ? 'Открытый подброс для банды' : type === 'feed' ? 'Чем срать изволите?' : tools[type][2];
  const detail = tools[type]?.[3] + (type === 'transfer' ? ' → ' + layers[(layer + 1) % 3].name : '');
  popup(title, `<div class="modal-body"><p class="modal-context">${layers[layer].name}</p>
  <form data-form="action">${type === 'feed' ? `<div class="action-list modal-items">${Object.entries(scraps).filter(([key, item]) => !item.legacy && (!relay || key!=='leaves')).map(([key, item]) => `<label class="action choice"><input type="radio" name="scrap" value="${key}" ${key === scrap ? 'checked' : ''}><span class="mini-icon ${key === 'leaves' ? 'green' : 'amber'}">${icon(item.icon)}</span><span><strong>${item.name} · ${portionGrams[key]} г</strong><small>${item.note}</small></span></label>`).join('')}</div>
  <p class="slope-hint">Поверни кучу нужным боком перед броском. Мокрый склон обвалится быстрее.</p><div class="aim"><label><input type="radio" name="aim" value="slope" checked> Ближний склон</label><label><input type="radio" name="aim" value="top"> Вершина</label></div>
  ${relay?'<p class="slope-hint">Участники увидят твоё имя и место броска.</p>':`<label class="secret-toggle">${icon('secret', 18)}<span><strong>Насрать анонимно</strong><small>Остальные позже выяснят, что и куда прилетело. Твоё имя останется в тайне.</small></span><input type="checkbox" name="secret" checked></label>`}` : `<p>${detail}</p>`}
  <button class="button primary full" type="submit">${type === 'feed' ? 'Хуяк в кучу!' : title}</button></form></div>`);
}

function groupDialog(type) {
  if (type === 'invite') {
    const link = view.telegramLink;
    popup('Пригласить друзей', `<div class="modal-body"><p>По ссылке или коду друг попадёт в эту же яму.</p><label class="field">Код ямы<input value="${view.invite}" readonly></label>
      <button class="button primary full" data-copy="${escape(link)}">${icon('share', 17)} Скопировать ссылку</button>${view.telegramLink ? `<button class="button secondary full" data-share="${escape(link)}">Поделиться в Telegram</button>` : ''}</div>`);
    return;
  }
  const creating = type === 'create';
  popup(creating ? 'Создать общую яму' : 'Войти в общую яму', `<div class="modal-body"><p>${creating ? 'Дай яме имя. Друзья смогут зайти по ссылке или коду.' : 'Введи код, которым поделились друзья.'}</p>
    <form data-form="${type}"><label class="field">${creating ? 'Название' : 'Код ямы'}<input name="value" required ${creating ? 'maxlength="36" placeholder="Например, Тихий перегной"' : 'maxlength="10" minlength="10" pattern="[0-9A-Fa-f]{10}" placeholder="Например, A1B2C3D4E5"'}></label><button class="button primary full" type="submit">${creating ? 'Создать яму' : 'Войти в яму'}</button></form></div>`);
}

document.addEventListener('click', async (event) => {
  const button = event.target.closest('button');
  if (!button) return;
  const { page: next, layer: index, action: selected, command, dialog: modal, close, copy, share, choice, dismissReport } = button.dataset;
  const {drill,task,bug,id,war,tactic}=button.dataset;
  if(drill) return update({type:'drill',kind:drill,layer},{goToPit:true});
  if(task!==undefined && view.disaster) {
    layer=view.disaster.layer;
    return update({type:'rescue',id:view.disaster.id,task:Number(task)},{goToPit:true});
  }
  if(bug) {
    if(await update({type:bug,id:Number(id),first:view.egg?.first})) window.scrollTo(0,0);
    return;
  }
  if(war) return update({type:'war',move:war,tactic,code:view.war?.code,round:(view.war?.history.length??0)+1});
  const move=button.dataset.relay;
  if(move==='start') {
    if(page!=='pit') showPage('pit');
    if(scrap==='leaves') scrap='cow';
    openAction('feed',true);
  } else if(move && view.relay) {
    layer=view.relay.layer;
    const ok=await update({type:'relay',id:view.relay.id,move},{goToPit:page!=='pit'});
    if(ok) main.querySelector('.relay')?.scrollIntoView({block:'nearest'});
  } else if (next && view) showPage(next);
  else if (index !== undefined) {
    layer = Number(index);
    render();
    main.querySelector(`[data-layer="${layer}"]`).focus({ preventScroll: true });
    if (button.hasAttribute('data-jump')) main.querySelector('.cross-section')?.scrollIntoView({ block: 'nearest' });
    telegram?.HapticFeedback?.selectionChanged();
  } else if (selected) openAction(selected);
  else if (modal) groupDialog(modal);
  else if (close !== undefined) dialog.close();
  else if (dismissReport !== undefined) {
    returnReport = null;
    render();
  }
  else if (choice) await update({ type: 'vote', choice });
  else if (command === 'retry') await update(initialError);
  else if (command) await update({ type: command }, { goToPit: command === 'demo' });
  else if (copy) {
    try {
      await navigator.clipboard.writeText(copy);
      hint('Ссылка скопирована');
    } catch {
      const field = dialog.querySelector('input');
      field.value = copy;
      field.select();
      hint('Скопируй выделенную ссылку');
    }
  } else if (share) {
    const url = `https://t.me/share/url?url=${encodeURIComponent(share)}&text=${encodeURIComponent(`Айда срать в «${view.name}»`)}`;
    if (telegram) telegram.openTelegramLink(url);
    else window.open(url, '_blank', 'noopener');
  }
});

document.addEventListener('submit', async (event) => {
  const type = event.target.dataset.form;
  if (!type) return;
  event.preventDefault();
  const fields = new FormData(event.target);
  if(type==='battle') return update({type:'war',move:'join',code:fields.get('value')});
  if (type === 'action') {
    scrap = fields.get('scrap') ?? scrap;
    const spot = fields.get('aim') === 'top' ? SUMMIT : (heap?.aim() ?? 0);
    await update({ type: action, layer, scrap, spot, secret: fields.has('secret') });
  } else {
    const key = type === 'create' ? 'name' : 'invite';
    await update({ type, [key]: fields.get('value') }, { goToPit: true });
  }
});

dialog.addEventListener('click', (event) => { if (event.target === dialog) dialog.close(); });

telegram?.ready();
telegram?.expand();
telegram?.setHeaderColor?.('#151610');
telegram?.setBackgroundColor?.('#151610');
await update({ type: 'launch' }, { quiet: true });
heapReady.then(result => {
  heap = result;
  if (heap && view && page === 'pit') syncScene();
});
const poll = () => { if (view && !document.hidden) update({ type: 'open' }, { quiet: true }); };
setInterval(poll, 4000);
setInterval(() => { if (view) refreshTime(); }, 15000);
document.addEventListener('visibilitychange', () => {
  if (document.hidden) hiddenAt = Date.now();
  else poll();
});
telegram?.onEvent?.('activated', poll);
