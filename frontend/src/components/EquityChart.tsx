import { useMemo } from "react";
import { FONT, PAINT } from "../lib/chart";
import { pnl, rupees, shortDate } from "../lib/format";
import { useTheme } from "../lib/theme";
import type { Dashboard } from "../lib/types";
import Plot, { axis } from "./Plot";

/** Running result above, distance below the previous high underneath. */
export default function EquityChart({ stats }: { stats: Dashboard["stats"] }) {
  const c = PAINT[useTheme()];
  const { data, layout } = useMemo(() => {
    const x = [0, ...stats.equity.map((_, i) => i + 1)], eq = [0, ...stats.equity], dd = [0, ...stats.drawdown.map((v) => -v)], n = stats.equity.length;
    const text = x.map((i) => (i ? `Trade ${i} of ${n}, ${shortDate(stats.equity_ts[i - 1]!)}<br>Total ${pnl(eq[i])}<br>Below high ${rupees(-dd[i]!)}` : "Start"));
    const step = Math.max(1, Math.ceil(n / 7)), tv = stats.equity_ts.map((_, i) => i + 1).filter((i) => i % step === 1 || step === 1);
    return {
      data: [
        { type: "scatter", mode: "lines", x, y: eq, line: { color: c.equity, width: 2.5 }, fill: "tozeroy", fillgradient: { type: "vertical", colorscale: [[0, `${c.equity}10`], [1, `${c.equity}73`]] }, text, hovertemplate: "%{text}<extra></extra>" },
        { type: "scatter", mode: "lines", x, y: dd, yaxis: "y2", line: { color: c.muted, width: 1.5 }, fill: "tozeroy", fillcolor: `${c.muted}38`, hoverinfo: "skip" },
      ],
      layout: {
        hovermode: "x", margin: { l: 8, r: 8, t: 30, b: 8 },
        xaxis: { ...axis(c), showgrid: false, tickvals: tv, ticktext: tv.map((i) => shortDate(stats.equity_ts[i - 1]!)), range: [0, n + 0.5], showspikes: true, spikemode: "across", spikethickness: 1, spikecolor: c.zero, spikedash: "solid" },
        yaxis: { ...axis(c), domain: [0.38, 1], tickprefix: "₹", tickformat: ",.0f", zeroline: true, zerolinecolor: c.zero, nticks: 5 },
        yaxis2: { ...axis(c), domain: [0, 0.25], tickprefix: "₹", tickformat: ",.0f", nticks: 3 },
        annotations: [["Running result after fees", 1.02], ["Below the previous high", 0.26]].map(([t, y]) => ({ text: t, x: 0, y, xref: "paper", yref: "paper", xanchor: "left", yanchor: "bottom", showarrow: false, font: { ...FONT, color: c.text } })),
      },
    };
  }, [stats, c]);
  return <div className="panel p-3 sm:p-4 h-full"><Plot data={data} layout={layout} height={390} label={`Running result across ${stats.trades} trades, ending at ${pnl(stats.net)}. Largest drop from a high: ${rupees(stats.max_drawdown)}.`} /></div>;
}
