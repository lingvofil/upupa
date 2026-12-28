import assert from 'node:assert/strict';
import { test } from 'node:test';
import { act, addMember, newWorld, publicWorld, synchronize } from '../game.mjs';

test('the band collects dung beetles and follows its vote to a dung-gas bubble', () => {
  const now = Date.UTC(2026, 0, 1, 12);
  const player = { id: 'test', name: 'Test' };
  const friend = { id: 'friend', name: 'Friend' };
  const world = newWorld('test', true, now);
  addMember(world, player);
  addMember(world, friend);
  assert.deepEqual(publicWorld(world, player, null, now).fauna, [null, 'beetles', null]);
  act(world, player, { type: 'vote', choice: 'gas' }, now);
  for (let i = 0; i < 4; i++) act(world, player, { type: 'feed', scrap: 'goat', layer: 0 }, now);
  act(world, player, { type: 'advance' }, now);
  assert.deepEqual(publicWorld(world, player, null, now).fauna, [null, 'beetles', 'drainFlies']);
  assert.ok(world.log.some(({ title }) => title === 'В жиже завелись канализационные мушки'));
  assert.equal(world.ready, true);
  act(world, player, { type: 'harvest' }, now);
  assert.equal(world.target, 'gas');

  const nextDay = now + 24 * 60 * 60 * 1000;
  synchronize(world, nextDay);
  for (let i = 0; i < 3; i++) act(world, player, { type: 'feed', scrap: 'dog', layer: 2 }, nextDay);
  for (let i = 0; i < 3; i++) act(world, friend, { type: 'water', layer: 2 }, nextDay);
  act(world, player, { type: 'advance' }, nextDay);
  assert.equal(world.ready, true);
  act(world, player, { type: 'harvest' }, nextDay);
  assert.deepEqual(world.collection, { beetles: 1, gas: 1 });
});

test('old fungal targets move existing progress to beetles and preserve earned trophies', () => {
  const now = Date.UTC(2026, 0, 1, 12);
  const world = newWorld('test', false, now);
  const player = { id: 'test', name: 'Test' };
  addMember(world, player);
  world.target = 'mycelium';
  world.collection.mycelium = 2;
  world.contributions[player.id] = 3;
  world.votes[player.id] = 'mycelium';
  synchronize(world, now);
  assert.equal(world.target, 'beetles');
  assert.deepEqual(world.collection, { mycelium: 2 });
  assert.deepEqual(world.contributions, { test: 3 });
  assert.equal(world.votes.test, 'beetles');

  world.target = 'mycelium';
  world.ready = true;
  synchronize(world, now);
  assert.equal(world.target, 'mycelium');
  act(world, player, { type: 'harvest' }, now);
  assert.equal(world.collection.mycelium, 3);
  assert.equal(world.target, 'beetles');
});

test('unlimited actions, old saves, transfers, and solo demo cycles', () => {
  const player = { id: 'test', name: 'Test' };
  for (const demo of [true, false]) {
    const world = newWorld('test', demo, 0);
    addMember(world, player);
    Object.assign(world.members.test, { used: 4, day: 0 });
    world.contributions = {};
    for (let n = 0; n < 20; n++) act(world, player, { type: 'water', layer: 0 }, 0);
    assert.equal(world.members.test.total, 20);
    assert.equal(world.layers[0].wet, 100);
    if (demo) {
      act(world, player, { type: 'advance' }, 0);
      assert.equal(world.ready, true);
    } else {
      assert.throws(() => act(world, player, { type: 'advance' }, 0), { status: 403 });
      synchronize(world, 7200000);
      assert.equal(world.ready, false);
    }
    const total = () => world.layers.reduce((n, l) => n + l.food, 0);
    const start = total();
    for (const type of ['transfer', 'press', 'drain', 'ferment']) act(world, player, { type, layer: 0 }, 7200000);
    assert.equal(total(), start - 8);
    assert.equal(world.layers[1].food, 68);
    world.layers[0].food = 0;
    assert.throws(() => act(world, player, { type: 'ferment', layer: 0 }, 7200000), { status: 409 });
  }
});

