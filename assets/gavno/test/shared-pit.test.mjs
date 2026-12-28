import assert from 'node:assert/strict';
import { createStore } from '../server.mjs';
import { mkdtempSync, rmSync, rmdirSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { DatabaseSync } from 'node:sqlite';
import { test } from 'node:test';
import { TICK_MS } from '../public/catalog.mjs';

function start(path) {
  const db = new DatabaseSync(path);
  return { transact: createStore(db, 'https://t.me/test/app'), close: () => db.close() };
}

let nextId = 0;
function browser(server) {
  const player = {id: 'tg-' + ++nextId, name: 'player' + nextId};
  return async (command = {type:'open'}, status = 200) => {
    if (status !== 200) {
      assert.throws(() => server.transact(player, command, Date.now()), {status});
      return;
    }
    return server.transact(player, command, Date.now()).view;
  };
}

test('two browsers share a pit, hidden feed reveals after a tick, and progress survives restart', async () => {
  const directory = mkdtempSync(join(tmpdir(), 'compost-test-'));
  const database = join(directory, 'worlds.sqlite');
  const server = await start(database);
  let running = server;
  try {
    const a = browser(server);
    const b = browser(server);
    const stranger = browser(server);
    await a();
    const created = await a({ type: 'create', name: 'Test compost' });
    const key = created.invite;
    await stranger({ type: 'open', world: key }, 403);
    assert.equal((await b({ type: 'join', invite: key })).members.length, 2);
    const thrown = await a({ type: 'feed', layer: 2, scrap: 'dog', spot: 4, secret: true, world: key });
    assert.equal(thrown.terrain[2].mass[4], 420);
    const hidden = await b();
    assert.equal(hidden.pending, 1);
    assert.equal(hidden.terrain[2].mass[4], 0);
    assert.equal(hidden.terrain[2].last, undefined);
    assert.equal(hidden.layers[2].temp, 28);
    assert.equal(hidden.log[0].icon, 'secret');
    assert.equal(hidden.log[0].visual, undefined);
    assert.equal(hidden.layers[2].deposit, undefined);
    assert.ok(!JSON.stringify(hidden.log).includes('собач'));
    await b({ type: 'advance', world: key }, 403);
    await Promise.all([a({ type: 'loosen', layer: 1, world: key }), b({ type: 'water', layer: 1, world: key })]);
    assert.deepEqual((await a()).goal, { people: 2, total: 3 });
    await running.close();
    running = null;

    const db = new DatabaseSync(database);
    db.prepare("UPDATE worlds SET state = json_remove(json_set(state, '$.lastTick', ?), '$.layers[2].odor') WHERE invite = ?").run(Date.now() - TICK_MS, key);
    db.close();
    running = await start(database);
    server.transact = running.transact;
    const revealed = await b();
    assert.equal(revealed.pending, 0);
    assert.ok(revealed.terrain[2].mass[4] > 0 && revealed.terrain[2].mass[4] < 420);
    assert.equal(revealed.me.total, 1);
    assert.ok(revealed.layers[2].temp > hidden.layers[2].temp);
    const material = revealed.log.find(({ title }) => title.includes('собачье дерьмо'));
    assert.equal(material.title, 'Глубокий слой · собачье дерьмо');
    assert.deepEqual(material.visual, { layer: 2, kind: 'reveal' });
    assert.equal(revealed.layers[2].deposit, 'dog');
    assert.equal(revealed.fauna[2], 'drainFlies');
    assert.equal(revealed.layers[2].odor, 78);
    assert.equal(revealed.log[0].title, 'Налетели мухи');
    const aired = await b({ type: 'loosen', layer: 2, world: key });
    assert.equal(aired.layers[2].odor, 62);
    assert.equal(aired.log[0].title, 'Рой разлетелся');
    await a({ type: 'demo' });
    assert.equal((await a({ type: 'open', world: key })).name, 'Test compost');
  } finally {
    if (running) await running.close();
    for (const suffix of ['', '-wal', '-shm']) rmSync(database + suffix, { force: true });
    rmdirSync(directory);
  }
});

test('separate pits exchange blind moves, parasites affect the next turn, reward arrives once',async()=>{
  const server=await start(':memory:');
  try {
    const a=browser(server),b=browser(server);
    const pit=await a({type:'create',name:'Один'});
    await b({type:'create',name:'Два'});
    await a({type:'equip',id:3});
    const {war:{code}}=await a({type:'war',move:'host'});
    await b({type:'join',invite:code},404);
    const joined=await b({type:'war',move:'join',code});
    assert.ok(!JSON.stringify(joined).includes(pit.invite));
    const turn=(round,tactic)=>({type:'war',move:'play',code,round,tactic});
    await a(turn(1,'raid'));
    await a(turn(1,'farm'),409);
    const spy=await b({type:'join',invite:pit.invite});
    assert.equal(spy.war.pending,'hidden');
    await b({type:'war',world:pit.invite,move:'play',code,round:1,tactic:'farm'},409);
    await b({type:'join',invite:joined.invite});
    const waiting=(await b()).war;
    assert.equal(waiting.ready,true);
    assert.ok(!JSON.stringify(waiting).includes('raid'));
    const hit=await b(turn(1,'farm'));
    assert.equal(hit.war.infested,true);
    assert.equal(hit.war.enemy,5);
    await a(turn(1,'farm'),409);
    await b(turn(2,'farm'));
    assert.equal((await a(turn(2,'farm'))).war.enemy,2);
    await a(turn(3,'guard'));
    await b(turn(3,'raid'));
    assert.equal((await a()).collection.cup,1);
    assert.equal((await a()).humus,200);
    for(const user of [a,b]) assert.equal((await user({type:'war',move:'close',code})).war,null);
    assert.equal((await a()).humus,200);
  } finally {await server.close()}
});
