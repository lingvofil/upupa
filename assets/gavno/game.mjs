import { cultures, feeding, FEAST_MS, BEETLE_START, ROLL_MS, HAUL_MS, SUMMIT, FOOT, BAIT_MS, portionGrams, grams, flyCount, GOAL, insects, layers, scraps, SWARM_AT, targets, TICK_MS, tools } from './public/catalog.mjs';

const clamp = (value, low, high) => Math.min(high, Math.max(low, Math.round(value)));

import { GameError, record } from './events.mjs';
import { communityAction, communityTick, communityView } from './community.mjs';
export { GameError, record };

export function newWorld(name, demo, now) {
  const world = {
    name, demo, tick: 0, lastTick: now, serial: 0, cycle: 1, target: 'beetles',
    layers: [
      { temp: 36, wet: 52, air: 72, food: 43, life: 22, odor: layers[0].odor },
      { temp: 42, wet: 64, air: 55, food: 56, life: 48, odor: layers[1].odor },
      { temp: 28, wet: 81, air: 32, food: 32, life: 33, odor: layers[2].odor },
    ],
    members: {}, pending: [], contributions: {}, votes: {}, collection: {}, log: [], ready: false,
  };
  record(world, { icon: 'dung', title: 'Заложили первую кучу дерьма', detail: 'Под верхней коркой уже кто-то шевелится.', at: now });
  if (demo) {
    for (const [id, label] of [['seed-anya', 'Аня'], ['seed-boris', 'Боря']]) {
      addMember(world, { id, name: label });
      world.contributions[id] = 1;
    }
    record(world, { icon: 'beetle', title: 'Аня заметила навозника', detail: 'Жук нырнул в рыхлый слой вместе с шариком дерьма.', at: now });
    record(world, { icon: 'secret', title: 'Кто-то насрал инкогнито', detail: 'Кто — хрен его знает. Что — узнаем при разложении.', at: now });
    world.pending.push({ layer: 2, scrap: 'cow', revealAt: 1 });
  }
  return world;
}

export function addMember(world, player) {
  world.members[player.id] ??= { name: player.name, total: 0 };
  world.members[player.id].name = player.name;
}

function limits(layer) {
  layer.temp = clamp(layer.temp, 14, 75);
  for (const key of ['wet', 'air', 'food', 'life', 'odor']) layer[key] = clamp(layer[key], 0, 100);
}

function favorable(layer, target) {
  const { temp, wet, air, odor } = layer;
  switch (target) {
    case 'beetles': return temp >= 24 && temp <= 45 && wet >= 42 && wet <= 69 && air >= 48 && odor <= 54;
    case 'larvae': return temp >= 40 && temp <= 64 && wet >= 60 && air >= 18 && odor >= 52;
    case 'drainFlies': return temp >= 20 && temp <= 44 && wet >= 66 && air <= 54 && odor >= 35 && odor <= 78;
    case 'gas': return wet >= 68 && air <= 44 && odor >= 85;
    default: return false;
  }
}

function insectAt(index, layer) {
  if (layer.food < 10) return null;
  return insects.find((key) => cultures[key].layer === index && favorable(layer, key)) ?? null;
}

function recordInsects(world, index, previous, now) {
  const current = insectAt(index, world.layers[index]);
  if (current && current !== previous) {
    const { icon, sighting, text } = cultures[current];
    record(world, { icon, title: sighting, detail: text, at: now, visual: { layer: index, kind: 'hatch' } });
  }
}

function recordSwarm(world, index, before, now) {
  const odor = world.layers[index].odor;
  if ((before >= SWARM_AT) === (odor >= SWARM_AT)) return;
  const name = layers[index].name;
  const detail = odor >= SWARM_AT ? `${name} завонял так, что запах собрал целый рой.` : `${name} выветрился. Мухи разлетелись.`;
  record(world, { icon: 'fly', title: odor >= SWARM_AT ? 'Налетели мухи' : 'Рой разлетелся', detail, at: now, visual: { layer: index, kind: 'swarm' } });
}

function progress(world) {
  const contributions = Object.values(world.contributions);
  return { total: contributions.reduce((sum, value) => sum + value, 0), people: contributions.length };
}