test('players fill a fly jar together and cannot catch absent flies', () => {
  const world = newWorld('Shared', false, 0);
  const a = { id: 'a', name: 'A' }, b = { id: 'b', name: 'B' };
  addMember(world, a);
  addMember(world, b);
  const swat = player => act(world, player, { type: 'swat', layer: 0 }, 0);
  swat(a);
  swat(b);
  swat(a);
  assert.throws(() => swat(b), { status: 409 });
  act(world, b, {type: 'press', layer: 0}, 0);
  swat(b);
  swat(a);
  assert.equal(world.collection.flyJar, 1);
  assert.equal(world.caught, 0);
  assert.equal(world.layers[0].odor, 23);
});

test('throws stack by spot, rot in stages, and convert to shared humus', () => {
  const player = {id:'a',name:'A'};
  const world = newWorld('Shared', false, 0);
  addMember(world,player);
  const play = (type,extra={}) => act(world,player,{type,layer:0,...extra},world.lastTick);
  const mass = () => publicWorld(world,player,null,0).terrain[0].mass;
  assert.throws(()=>play('feed',{scrap:'cow',spot:13}));
  play('feed',{scrap:'cow',spot:12});
  play('feed',{scrap:'cow',spot:12});
  play('feed',{scrap:'dog',spot:3});
  assert.equal(mass()[12],1900);
  assert.equal(mass()[3],420);
  synchronize(world,7200000);
  const sum=()=>mass().reduce((a,b)=>a+b);
  const first=sum();
  assert.ok(first>0 && first<2320);
  assert.equal(world.humus,Math.floor((2320-first)/2));
  play('rake');
  assert.equal(sum(),first);
  assert.ok(mass()[0]>0 && mass()[6]>0);
  const stock=world.humus;
  play('brood');
  assert.equal(world.humus,stock-100);
  assert.throws(()=>play('brood'));
  const baseline=structuredClone(world);
  baseline.layers[0].brood=0;
  synchronize(world,14400000);
  synchronize(baseline,14400000);
  assert.ok(sum()<baseline.layers[0].mass.reduce((a,b)=>a+b));
  synchronize(world,28800000);
  assert.equal(world.layers[0].brood,0);
  assert.ok(sum()>0 && sum()<first);
  synchronize(world,43200000);
  assert.ok(world.humus>=500);
  assert.throws(()=>play('roll'));
  play('roll',{layer:1});
  assert.equal(world.collection.scarabBall,1);
});

test('gravity preserves each gram and wet, unsupported slopes fail first', () => {
  const player = {id:'p', name:'P'};
  const run = (wet, spots) => {
    const world = newWorld('Gravity',false,0);
    addMember(world,player);
    world.layers[0].wet=wet;
    for(const spot of spots) act(world,player,{type:'feed',scrap:'cow',layer:0,spot},0);
    const patch=publicWorld(world,player,null,0).terrain[0];
    assert.equal(patch.resting.reduce((a,b)=>a+b),spots.length*950);
    assert.ok(patch.resting.every(n=>Number.isInteger(n) && n>=0));
    return {world,patch};
  };
  const top=run(52,[12]).patch;
  assert.ok(top.resting[12]<950 && top.resting[0]>0);
  const low=run(52,[0]).patch;
  assert.ok(low.resting[13]>0 && !low.flow.collapse);
  const {world,patch}=run(52,[0,0,0]);
  assert.ok(patch.flow.collapse);
  assert.ok(patch.resting[1]>0 && patch.resting[11]>0);
  assert.ok(patch.resting[13]>low.resting[13]);
  assert.deepEqual(publicWorld(JSON.parse(JSON.stringify(world)),player,null,0).terrain[0],patch);
  assert.equal(run(52,[0,1,11,0,0]).patch.flow.collapse,false);
  assert.equal(run(5,[4,4,4]).patch.flow.collapse,false);
  assert.equal(run(90,[4,4,4]).patch.flow.collapse,true);
  synchronize(world,7200000);
  assert.ok(world.log.some(e=>e.visual?.kind==='collapse'));
  const layer=world.layers[0];
  assert.equal(layer.mass.reduce((a,b)=>a+b)+layer.loss,2850);
  const oldFoot=layer.mass[13];
  synchronize(world,14400000);
  assert.ok(layer.mass[13]>Math.floor(oldFoot*.82));
});

