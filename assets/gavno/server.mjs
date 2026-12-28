import { createArena } from './arena.mjs';
import { randomBytes } from 'node:crypto';
import { act, addMember, GameError, newWorld, publicWorld, synchronize } from './game.mjs';

export function createStore(db, appLink) {
  db.exec(`
    PRAGMA busy_timeout = 5000;
    PRAGMA journal_mode = WAL;
    CREATE TABLE IF NOT EXISTS worlds (id TEXT PRIMARY KEY, invite TEXT UNIQUE, state TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS homes (player TEXT PRIMARY KEY, world TEXT NOT NULL REFERENCES worlds(id));
  `);
  const arena=createArena(db);
  const getWorld = db.prepare('SELECT * FROM worlds WHERE id = ?');
  const getInvite = db.prepare('SELECT * FROM worlds WHERE invite = ?');
  const getHome = db.prepare('SELECT world FROM homes WHERE player = ?');
  const setHome = db.prepare('INSERT INTO homes VALUES (?, ?) ON CONFLICT(player) DO UPDATE SET world = excluded.world');
  const addWorld = db.prepare('INSERT INTO worlds VALUES (?, ?, ?)');
  const saveWorld = db.prepare('UPDATE worlds SET state = ? WHERE id = ?');

  function createWorld(id, name, demo, now) {
    const invite = demo ? null : randomBytes(5).toString('hex').toUpperCase();
    const state = newWorld(name, demo, now);
    addWorld.run(id, invite, JSON.stringify(state));
    return { id, invite, state: JSON.stringify(state) };
  }

  function openWorld(player, command, now) {
    if (command.type === 'create') {
      const name = String(command.name ?? '').trim().replace(/\s+/g, ' ').slice(0, 36);
      if (!name) throw new GameError('Придумай название для общей ямы.');
      const row = createWorld(randomBytes(16).toString('hex'), name, false, now);
      setHome.run(player.id, row.id);
      return row;
    }
    if (command.type === 'join') {
      const invite = typeof command.invite === 'string' ? command.invite.trim().toUpperCase() : '';
      const row = /^[0-9A-F]{10}$/.test(invite) ? getInvite.get(invite) : null;
      if (!row) throw new GameError('Яма с таким кодом не найдена.', 404);
      setHome.run(player.id, row.id);
      return row;
    }
    if (command.type === 'launch' && /^[0-9a-f]{10}$/i.test(player.invitation ?? '')) {
      return openWorld(player, { type: 'join', invite: player.invitation }, now);
    }
    if (command.type === 'launch' && player.group) {
      const id = `chat-${player.group}`;
      const row = getWorld.get(id) ?? createWorld(id, 'Гавно вашего чята', false, now);
      setHome.run(player.id, id);
      return row;
    }
    const demoId = `demo-${player.id}`;
    if (command.world && !['demo', 'launch'].includes(command.type)) {
      const key = typeof command.world === 'string' ? command.world : '';
      const row = key === 'demo' ? getWorld.get(demoId) : getInvite.get(key);
      if (!row || !Object.hasOwn(JSON.parse(row.state).members, player.id)) throw new GameError('Открой яму заново по приглашению.', 403);
      return row;
    }
    const id = command.type === 'demo' ? demoId : (getHome.get(player.id)?.world ?? demoId);
    const row = getWorld.get(id) ?? createWorld(demoId, 'Моё первое гавно', true, now);
    setHome.run(player.id, row.id);
    return row;
  }

  function transact(player, command, now) {
    db.exec('BEGIN IMMEDIATE');
    try {
      const row = openWorld(player, command, now);
      const world = JSON.parse(row.state);
      addMember(world, player);
      synchronize(world, now);
      const route = ['open', 'launch', 'create', 'join', 'demo'].includes(command.type);
      const battle=arena(row,world,player,command,now);
      const notice = command.type==='war' ? battle.notice : route ? '' : act(world, player, command, now);
      const state = JSON.stringify(world);
      if (state !== row.state) saveWorld.run(state, row.id);
      const view = publicWorld(world, player, row.invite, now);
      view.war=battle.view;
      view.key = row.invite ?? 'demo';
      view.telegramLink = row.invite ? `${appLink}?startapp=gavno_${row.invite}` : null;
      db.exec('COMMIT');
      return { view, notice };
    } catch (error) {
      db.exec('ROLLBACK');
      throw error;
    }
  }
  return transact;
}