function checkGrowth(world) {
  const culture = cultures[world.target];
  const { total, people } = progress(world);
  const layer = world.layers[culture.layer];
  if (world.ready || total < GOAL || (!world.demo && people < 2) || !favorable(layer, world.target) || layer.food < 10) return;
  world.ready = true;
  record(world, { icon: culture.icon, title: `Созрела находка · ${culture.name}`, detail: 'Её можно забрать в общую коллекцию.' });
}

const emptyMass = () => Array(FOOT + SUMMIT).fill(0);
const amount = item => portionGrams[item.scrap] ?? 300;

// The summit drains into the least loaded slope. A bank is supported by
// its neighbours, but water reduces cohesion. All transfers use whole grams.
function slide(mass, spot, wet, portion) {
  const peak = mass[spot];
  const summit = spot === SUMMIT;
  const left = (spot + SUMMIT - 1) % SUMMIT;
  const right = (spot + 1) % SUMMIT;
  const support = summit ? 0 : (mass[left] + mass[right]) / 2;
  const excess = Math.max(0, peak - support);
  const limit = 2650 - wet * 12;
  const collapse = !summit && excess >= limit;
  const creep = Math.min(peak, portion) * (.13 + wet * .002 + Math.min(.13, excess / 16000));
  const moved = Math.floor(collapse ? excess * .72 : creep);
  let route = spot;
  const transfers = [];
  function send(to, weight) {
    if (!weight) return;
    mass[spot] -= weight;
    mass[to] += weight;
    transfers.push([to, weight]);
  }
  if (summit) {
    const slopes = mass.slice(0, SUMMIT);
    route = slopes.indexOf(Math.min(...slopes));
    send(route, moved);
  } else {
    const flank = collapse ? Math.floor(moved * .2) : 0;
    send(left, flank);
    send(right, flank);
    send(FOOT + spot, moved - flank * 2);
  }
  return { spot, route, moved, collapse, transfers };
}

function deposit(mass, item) {
  const spot = item.spot ?? 0;
  mass[spot] += amount(item);
  return slide(mass, spot, item.wet ?? 50, amount(item));
}

// Replay slides at full landing weight before taking bites. A later
// avalanche may have moved some of the food into the outer ring.
function removeFood(mass, spot, weight) {
  const order=[spot, ...(spot===SUMMIT?[]:[FOOT+spot]), ...mass.keys()];
  for(const k of order) {
    const bite=Math.min(mass[k],weight);
    mass[k]-=bite;
    weight-=bite;
    if(!weight) break;
  }
}

// Compute the private preview with the same solver used at reveal. Neither
// a hidden load nor its secondary effects can expose the throw to others.
function terrain(world, player, now) {
  const shape = world.layers.map(layer => ({
    mass: Object.assign(emptyMass(), layer.mass), resting: Object.assign(emptyMass(), layer.mass),
    last: layer.deposit, spot: layer.spot ?? 0,
  }));
  for (const item of world.pending) {
    if (item.owner !== player.id && !item.open) continue;
    const patch = shape[item.layer];
    const lunch = feeding(item.scrap, now - (item.at ?? now));
    patch.mass[item.spot ?? 0] += amount(item) - lunch.total;
    patch.flow = { ...deposit(patch.resting, item), at: item.at, id: item.id };
    patch.bites ??= emptyMass();
    patch.bites[item.spot ?? 0] += lunch.total;
    patch.work = item.at != null && item.scrap !== 'leaves' ? {at:item.at, ...lunch} : null;
    patch.last = item.scrap;
    patch.spot = item.spot ?? 0;
  }
  for(const patch of shape) {
    patch.bites?.forEach((weight,k)=>{if(weight) removeFood(patch.resting,k,weight);});
    delete patch.bites;
  }
  return shape;
}

function freshFood(world, player, index, now) {
  const item = world.pending.findLast(item => item.layer === index && (item.open || item.owner === player.id)
    && now - item.at < BAIT_MS && item.scrap !== 'leaves');
  return item && (item.swats ?? 0) < 6 ? item : null;
}

