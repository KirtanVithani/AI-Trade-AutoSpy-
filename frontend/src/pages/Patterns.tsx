import { useEffect } from "react";
import { Link, useLocation } from "react-router-dom";
import AnalyseAll from "../components/AnalyseAll";
import { Loading, Problem, Section } from "../components/ui";
import { useApi } from "../lib/api";
import { num, pct, pnl, tone } from "../lib/format";
import type { Dashboard } from "../lib/types";

interface Ml {
  edge: { status: string; message: string; trades: number; tested?: number; note?: string | null; models?: { model: string; auc: number; auc_lo: number; auc_hi: number; usable: boolean }[]; drivers?: { name: string }[] };
  unusual: { status: string; needed?: number; items: { trade_id: number; symbol: string; why: { name: string; direction: string }[] }[] };
}
export default function Patterns() {
  const { data: d, error, reload } = useApi<Dashboard>("/dashboard"), { data: ml, error: mlError } = useApi<Ml>("/ml"), { hash } = useLocation();
  useEffect(() => { if (d && hash) document.getElementById(hash.slice(1))?.scrollIntoView(); }, [d, hash]);
  if (error) return <Problem>{error}</Problem>;
  if (!d) return <Loading />;
  const missing = d.coverage.closed - d.coverage.analysed;
  return (
    <>
      <h1>Patterns</h1>
      <p className="mt-2 max-w-[68ch] text-soft">Each check is a fixed rule applied to your entries and the candles. It sees behaviour, not feelings, so treat words like FOMO and revenge as questions to ask yourself.</p>
      <div className="mt-4"><AnalyseAll missing={missing} onDone={reload} /></div>
      <div className="panel mt-5 px-4 sm:px-5">
        {!d.patterns.length && <p className="py-4">No check has flagged any trade so far.</p>}
        {d.patterns.map((p) => (
          <article key={p.code} id={p.code} className="scroll-mt-4 border-t border-rule first:border-0 py-5 target:bg-act/10 grid md:grid-cols-[1fr_16rem] gap-x-8 gap-y-3">
            <div><h2>{p.title}</h2><p className="text-soft max-w-[65ch]">{p.rule}</p>
              <p className="mt-2">Trades: {p.trade_ids.slice(0, 24).map((i) => <Link key={i} className="link mr-2 inline-block" to={`/trades/${i}`}>#{i}</Link>)}{p.trade_ids.length > 24 && `and ${p.trade_ids.length - 24} more`}</p></div>
            <div><p className={`text-2xl font-semibold ${tone(p.net)}`}>{pnl(p.net)}</p><p className="text-soft">{p.count} {p.count === 1 ? "trade" : "trades"} ({pct(p.share)}), {pct(p.win_rate)} won. Average {pnl(p.average)}{p.by_result ? ". This check looks at how the trade ended, so its result is expected." : `, against ${pnl(p.average_other)} for the rest.`}{p.if_obeyed != null && ` Obeying the stop would have changed the total by ${pnl(p.if_obeyed)} before fees.`}{!p.recurring && " Too few to call a habit."}</p></div>
          </article>))}
      </div>
      <Section title="Can your entries predict your results?" note="Two models learn from your older trades and are tested on newer ones they have not seen.">
        <Problem>{mlError}</Problem>
        {!ml && !mlError && <Loading what="Testing models on your trades" />}
        {ml && <><p className="max-w-[68ch] font-medium">{ml.edge.message}</p>
          {ml.edge.models && <div className="overflow-x-auto mt-3 max-w-2xl"><table className="w-full"><thead><tr className="border-b border-rule"><th className="py-1.5">Model</th><th className="text-right px-3">Ranking skill (AUC)</th><th className="text-right px-3">Plausible range</th><th className="text-right">Beats guessing</th></tr></thead><tbody>{ml.edge.models.map((m) => <tr key={m.model} className="border-b border-rule"><td className="py-1.5">{m.model}</td><td className="text-right px-3">{num(m.auc)}</td><td className="text-right px-3">{num(m.auc_lo)} to {num(m.auc_hi)}</td><td className="text-right">{m.usable ? "Yes" : "No"}</td></tr>)}</tbody></table><p className="text-sm text-soft mt-1">0.50 is a coin toss. Tested on {ml.edge.tested} of {ml.edge.trades} trades.</p></div>}
          {!!ml.edge.drivers?.length && <p className="mt-3">What mattered most: {ml.edge.drivers.map((x) => x.name.toLowerCase()).join(", ")}.</p>}
          {ml.edge.note && <p className="text-sm text-soft mt-2">{ml.edge.note}</p>}</>}
      </Section>
      {ml && <Section title="Trades unlike your others" note="Unusual is not the same as bad. These are worth a second look.">
        {ml.unusual.items.length ? <ul>{ml.unusual.items.map((u) => <li key={u.trade_id} className="border-t border-rule first:border-0 py-2"><Link className="link" to={`/trades/${u.trade_id}`}>#{u.trade_id} {u.symbol}</Link> <span className="text-soft">stands out for: {u.why.map((w) => `${w.name.toLowerCase()} (${w.direction})`).join(", ")}</span></li>)}</ul> : <p>{ml.unusual.status === "not_enough" ? `Needs at least ${ml.unusual.needed} closed trades.` : "Nothing stands out."}</p>}</Section>}
    </>
  );
}
