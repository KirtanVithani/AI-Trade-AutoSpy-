import { pct, pnl, tone } from "../lib/format";
import type { Group } from "../lib/types";

/** Signed bars around a shared zero line. The numbers are printed, so the bar is a second cue. */
export default function Bars({ rows, name = (k) => String(k), head }: { rows: Group[]; name?: (k: Group["key"]) => string; head: string }) {
  const lo = Math.min(0, ...rows.map((r) => r.net)), hi = Math.max(0, ...rows.map((r) => r.net)), span = hi - lo || 1, zero = (-lo / span) * 100;
  return (
    <table className="w-full">
      <thead><tr className="border-b border-rule"><th className="py-1.5 pr-2">{head}</th><th className="text-right px-2">Trades</th><th className="text-right px-2">Won</th><th className="text-right px-2">Net</th><th className="w-[34%] hidden sm:table-cell"><span className="sr-only">Net as a bar</span></th></tr></thead>
      <tbody>{rows.map((r) => (
        <tr key={r.key} className="border-b border-rule last:border-0">
          <td className="py-1.5 pr-2 whitespace-nowrap">{name(r.key)}</td><td className="text-right px-2">{r.trades}</td><td className="text-right px-2">{pct(r.win_rate)}</td><td className={`text-right px-2 font-medium whitespace-nowrap ${tone(r.net)}`}>{pnl(r.net)}</td>
          <td className="hidden sm:table-cell"><div className="relative h-3" aria-hidden><i className="absolute inset-y-[-4px] w-px bg-edge" style={{ left: `${zero}%` }} /><i className={`absolute h-full ${r.net < 0 ? "rounded-l-full bg-linear-to-l from-loss/45 to-loss" : "rounded-r-full bg-linear-to-r from-gain/45 to-gain"}`} style={{ left: `${r.net < 0 ? zero - (-r.net / span) * 100 : zero}%`, width: `${(Math.abs(r.net) / span) * 100}%` }} /></div></td>
        </tr>
      ))}</tbody>
    </table>
  );
}