function digest(world, layer) {
  const healthy = layer.temp >= 28 && layer.temp <= 55 && layer.wet >= 40 && layer.wet <= 80 && layer.air >= 30;
  const rate = (healthy ? .18 : .09) * (layer.brood ? 2 : 1);
  let lost = layer.eaten + layer.carried;
  layer.mass = (layer.mass ?? emptyMass()).map(value => {
    const delta = Math.ceil(value * rate);
    lost += delta;
    return value - delta;
  });
  layer.brood = Math.max(0, (layer.brood ?? 0) - 1);
  layer.loss = lost;
  world.humus = (world.humus ?? 0) + Math.floor(lost / 2);
}

function recordFall(world, index, fall, at) {
  record(world, { icon:'layers', title: layers[index].name + ' · Обвал!',
    detail: fall.moved + ' г съехало к подножию и на соседние склоны.',
    visual:{layer:index,kind:'collapse',spot:fall.spot}, at });
}

function applyTick(world, at = world.lastTick + TICK_MS) {
  world.tick++;
  world.lastTick = at;
  let landslide = -1;
  const previousOdor = world.layers.map((layer) => layer.odor);
  const previousInsects = world.layers.map((layer, index) => insectAt(index, layer));
  for (const [index, layer] of world.layers.entries()) {
    const ambient = [32, 33, 25][index];
    layer.temp += Math.sign(ambient - layer.temp) * Math.min(4, Math.abs(ambient - layer.temp));
    layer.wet += Math.sign(62 - layer.wet) * Math.min(3, Math.abs(62 - layer.wet));
    layer.air += Math.sign(50 - layer.air) * Math.min(3, Math.abs(50 - layer.air));
    layer.food -= 3;
    layer.odor -= layer.air >= 52 ? 6 : 3;
    const healthy = layer.temp <= 52 && layer.wet >= 44 && layer.wet <= 78 && layer.air >= 38;
    layer.life += healthy && layer.food >= 10 ? 6 : -5;
    limits(layer);
  }
  // Old banks keep creeping between throws, including while everyone is offline.
  for (const [index, layer] of world.layers.entries()) {
    if (!layer.mass) continue;
    layer.mass = Object.assign(emptyMass(), layer.mass);
    const start = layer.mass.slice(0, FOOT);
    for (const [spot, load] of start.entries()) {
      if (!load) continue;
      const fall = slide(layer.mass, spot, layer.wet, load * .32);
      if (fall.collapse) { landslide=index; recordFall(world, index, fall, at); }
    }
  }
  for (const layer of world.layers) {
    layer.eaten = 0;
    layer.carried = 0;
  }
  const revealed = world.pending.filter((item) => item.revealAt <= world.tick);
  world.pending = world.pending.filter((item) => item.revealAt > world.tick);
  for (const item of revealed) {
    const scrap = scraps[item.scrap];
    const layer = world.layers[item.layer];
    for (const key of ['temp', 'wet', 'air', 'food', 'odor']) layer[key] += scrap[key];
    limits(layer);
    layer.mass = Object.assign(emptyMass(), layer.mass);
    layer.spot = item.spot ?? 0;
    const fall = deposit(layer.mass, item);
    const lunch = feeding(item.scrap, item.at == null ? 0 : FEAST_MS);
    layer.bites ??= emptyMass();
    layer.bites[layer.spot]+=lunch.total;
    layer.eaten += lunch.eaten;
    layer.carried += lunch.carried;
    if (fall.collapse) { landslide=item.layer; recordFall(world, item.layer, fall, at); }
    layer.deposit = item.scrap;
    record(world, { icon: scrap.icon, title: `${layers[item.layer].name} · ${scrap.name.toLowerCase()}`, detail: scrap.text, visual: { layer: item.layer, kind: 'reveal' } });
  }
  for (const layer of world.layers) {
    layer.bites?.forEach((weight,k)=>{if(weight) removeFood(layer.mass,k,weight);});
    delete layer.bites;
    digest(world,layer);
  }
  for (const [index, odor] of previousOdor.entries()) {
    recordInsects(world, index, previousInsects[index], at);
    recordSwarm(world, index, odor, at);
  }
  communityTick(world,at,landslide);
  checkGrowth(world);
}

