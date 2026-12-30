import { useMemo, useState } from "react";
import { useApi } from "../lib/api";
import { fillIndex, FONT, PAINT, ticks } from "../lib/chart";
import { date, price, time } from "../lib/format";
import { useTheme } from "../lib/theme";
import type { Autopsy, ChartData, Trade } from "../lib/types";
import Plot, { axis } from "./Plot";
import { Loading, Problem } from "./ui";

const name = (m: number) => (m === 1440 ? "Daily" : m === 60 ? "1 hour" : `${m} min`);

export default function TradeChart({ trade, autopsy, version }: { trade: Trade; autopsy: Autopsy | null; version: number }) {
  const [tf, setTf] = useState(0), [lines, setLines] = useState(true);
  const p = PAINT[useTheme()];
  const { data, error } = useApi<ChartData>(`/trades/${trade.id}/chart?minutes=${tf}&v=${version}`);
  const c = data?.candles;
  const plot = useMemo(() => {
    if (!c || !data) return null;
    const bar = data.minutes * 60, n = c.ts.length, x = c.ts.map((_, i) => i), fills = trade.fills ?? [];
    const at = (t: number) => fillIndex(c.ts, bar, t);
    const first = at(trade.opened_ts), last = trade.closed_ts ? at(trade.closed_ts) : n - 0.5, pad = Math.max(18, (last - first) * 0.6);
    const view: [number, number] = [Math.max(-0.5, first - pad), Math.min(n + 1, last + pad)];
    const seen = c.ts.map((_, i) => i).filter((i) => i >= view[0] && i <= view[1]);
    const levels = [trade.stop_loss, trade.target, ...fills.map((f) => f.price)].filter((v): v is number => v != null);
    const lo = Math.min(...seen.map((i) => c.low[i]!), ...levels), hi = Math.max(...seen.map((i) => c.high[i]!), ...levels), room = (hi - lo) * (autopsy?.trusted ? 0.14 : 0.08);
    const hover = c.ts.map((t, i) => `${date(t)}${bar < 86400 ? ` ${time(t)}` : ""}<br>Open ${price(c.open[i])}  High ${price(c.high[i])}<br>Low ${price(c.low[i])}  Close ${price(c.close[i])}<br>Volume ${c.volume[i]!.toLocaleString("en-IN")}`);
    const line = (y: (number | null)[], label: string, color: string, dash?: string) => ({ type: "scatter", mode: "lines", x, y, name: label, line: { color, width: 1.5, dash }, hoverinfo: "skip" });
    const long = trade.direction === "LONG";
    const marks = (kind: "ENTRY" | "EXIT") => {
      const fs = fills.filter((f) => f.kind === kind), buy = (kind === "ENTRY") === long;
      return { type: "scatter", mode: "markers", x: fs.map((f) => at(f.ts)), y: fs.map((f) => f.price), name: kind === "ENTRY" ? "Entry" : "Exit",
        marker: { symbol: buy ? "triangle-up" : "triangle-down", size: 15, color: kind === "ENTRY" ? p.entry : p.exit, line: { color: p.label.slice(0, 7), width: 2 } },
        text: fs.map((f) => `${kind === "ENTRY" ? "Entry" : "Exit"} (${buy ? "bought" : "sold"} ${f.qty}) at ${price(f.price)}<br>${date(f.ts)} ${time(f.ts)}`), hovertemplate: "%{text}<extra></extra>" };
    };
    const traces: unknown[] = [
      { type: "candlestick", x, open: c.open, high: c.high, low: c.low, close: c.close, increasing: { line: { color: p.up, width: 1 }, fillcolor: p.up }, decreasing: { line: { color: p.down, width: 1 }, fillcolor: p.down }, hoverinfo: "skip", name: "Price" },
      // Invisible points carry the tooltip, which candlestick traces format poorly.
      { type: "scatter", mode: "markers", x, y: c.close, marker: { size: 14, opacity: 0 }, text: hover, hovertemplate: "%{text}<extra></extra>", name: "" },
      { type: "bar", x, y: c.volume, yaxis: "y2", marker: { color: p.volume }, hoverinfo: "skip", name: "Volume" },
    ];
    if (lines && data.overlays) {
      traces.push(line(data.overlays.ema20, "20 EMA", p.line), line(data.overlays.ema50, "50 EMA", p.line, "dot"));
      if (data.overlays.vwap) traces.push(line(data.overlays.vwap, "VWAP", p.pale, "dash"));
    }
    const x2 = autopsy?.trusted ? autopsy.excursion : null, extreme = (t: number | null, y: number | null, text: string) =>
      t && y ? [{ x: at(t + 30), y, text, showarrow: true, arrowhead: 0, arrowcolor: p.muted, ax: 0, ay: (text.startsWith("Best") === long ? -1 : 1) * 34, font: { ...FONT, color: p.text }, bgcolor: p.label }] : [];
    traces.push(marks("ENTRY"), marks("EXIT"));
    const level = (y: number | null, text: string, color: string) => y == null ? null : { shape: { type: "line", x0: first, x1: Math.max(last, view[1]), y0: y, y1: y, line: { color, width: 1.5, dash: "dash" } }, note: { x: 1, xref: "paper", xanchor: "right", y, text: `${text} ${price(y)}`, showarrow: false, yanchor: "bottom", font: { ...FONT, color: p.text }, bgcolor: p.label } };
    const lv = [level(trade.stop_loss, "Stop", p.down), level(trade.target, "Target", p.up)].filter((v) => v !== null);
    const count = Math.max(3, Math.min(9, Math.floor(window.innerWidth / 150)));
    const layout = {
      dragmode: "pan", hovermode: "closest",
      xaxis: { ...axis(p), fixedrange: false, range: view, rangeslider: { visible: false }, showgrid: false, ...ticks(c.ts, bar, ...view, count) },
      yaxis: { ...axis(p), fixedrange: false, side: "right", domain: [0.2, 1], range: [lo - room, hi + room], tickformat: ",.2f" },
      yaxis2: { ...axis(p), domain: [0, 0.15], showticklabels: false, showgrid: false },
      shapes: [{ type: "rect", x0: first, x1: last, y0: 0, y1: 1, yref: "paper", fillcolor: p.shade, opacity: 0.09, line: { width: 0 }, layer: "below" }, ...lv.map((l) => l.shape)],
      annotations: [...lv.map((l) => l.note), ...(x2 && x2.mae < 0 ? extreme(x2.mae_ts, x2.worst_price, "Worst point") : []), ...(x2 && x2.mfe > 0 ? extreme(x2.mfe_ts, x2.best_price, "Best point") : [])],
    };
    return { traces, layout, onRange: (a: number, b: number) => { const t = ticks(c.ts, bar, a, b, count); return { "xaxis.tickvals": t.tickvals, "xaxis.ticktext": t.ticktext }; } };
  }, [c, data, trade, lines, autopsy, p]);

  if (error) return <Problem>{error}</Problem>;
  return (
    <figure className="panel p-3 sm:p-4">
      <div className="flex flex-wrap items-center gap-x-5 gap-y-2 px-1 pb-2 text-sm">
        <div role="group" aria-label="Candle size" className="flex flex-wrap">
          {data?.options.map((m) => (
            <button key={m} onClick={() => setTf(m)} aria-pressed={m === data.minutes} className={`px-2.5 min-h-9 rounded-full ${m === data.minutes ? "bg-raised font-medium" : "text-soft hover:text-ink"}`}>{name(m)}</button>
          ))}
        </div>
        <label className="flex items-center gap-2 cursor-pointer"><input type="checkbox" checked={lines} onChange={(e) => setLines(e.target.checked)} />Averages and VWAP</label>
        <figcaption className="flex flex-wrap gap-x-4 gap-y-1 sm:ml-auto text-soft">
          <span><b style={{ color: p.entry }}>▲</b> Entry</span><span><b style={{ color: p.exit }}>▲</b> Exit</span>
          {lines && <><span><i className="inline-block w-5 border-t-2 align-middle" style={{ borderColor: p.line }} /> 20 EMA</span><span><i className="inline-block w-5 border-t-2 border-dotted align-middle" style={{ borderColor: p.line }} /> 50 EMA</span>{data?.overlays?.vwap && <span><i className="inline-block w-5 border-t-2 border-dashed align-middle" style={{ borderColor: p.pale }} /> VWAP</span>}</>}
        </figcaption>
      </div>
      {!data ? <div style={{ height: 460 }}><Loading what="Loading candles" /></div> : plot ? (
        <Plot data={plot.traces} layout={plot.layout} height={460} onRange={plot.onRange} label={`Candlestick chart of ${trade.instrument.symbol} around this ${trade.direction.toLowerCase()} trade, with entries, exits, stop and target marked`} />
      ) : <p className="p-6 max-w-[60ch]">No candles are saved for this trade. Run the autopsy to download them.</p>}
    </figure>
  );
}