test('bait follows the last fresh portion without revealing private food', () => {
  const world = newWorld('Bait',false,0);
  const a={id:'a',name:'A'}, b={id:'b',name:'B'};
  addMember(world,a);
  addMember(world,b);
  const view=(p,now=0)=>publicWorld(world,p,null,now);
  const swat=(p,now)=>act(world,p,{type:'swat',layer:1},now);
  const feed={type:'feed',layer:1,scrap:'dog',spot:9};
  act(world,a,{...feed,secret:true},0);
  assert.equal(view(a).bait[1].spot,9);
  assert.equal(view(b).bait[1],null);
  assert.equal(view(b).terrain[1].flow,undefined);
  assert.throws(()=>swat(b,1));
  swat(a,2);
  assert.equal(view(b).log[0].visual,undefined);
  assert.equal(view(a).bait[1].flies,5);
  act(world,a,{...feed,spot:12},3);
  assert.equal(view(b).bait[1].spot,12);
  assert.equal(view(b,45004).bait[1],null);
  assert.throws(()=>swat(b,45004));
  act(world,a,{...feed,scrap:'leaves'},45005);
  assert.equal(view(b,45005).bait[1],null);
});

test('feeding excavates the selected spot once and survives reload and decomposition', () => {
  const world=newWorld('Farm',false,0);
  const a={id:'a',name:'A'}, b={id:'b',name:'B'};
  addMember(world,a);
  addMember(world,b);
  act(world,a,{type:'feed',scrap:'cow',secret:true,spot:7,layer:0},0);
  const patch=t=>publicWorld(world,a,null,t).terrain[0];
  const initial=patch(0), mid=patch(8000), end=patch(33000);
  assert.equal(mid.work.carried,57);
  assert.ok(mid.work.eaten>0 && mid.work.eaten<end.work.eaten);
  assert.equal(end.work.eaten,133);
  assert.equal(end.work.delivered,2);
  assert.equal(end.work.carried,114);
  assert.equal(end.resting[7],initial.resting[7]-247);
  assert.equal(end.resting[20],initial.resting[20]);
  assert.equal(end.mass[7],703);
  assert.deepEqual(end,publicWorld(structuredClone(world),a,null,44000).terrain[0]);
  assert.equal(publicWorld(world,b,null,9000).terrain[0].work,undefined);
  assert.equal(publicWorld(world,b,null,9000).relay,null);
  synchronize(world,7200000);
  const l=world.layers[0];
  assert.equal(l.eaten+l.carried,247);
  assert.equal(l.mass.reduce((n,x)=>n+x,0)+l.loss,950);
  synchronize(world,14400000);
  assert.equal(l.eaten+l.carried,0);
});

test('relay requires different people at each handoff and pays only once',()=>{
  const world=newWorld('Team',false,0);
  const players=['A','B','C'].map(id=>({id,name:id}));
  for(const p of players) addMember(world,p);
  const [a,b,c]=players;
  const play=(player,move,now=0,id=world.relay?.id)=>act(world,player,{type:'relay',id,move},now);
  act(world,a,{type:'feed',scrap:'cow',layer:1},0);
  const id=world.relay.id;
  assert.throws(()=>play(a,'loosen'));
  assert.throws(()=>play(b,'finish'));
  play(b,'loosen');
  assert.equal(world.layers[1].air,75);
  assert.throws(()=>play(c,'water'));
  assert.throws(()=>play(a,'finish',9000));
  assert.throws(()=>play(b,'finish',20000));
  play(c,'finish',20000);
  assert.throws(()=>play(a,'finish',20000,id));
  assert.equal(world.collection.caravan,1);
  assert.equal(world.humus,150);
  act(world,b,{type:'feed',scrap:'dog',layer:2},21000);
  assert.throws(()=>play(a,'water',22000,id));
  play(a,'water',22000);
  synchronize(world,7200000);
  const stock=world.humus;
  play(b,'finish',7200000);
  assert.equal(world.collection.nursery,1);
  assert.equal(world.humus,stock+150);
});
