import type { ShotRange } from "./types";

export function skillRange(range: ShotRange, level: number) {
  const [startRate, endRate, bonus] = range.skill[level];
  // Match the game's distance precision at inclusive boundaries, before display formatting.
  const start = Math.fround(range.start * startRate);
  const end = Math.fround(range.end * endRate);
  const stop = Math.min(end, Math.fround(range.limit));
  return { start, end, stop, bonus, length: Math.max(0, stop - start) };
}

export function atDistance(range: ShotRange, level: number, distance: number) {
  const { start, end, bonus, stop } = skillRange(range, level);
  const [near, best, far] = range.rates;
  const position = Math.fround(distance);
  const reachable = position <= Math.fround(range.limit);
  const tooClose = position < start;
  const optimal = !tooClose && position <= end;
  return {
    best: start <= stop ? best : undefined,
    rate: reachable ? (optimal ? best : tooClose ? near : far) : undefined,
    bonus: reachable ? (optimal ? bonus : 0) : undefined,
  };
}
