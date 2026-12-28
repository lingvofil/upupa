import {test} from 'node:test';
import assert from 'node:assert/strict';
import {newWorld,addMember,synchronize,act,publicWorld} from '../game.mjs';
import {TICK_MS} from '../public/catalog.mjs';
import {talent} from '../community.mjs';

const a={id:'private-a',name:'Первый'}, b={id:'private-b',name:'Второй'};
function pit() {
  const w=newWorld('Яма',false,0);
  addMember(w,a);
  addMember(w,b);
  return w;
}

test('disaster needs two distinct players, awards once and does not expose IDs',()=>{
  const w=pit();
  w.layers[0].wet=100;
  synchronize(w,TICK_MS);
  assert.equal(w.disaster.kind,'flood');
  const rescue={type:'rescue',id:w.disaster.id};
  const help=(p,task)=>act(w,p,{...rescue,task},TICK_MS);
  help(a,1);
  assert.throws(()=>help(a,1));
  help(a,2);
  assert.throws(()=>help(a,0));
  assert.ok(!JSON.stringify(publicWorld(w,b,null,TICK_MS)).includes(a.id));
  help(b,0);
  assert.equal(w.collection.rescuer,1);
  assert.equal(w.humus,150);
  assert.throws(()=>help(b,0));
});

test('guard extends swarm deadline, missing it costs life and food',()=>{
  const w=pit();
  act(w,a,{type:'equip',id:2},0);
  w.layers[0].odor=100;
  synchronize(w,4*TICK_MS);
  assert.equal(w.disaster.kind,'swarm');
  assert.equal(w.disaster.end,5);
  const control=structuredClone(w);
  delete control.disaster;
  for(const pit of [control,w]) synchronize(pit,5*TICK_MS);
  assert.equal(w.disaster,undefined);
  assert.equal(w.layers[0].life,control.layers[0].life-25);
  assert.equal(w.layers[0].food,control.layers[0].food-10);
});

test('parents must be chosen by partners, fifth hatch after four misses is rare',()=>{
  const w=pit();
  w.dryStreak=4;
  act(w,a,{type:'breed',id:1},0);
  const pair={type:'breed',first:1,id:3};
  assert.throws(()=>act(w,a,pair,1));
  assert.throws(()=>act(w,b,{...pair,id:1},1));
  act(w,b,pair,1);
  assert.throws(()=>act(w,b,pair,1));
  synchronize(w,TICK_MS);
  assert.equal(w.leader,4);
  assert.equal(talent(w,'scout'),2);
  assert.equal(w.colony[3].color,w.colony[0].color);
  assert.deepEqual(w.colony[3].parents,[1,3]);
  assert.equal(w.collection.mutant,1);
  assert.throws(()=>act(w,a,{type:'breed',id:4},TICK_MS));
  w.humus=60;
  act(w,a,{type:'breed',id:4},TICK_MS);
  act(w,b,{type:'breed',first:4,id:1},TICK_MS);
  assert.equal(w.humus,0);
});

test('battle deadlines skip missing turns and expire unanswered challenges',async()=>{
  const {createArena}=await import('../arena.mjs');
  const {DatabaseSync}=await import('node:sqlite');
  const db=new DatabaseSync(':memory:');
  try {
    const arena=createArena(db);
    const x=pit(),y=pit();
    const run=(w,p,time,move,extra={})=>arena({id:p.id},w,p,move?{type:'war',move,...extra}:{type:'open'},time).view;
    run(x,a,0,'host');
    assert.equal(run(x,a,TICK_MS),null);
    const {code}=run(x,a,TICK_MS,'host');
    run(y,b,TICK_MS,'join',{code});
    run(x,a,TICK_MS,'play',{code,round:1,tactic:'farm'});
    const result=run(y,b,TICK_MS*4);
    assert.equal(result.enemy,3);
    assert.equal(result.history.length,3);
    assert.equal(result.result,'Поражение');
    run(x,a,TICK_MS*4);
    assert.equal(x.humus,200);
  } finally {db.close()}
});
