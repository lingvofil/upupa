export class GameError extends Error {
  constructor(message, status = 400) {
    super(message);
    this.status = status;
  }
}

export function record(world, event) {
  world.log.unshift({ id: ++world.serial, tick: world.tick, at: world.lastTick, ...event });
  world.log.length = Math.min(world.log.length, 70);
}
