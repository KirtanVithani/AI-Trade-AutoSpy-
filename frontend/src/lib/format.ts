const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 });
const inr2 = new Intl.NumberFormat("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const none = "–";

/** U+2060 keeps a sign attached to its amount when a line wraps. */
export const rupees = (v: number | null | undefined, exact = false) =>
  v == null ? none : `${v < 0 ? "−\u2060" : ""}₹${(exact ? inr2 : inr).format(Math.abs(v))}`;
/** P&L always carries a sign, so colour is never the only cue. */
export const pnl = (v: number | null | undefined, exact = false) => (v == null ? none : `${v > 0 ? "+\u2060" : ""}${rupees(v, exact)}`);
export const num = (v: number | null | undefined, d = 2) => (v == null ? none : `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(d)}`);
export const signed = (v: number | null | undefined, d = 2) => (v == null ? none : `${v > 0 ? "+" : ""}${num(v, d)}`);
export const pct = (v: number | null | undefined, d = 0) => (v == null ? none : `${num(100 * v, d)}%`);
export const price = (v: number | null | undefined) => (v == null ? none : inr2.format(v));
export const tone = (v: number | null | undefined) => (v == null || v === 0 ? "" : v > 0 ? "text-gain" : "text-loss");

const f = (o: Intl.DateTimeFormatOptions) => new Intl.DateTimeFormat("en-IN", { timeZone: "Asia/Kolkata", hourCycle: "h23", ...o });
const dDate = f({ day: "numeric", month: "short", year: "numeric" }), dShort = f({ day: "numeric", month: "short" }), dTime = f({ hour: "2-digit", minute: "2-digit" }), dSec = f({ hour: "2-digit", minute: "2-digit", second: "2-digit" });
export const date = (ts: number) => dDate.format(ts * 1000);
export const shortDate = (ts: number) => dShort.format(ts * 1000);
export const time = (ts: number) => dTime.format(ts * 1000);
export const timeSec = (ts: number) => dSec.format(ts * 1000);
export const dateTime = (ts: number) => `${shortDate(ts)}, ${time(ts)}`;
/** Epoch to the value a datetime-local input expects, in IST wherever the computer is. */
export const toLocalInput = (ts: number) => new Date((ts + 19800) * 1000).toISOString().slice(0, 19);

export function duration(s: number | null | undefined) {
  if (s == null) return none;
  if (s < 60) return `${s} s`;
  if (s < 7200) return `${Math.round(s / 60)} min`;
  if (s < 172800) return `${(s / 3600).toFixed(1)} h`;
  return `${Math.round(s / 86400)} days`;
}
export function evidence(v: number | string | boolean, unit: string) {
  if (typeof v === "boolean") return v ? "yes" : "no";
  if (typeof v === "string") return v;
  switch (unit) {
    case "INR": return rupees(v, true);
    case "%": return `${num(v, 1)}%`;
    case "R": return `${num(v)}R`;
    case "x": return `${num(v)}x`;
    case "ATR": return `${num(v, 1)} ATR`;
    case "min": return duration(Math.round(v * 60));
    case "count": return `${v}`;
    default: return num(v);
  }
}
