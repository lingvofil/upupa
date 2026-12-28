import {randomBytes,randomInt} from 'node:crypto';
import {talent} from './community.mjs';
import {GameError,record} from './events.mjs';
import {tactics,TICK_MS} from './public/catalog.mjs';

function team(id,name,scout=0) {
  return {id,name,scout,score:0,infested:false,players:[],move:null};
}

function resolveRound(match) {
  const turns=match.teams.map(({move,infested},i)=>{
    const enemy=match.teams[1-i].move;
    const hit=move==='raid' && enemy==='farm';
    const side=match.teams[i];
    let points=0;
    if(move==='farm' && enemy!=='raid') points=3;
    if(move==='guard') points=enemy==='raid'?4:1;
    if(hit) { points=4+side.scout;side.scout=0; }
    if(infested && move!=='guard') points=Math.max(0,points-1);
    return {move,points,hit};
  });
  match.history.push(turns);
  match.teams.forEach((side,i)=>{
    side.score+=turns[i].points;
    side.infested=turns[1-i].hit && match.history.length<3;
    side.move=null;
  });
  if(match.history.length===3) match.done=true;
}

// Both pits read and update the same row inside the world's SQLite transaction.
export function createArena(db) {
  db.exec('CREATE TABLE IF NOT EXISTS battles(code TEXT PRIMARY KEY,state TEXT NOT NULL)');
  const read=db.prepare('SELECT state FROM battles WHERE code=?');
  const write=db.prepare('INSERT OR REPLACE INTO battles VALUES (?,?)');
  const remove=db.prepare('DELETE FROM battles WHERE code=?');
  return function arena(row,w,p,c,now) {
    const move=c.type==='war'?c.move:null;
    const fail=message=>{throw new GameError(message,409)};
    if(c.type==='war' && !['host','join','play','close','cancel'].includes(move)) fail('Выбери действие в бою.');
    const side=()=>team(row.id,w.name,talent(w,'scout'));
    let code=w.warCode, m, notice='';
    if(move==='host') {
      if(code) fail('Сначала закончи предыдущую войну.');
      do {code=randomBytes(4).toString('hex').toUpperCase()} while(read.get(code));
      m={teams:[side()],history:[],deadline:now+TICK_MS};
      if(w.demo) m.teams.push(team(null,'Сточная гвардия'));
      w.warCode=code;
    } else {
      if(move==='join') {
        if(code || w.demo) fail('Нужна свободная общая куча.');
        code=String(c.code).trim().toUpperCase();
      }
      if(!code && !move) return {view:null};
      const state=code && read.get(code)?.state;
      if(!state) fail('Вызов не найден.');
      m=JSON.parse(state);
      if(move==='join') {
        if(m.teams.length!==1 || m.deadline<=now || m.teams[0].id===row.id) fail('Вызов уже закрыт.');
        m.teams.push(side());
        w.warCode=code;
        m.deadline=now+TICK_MS;
      }
    }
    const i=m.teams.findIndex(t=>t.id===row.id), own=m.teams[i], rival=m.teams[1-i];
    if(!own || (move && !['host','join'].includes(move) && c.code!==code)) fail('Проверь код боя.');
    if(move==='host'||move==='join'||move==='play') {
      if(rival?.players.includes(p.id)) fail('Ты уже сражаешься за соперника.');
      if(!own.players.includes(p.id)) own.players.push(p.id);
    }
    if(!rival && (move==='cancel'||now>=m.deadline)) {
      delete w.warCode;
      remove.run(code);
      return {view:null,notice:'Вызов закрыт'};
    }
    while(rival && !m.done && m.deadline<=now) {
      resolveRound(m);
      m.deadline+=TICK_MS;
    }
    if(move==='play') {
      if(!rival || m.done || own.move || c.round!==m.history.length+1 || typeof c.tactic!=='string' || !Object.hasOwn(tactics,c.tactic))
        fail('Ход недоступен. Обнови бой.');
      own.move=c.tactic;
      own.actor=p.id;
      if(w.demo) rival.move=Object.keys(tactics)[randomInt(3)];
      if(rival.move) {
        resolveRound(m);
        m.deadline=now+TICK_MS;
      } else notice='Ход скрыт до ответа соперника';
    }
    let result=null;
    if(m.done) {
      const diff=own.score-rival.score;
      result=diff>0?'Победа · +200 г и кубок':diff===0?'Ничья · +50 г':'Поражение';
      if(!own.paid) {
        if(diff>0) w.collection.cup=(w.collection.cup??0)+1;
        w.humus=(w.humus??0)+(diff>0?200:diff===0?50:0);
        own.paid=true;
        record(w,{icon:'flag',title:'Война куч · '+result,detail:own.score+' — '+rival.score+' · '+rival.name,at:now});
      }
    }
    if(move==='cancel') fail('Противник уже принял вызов.');
    if(move==='close' && !m.done) fail('Бой ещё идёт.');
    if(move==='close' && m.done) {
      delete w.warCode;
      own.closed=true;
    }
    if(m.teams.every(t=>!t.id || t.closed)) remove.run(code);
    else if(move || JSON.stringify(m)!==read.get(code)?.state) write.run(code,JSON.stringify(m));
    return {notice,view:own.closed?null:{
      code,rival:rival?.name,score:own.score,enemy:rival?.score,deadline:m.deadline,
      pending:own.move && own.actor!==p.id?'hidden':own.move,ready:!!rival?.move,infested:own.infested,scout:own.scout,result,
      history:m.history.map(turn=>[turn[i],turn[1-i]]),
    }};
  };
}
