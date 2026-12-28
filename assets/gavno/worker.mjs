import { createInterface } from 'node:readline';
import { DatabaseSync } from 'node:sqlite';
import { createStore } from './server.mjs';
import { GameError } from './events.mjs';

const db = new DatabaseSync(process.argv[2]);
const transact = createStore(db, process.argv[3]);
for await (const line of createInterface({ input: process.stdin })) {
  try {
    const { player, command } = JSON.parse(line);
    const result = transact(player, command, Date.now());
    console.log(JSON.stringify([200, result]));
  } catch (error) {
    if (error instanceof GameError) {
      console.log(JSON.stringify([error.status, {error: error.message}]));
    } else {
      console.error(error);
      console.log(JSON.stringify([500, {error: 'Яма временно недоступна.'}]));
    }
  }
}
db.close();
