import { randomInt } from 'node:crypto';
import { GameError, record } from './events.mjs';
import { incidents, layers, SUMMIT, traits } from './public/catalog.mjs';

const founders = [
  {id:1,name:'Медяк',color:'#b86631',skill:'dig'},
  {id:2,name:'Болотник',color:'#338476',skill:'guard'},
  {id:3,name:'Синяк',color:'#7060c0',skill:'scout'},
].map(b=>({...b,generation:0,parents:[],rare:false}));
const roster = w=>w.colony ?? founders;
export const leader = w=>roster(w).find(b=>b.id===w.leader);
export function talent(w,skill) {
  const b=leader(w);
  return b?.skill===skill ? (b.rare?2:1) : 0;
}
const award=(w,key)=>{w.collection[key]=(w.collection[key]??0)+1;};
const cost=w=>roster(w).length===founders.length?0:60;

export function communityView(w,p) {
  const d=w.disaster, egg=w.egg;
  return {
    disaster:d ? {id:d.id,kind:d.kind,layer:d.layer,end:d.end,
      helpers:d.helpers.map(id=>w.members[id]?.name??null),
      allowed:w.demo || !d.helpers.includes(p.id) || new Set(d.helpers.filter(Boolean)).size>=2
        || d.helpers.filter(Boolean).length<2} : null,
    colony:roster(w),leader:w.leader??null,breedCost:cost(w),
    egg:egg ? {first:egg.first,second:egg.second,at:egg.at,owner:w.members[egg.owner].name,
      mine:egg.owner===p.id,canPair:w.demo || egg.owner!==p.id} : null,
    rescueResult:w.rescueResult??null,
  };
}

function alert(w,kind,index,now) {
  w.disaster={kind,layer:index,id:w.serial+1,end:w.tick+3+talent(w,'guard'),helpers:[null,null,null]};
  delete w.rescueResult;
  const event=incidents[kind];
  record(w,{icon:event.icon,title:event.name+' · '+layers[index].name,
    detail:'Нужно выполнить три спасательные работы.',at:now,visual:{layer:index,kind:'alarm'}});
}

function resolve(w,success,now) {
  const d=w.disaster, layer=w.layers[d.layer];
  if(success) {
    award(w,'rescuer');
    w.humus=(w.humus??0)+150;
    layer.life=Math.min(100,layer.life+15);
  } else {
    layer.life=Math.max(0,layer.life-25);
    layer.food=Math.max(0,layer.food-10);
  }
  w.rescueResult=success?'Кучу спасли! +150 г перегноя и знак спасателя.':'Спасти не успели. Активность −25, органика −10.';
  record(w,{icon:incidents[d.kind].icon,title:incidents[d.kind].name+' · '+layers[d.layer].name,detail:w.rescueResult,at:now});
  delete w.disaster;
  w.calmUntil=w.tick+2;
}

export function communityTick(w,now,slide) {
  if(w.layers.some(l=>l.loss>0)) w.humus+=20*talent(w,'dig');
  if(w.egg?.second && w.tick>=w.egg.at) {
    const {first,second}=w.egg;
    const a=roster(w).find(b=>b.id===first),b=roster(w).find(b=>b.id===second);
    const id=roster(w).length+1;
    const rare=randomInt(5)===0 || w.dryStreak>=4;
    w.dryStreak=rare?0:(w.dryStreak??0)+1;
    const child={id,name:(rare?'Сияющий ':'')+traits[b.skill][0]+' №'+id,
      color:a.color,skill:b.skill,parents:[first,second],generation:1+Math.max(a.generation,b.generation),rare};
    w.colony=[...roster(w),child];
    w.leader=id;
    if(rare) award(w,'mutant');
    delete w.egg;
    record(w,{icon:'beetle',title:'Вылупился '+child.name,detail:'Новый вожак · '+traits[b.skill][1],at:now});
  }
  if(w.disaster) {
    if(w.tick>=w.disaster.end) resolve(w,false,now);
    return;
  }
  if(w.tick<(w.calmUntil??0)) return;
  const flood=w.layers.findIndex(l=>l.wet>=93);
  const swarm=w.layers.findIndex(l=>l.odor>=85);
  if(slide>=0) alert(w,'slide',slide,now);
  else if(flood>=0) alert(w,'flood',flood,now);
  else if(swarm>=0) alert(w,'swarm',swarm,now);
}

