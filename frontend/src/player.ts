// Speed of the epoch player and of the motion-track player. Import-free so node can test it. Display only.
// Playing speeds offered, and the time one frame stays at normal speed.
export const SPEEDS = [0.5, 1, 2, 4] as const;
export type Speed = (typeof SPEEDS)[number];
export const BASE_DELAY_MS = 700;   // one frame at 1×, the pace the players always had

/** Milliseconds one frame stays on screen at this speed; anything that is not a known speed is 1×. */
export function frameDelay(speed: number): number {
  return Math.round(BASE_DELAY_MS / ((SPEEDS as readonly number[]).includes(speed) ? speed : 1));
}

// Label of a speed button.
export const speedLabel = (s: number) => `${s}×`;

/** Length of the crossfade between two frames: most of the frame time, never longer than 0.6 s, and none when the user asked for less motion. */
export function fadeMs(speed: number, reducedMotion: boolean): number {
  return reducedMotion ? 0 : Math.min(600, Math.round(frameDelay(speed) * 0.6));
}
