import { shortDate, time } from "./format";
import type { Theme } from "./theme";

export interface Paint { surface: string; up: string; down: string; line: string; equity: string; pale: string; text: string; muted: string; grid: string; zero: string; volume: string; shade: string; entry: string; exit: string; tip: string; label: string }
/** Each theme has its own steps, checked for contrast and colour-blind separation on its own surface. */
export const PAINT: Record<Theme, Paint> = {
  dark: { surface: "rgba(0,0,0,0)", up: "#1db894", down: "#f0604a", line: "#3f9ff0", equity: "#a07bff", pale: "#d5d4e2", text: "#f6f5fb", muted: "#a5a6b8", grid: "#1d1e2c", zero: "#5b5d76", volume: "#3a3c54", shade: "#a07bff", entry: "#ffffff", exit: "#ffb14a", tip: "#1b1c2a", label: "#0a0b12d9" },
  light: { surface: "rgba(0,0,0,0)", up: "#0a8f7c", down: "#d4452f", line: "#1878d1", equity: "#6d3be0", pale: "#66647c", text: "#14121f", muted: "#595870", grid: "#e8e6f1", zero: "#908ea5", volume: "#cbc8dc", shade: "#6d3be0", entry: "#14121f", exit: "#9a6000", tip: "#ffffff", label: "#ffffffd9" },
};
export const FONT = { family: '"Geist Variable", system-ui, sans-serif', size: 13 };

/** Bars are drawn on an index axis so nights and weekends leave no gaps. Bar i spans i±0.5. */
export function fillIndex(ts: number[], bar: number, t: number): number {
  let lo = 0, hi = ts.length;
  while (lo < hi) { const m = (lo + hi) >> 1; if ((ts[m] ?? 0) <= t) lo = m + 1; else hi = m; }
  if (lo === 0) return -0.5;
  return lo - 1 - 0.5 + Math.min(1, (t - (ts[lo - 1] ?? 0)) / bar);
}
/** About `count` labels for the visible range; a date replaces the time where the day changes. */
export function ticks(ts: number[], bar: number, a: number, b: number, count: number) {
  const from = Math.max(0, Math.ceil(a)), to = Math.min(ts.length - 1, Math.floor(b)), step = Math.max(1, Math.round((to - from) / count));
  const vals: number[] = [], text: string[] = [];
  let day = "";
  for (let i = from; i <= to; i += step) {
    const t = ts[i]!, d = shortDate(t);
    vals.push(i);
    text.push(bar >= 86400 ? d : d !== day ? `${time(t)}<br>${d}` : time(t));
    day = d;
  }
  return { tickvals: vals, ticktext: text };
}