export function communityAction(w,p,c,now) {
  if(c.type==='drill') {
    if(!w.demo) throw new GameError('Тренировка доступна в демо.',403);
    if(w.disaster || typeof c.kind!=='string' || !Object.hasOwn(incidents,c.kind) || !Number.isInteger(c.layer) || !layers[c.layer])
      throw new GameError('Выбери одно происшествие и слой.');
    alert(w,c.kind,c.layer,now);
    return incidents[c.kind].name;
  }
  if(c.type==='rescue') {
    const d=w.disaster, k=c.task;
    if(!d || d.id!==c.id || !Number.isInteger(k) || k<0 || k>2 || d.helpers[k])
      throw new GameError('Задача уже закрыта или недоступна.',409);
    if(!communityView(w,p).disaster.allowed) throw new GameError('Нужен ещё один спасатель.',409);
    const l=w.layers[d.layer];
    const deltas={flood:[[-20,0,0],[-4,12,0],[-11,0,0]],swarm:[[0,0,-12],[0,10,-16],[0,0,-12]],slide:[[0,10,0],[0,-4,0],[-12,0,0]]};
    const changes=deltas[d.kind][k];
    ['wet','air','odor'].forEach((key,i)=>l[key]=Math.max(0,Math.min(100,l[key]+changes[i])));
    if(d.kind==='slide' && k===0 && l.mass) {
      const peak=l.mass.indexOf(Math.max(...l.mass)),moved=Math.floor(l.mass[peak]/2);
      l.mass[peak]-=moved;
      l.mass[peak===SUMMIT?0:SUMMIT]+=moved;
    }
    d.helpers[k]=p.id;
    w.members[p.id].total++;
    w.contributions[p.id]=(w.contributions[p.id]??0)+1;
    const label=incidents[d.kind].tasks[k];
    record(w,{icon:incidents[d.kind].icon,title:p.name+' · '+label,detail:layers[d.layer].name,at:now,visual:{layer:d.layer,kind:'rescue'}});
    if(d.helpers.every(Boolean)) {resolve(w,true,now);return w.rescueResult;}
    return label+' · готово';
  }
  if(c.type==='cancelBreed') {
    if(!w.egg || w.egg.owner!==p.id || w.egg.second || w.egg.first!==c.id) throw new GameError('Пару уже выбрали.',409);
    delete w.egg;
    return 'Выбор отменён';
  }
  const beetle=roster(w).find(b=>b.id===c.id);
  if(!beetle) throw new GameError('Выбери жука.');
  if(c.type==='equip') {
    w.leader=c.id;
    record(w,{icon:'beetle',title:'Вожак · '+beetle.name,detail:p.name+' выбрал нового вожака.',at:now});
    return 'Вожак · '+beetle.name;
  }
  if(!w.egg) {
    if(c.first!=null) throw new GameError('Выбери первого родителя заново.',409);
    if((w.humus??0)<cost(w)) throw new GameError('Нужно 60 г перегноя.');
    w.egg={first:c.id,owner:p.id};
    record(w,{icon:'beetle',title:p.name+' выбрал панцирь',detail:beetle.name+' ждёт пару.',at:now});
    return 'Выбран первый родитель';
  }
  if(w.egg.second || w.egg.first!==c.first || c.id===w.egg.first || (!w.demo && w.egg.owner===p.id))
    throw new GameError('Второго жука выбирает напарник. Родители должны различаться.',409);
  if((w.humus??0)<cost(w)) throw new GameError('Нужно 60 г перегноя.');
  w.humus=(w.humus??0)-cost(w);
  w.egg.second=c.id;
  w.egg.at=w.tick+1;
  record(w,{icon:'beetle',title:'Кладка готова',detail:p.name+' выбрал навык · '+traits[beetle.skill][0],at:now});
  return 'Жук вылупится при следующем разложении';
}