export function synchronize(world, now) {
  for (const [index, layer] of world.layers.entries()) layer.odor ??= layers[index].odor;
  if (world.target === 'mycelium' && !world.ready) world.target = 'beetles';
  for (const [id, vote] of Object.entries(world.votes)) {
    if (vote === 'mycelium') world.votes[id] = 'beetles';
  }
  const turns = Math.floor((now - world.lastTick) / TICK_MS);
  if (turns > 84) {
    const skipped = turns - 84;
    world.lastTick += skipped * TICK_MS;
    world.tick += skipped;
  }
  for (let index = 0; index < Math.min(turns, 84); index++) applyTick(world);
}

function voteCounts(world) {
  const counts = Object.fromEntries(targets.map((key) => [key, 0]));
  for (const vote of Object.values(world.votes)) counts[vote]++;
  return counts;
}

// A relay survives ticks and disconnects. Each handoff must change players.
// Only public feed can start one. No member identifiers leave the server.
function relayView(world, player) {
  const run = world.relay;
  if (!run) return null;
  const {id,layer,route} = run;
  const finish = route === 'caravan' ? BEETLE_START[1]+ROLL_MS+HAUL_MS : FEAST_MS;
  const readyAt = run.tick === world.tick ? run.at + finish : 0;
  const bonus = run.helper && player.id!==run.starter && player.id!==run.helper ? 50 : 0;
  return {id, layer, route, readyAt, bonus, starter:world.members[run.starter].name,
    helper: run.helper ? world.members[run.helper].name : null,
    canAct:world.demo || (run.helper ?? run.starter) !== player.id};
}

function relayAction(world, player, command, now) {
  const run=world.relay;
  if (!run || run.id!==command.id) throw new GameError('Эта эстафета уже завершена.',409);
  const step=relayView(world,player);
  if (!step.canAct) throw new GameError('Передай ход другому участнику.',409);
  if (!run.helper) {
    if (!['loosen','water'].includes(command.move)) throw new GameError('Выбери маршрут.');
    act(world,player,{type:command.move,layer:run.layer},now);
    run.helper=player.id;
    run.route=command.move==='water'?'nursery':'caravan';
    const title=player.name+' выбрал маршрут «'+cultures[run.route].name+'»';
    record(world,{icon:cultures[run.route].icon,title,detail:'Финиш принимает другой участник.',at:now});
    return title;
  }
  if (command.move!=='finish' || now<step.readyAt) throw new GameError('Дождись завершения работы насекомых.',409);
  const reward=(run.route==='caravan'?100:150)+step.bonus;
  world.humus=(world.humus??0)+reward;
  world.collection[run.route]=(world.collection[run.route]??0)+1;
  const title=cultures[run.route].name+' · +'+reward+' г перегноя';
  record(world,{icon:cultures[run.route].icon,title,detail:[step.starter,step.helper,player.name].join(' → '),at:now});
  delete world.relay;
  return title;
}

export function act(world, player, command, now) {
  const member = world.members[player.id];
  const { type } = command;
  if (['drill','rescue','breed','cancelBreed','equip'].includes(type)) {
    return communityAction(world,player,command,now);
  }
  if (type === 'relay') return relayAction(world,player,command,now);
  if (type === 'advance') {
    if (!world.demo) throw new GameError('Ускорение доступно в пробной яме.', 403);
    applyTick(world, now);
    return 'Два часа проёбано. Гавно зреет!';
  }
  if (type === 'vote') {
    if (!targets.includes(command.choice)) throw new GameError('Выбери добычу на следующий цикл.');
    world.votes[player.id] = command.choice;
    return 'Голос учтён. Жюри из жюков совещаецца.';
  }
  if (type === 'harvest') {
    if (!world.ready) throw new GameError('Хрен там. Ловить пока некого.', 409);
    const culture = cultures[world.target];
    world.collection[world.target] = (world.collection[world.target] ?? 0) + 1;
    record(world, { icon: culture.icon, title: `${player.name} собрал: ${culture.name.toLowerCase()}`, detail: 'Находка попала в общую коллекцию.', at: now });
    const votes = voteCounts(world);
    const current = targets.indexOf(world.target);
    const rotation = [...targets.slice(current + 1), ...targets.slice(0, current + 1)];
    const mostVotes = Math.max(...Object.values(votes));
    const next = rotation.find((key) => votes[key] === mostVotes);
    world.cycle++;
    world.target = next;
    world.ready = false;
    world.contributions = {};
    world.votes = {};
    record(world, { icon: 'flag', title: `Цикл ${world.cycle} · ${cultures[next].name}`, detail: 'У ямы появилась новая общая цель.', at: now });
    return 'Находка в коллекции. Начался новый цикл';
  }

  if (typeof type !== 'string' || (type !== 'feed' && type !== 'swat' && !Object.hasOwn(tools, type))) throw new GameError('Такого действия нет.');
  if (!Number.isInteger(command.layer) || !layers[command.layer]) throw new GameError('Выбери слой.');
  if (type === 'feed' && (typeof command.scrap !== 'string' || !Object.hasOwn(scraps, command.scrap))) throw new GameError('Выбери отходы.');
  const layer = world.layers[command.layer];
  const before = layer.odor;
  const previousInsect = insectAt(command.layer, layer);
  const label = layers[command.layer].name.toLowerCase();
  if (type === 'swat') {
    const bait = freshFood(world, player, command.layer, now);
    if (!bait && !flyCount(command.layer, layer.odor)) throw new GameError('Поздняк. Муха съебалась.', 409);
    if (bait) bait.swats = (bait.swats ?? 0) + 1;
    const hidden = bait && !bait.open;
    if (!hidden) layer.odor -= 3;
    world.caught = ((world.caught ?? 0) + 1) % 5;
    if (!world.caught) world.collection.flyJar = (world.collection.flyJar ?? 0) + 1;
    record(world, { icon: 'fly', title: player.name + ' прихлопнул муху', detail: world.caught ? 'В банке ' + world.caught + ' из 5' : 'Полная банка дохлых мух!', at: now, visual: hidden ? undefined : { layer: command.layer, kind: 'swat' } });
  } else if (type === 'feed') {
    const spot = command.spot ?? 0;
    if (!Number.isInteger(spot) || spot < 0 || spot > SUMMIT) throw new GameError('Выбери участок кучи.');
    world.pending.push({ layer: command.layer, scrap: command.scrap, spot, at:now, id:world.serial+1, wet:layer.wet, open: command.secret !== true, owner: player.id, revealAt: world.tick + 1 });
    if (!world.relay && command.secret !== true && command.scrap !== 'leaves') {
      world.relay={id:world.serial+1, layer:command.layer, starter:player.id, tick:world.tick, at:now};
    }
    const detail = 'Что внутри и куда попало, станет видно после разложения.';
    if (command.secret === true) record(world, { icon: 'secret', title: 'Кто-то насрал инкогнито', detail, at: now });
    else record(world, { icon: scraps[command.scrap].icon, title: `${player.name} добавил: ${scraps[command.scrap].name.toLowerCase()}`, detail: `Выбран ${label}. Изменения проявятся после разложения.`, at: now, visual: { layer: command.layer, kind: 'feed', spot, scrap: command.scrap } });
  } else {
    const [icon, , title, detail] = tools[type];
    const change = {
      loosen: { air: 20, wet: -7, temp: -4, odor: -16 },
      water: { wet: 12, temp: -2 },
      press: { air: -20, odor: 10, temp: 4 },
      drain: { wet: -18, odor: -8, air: 6 },
      ferment: { food: -8, temp: 9, odor: 14, air: -6 },
    };
    if (type === 'rake') {
      const mass = layer.mass ?? emptyMass();
      const peak = mass.indexOf(Math.max(...mass));
      const moved = Math.floor(mass[peak] / 2);
      if (!moved) throw new GameError('Пока нечего разгребать. Подкинь порцию и дождись первого разложения.', 409);
      const left = peak === SUMMIT ? 0 : ((peak >= FOOT ? peak - FOOT : peak) + SUMMIT - 1) % SUMMIT;
      const right = peak === SUMMIT ? SUMMIT / 2 : (left + 2) % SUMMIT;
      mass[peak] -= moved;
      mass[left] += Math.floor(moved / 2);
      mass[right] += Math.ceil(moved / 2);
      layer.air += 8;
    } else if (type === 'brood' || type === 'roll') {
      const cost = type === 'roll' ? 500 : 100;
      if ((world.humus ?? 0) < cost) throw new GameError('Не хватает перегноя. Подкинь лепёху и дай ей разложиться.', 409);
      if (type === 'roll') {
        if (previousInsect !== 'beetles') throw new GameError('Нужны навозники в среднем слое.', 409);
        world.collection.scarabBall = (world.collection.scarabBall ?? 0) + 1;
      } else {
        if (layer.brood) throw new GameError('Опарыши уже жрут этот слой.', 409);
        layer.brood = 3;
      }
      world.humus -= cost;
    } else if (type === 'transfer') {
      const index = (command.layer + 1) % layers.length;
      const dest = world.layers[index];
      const insect = insectAt(index, dest);
      const odor = dest.odor;
      const amounts = { food: 15, wet: 8, odor: 6 };
      for (const [key, value] of Object.entries(amounts)) {
        if (layer[key] < value || dest[key] + value > 100)
          throw new GameError('Нужно 15 органики, 8 влаги и 6 вони в слое и столько же места в следующем.', 409);
      }
      for (const [key, value] of Object.entries(amounts)) {
        layer[key] -= value;
        dest[key] += value;
      }
      if (layer.mass && grams(layer.mass)) {
        const spot = layer.mass.indexOf(Math.max(...layer.mass));
        const moved = Math.min(300, layer.mass[spot]);
        dest.mass = Object.assign(emptyMass(), dest.mass);
        layer.mass[spot] -= moved;
        dest.mass[spot] += moved;
        dest.spot = spot >= FOOT ? spot - FOOT : spot;
      }
      if (layer.deposit) dest.deposit = layer.deposit;
      recordInsects(world, index, insect, now);
      recordSwarm(world, index, odor, now);
      record(world, { icon, title: 'Комья прилетели в ' + layers[index].name.toLowerCase(), detail, at: now, visual: { layer: index, kind: 'settle' } });
    } else {
      if (type === 'ferment' && layer.food < 8) throw new GameError('Нужно 8% органики. Подкинь гавна и дождись разложения.', 409);
      for (const [key, delta] of Object.entries(change[type])) layer[key] += delta;
    }
    record(world, { icon, title: player.name + ' · ' + title, detail: layers[command.layer].name + ' · ' + detail, at: now, visual: { layer: command.layer, kind: type } });
  }
  limits(layer);
  recordInsects(world, command.layer, previousInsect, now);
  recordSwarm(world, command.layer, before, now);
  member.total++;
  world.contributions[player.id] = (world.contributions[player.id] ?? 0) + 1;
  if (type === 'swat') return world.caught ? 'Хлоп! В банке ' + world.caught + ' из 5' : 'Банка дохлых мух в коллекции!';
  if (type === 'feed') return command.secret === true ? 'Насрато тайно. Улики всплывут при разложении.' : 'С почином, бля! Пошло разложение.';
  return layers[command.layer].name + ' · ' + tools[type][3];
}

export function publicWorld(world, player, invite, now) {
  const member = world.members[player.id];
  return {
    name: world.name, demo: world.demo, invite, tick: world.tick, cycle: world.cycle,
    bait: world.layers.map((_, index) => {
      const item = freshFood(world, player, index, now);
      return item ? { id:item.id, spot:item.spot, until:item.at + BAIT_MS, flies:6-(item.swats ?? 0) } : null;
    }),
    ...communityView(world,player),
    relay: relayView(world, player), terrain: terrain(world, player, now), humus: world.humus ?? 0,
    caught: world.caught ?? 0, layers: world.layers, fauna: world.layers.map((layer, index) => insectAt(index, layer)), pending: world.pending.length, collection: world.collection,
    target: world.target, goal: progress(world), ready: world.ready, log: world.log,
    votes: voteCounts(world), myVote: world.votes[player.id] ?? null,
    members: Object.entries(world.members).map(([id, entry]) => ({ name: entry.name, me: id === player.id, sample: id.startsWith('seed-') })),
    me: { name: member.name, total: member.total },
    now, nextTick: world.lastTick + TICK_MS,
  };
}
