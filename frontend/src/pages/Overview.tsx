import { Link } from "react-router-dom";
import AnalyseAll from "../components/AnalyseAll";
import Bars from "../components/Bars";
import Coach from "../components/Coach";
import EquityChart from "../components/EquityChart";
import Metric, { Range, Spark } from "../components/Metric";
import { Loading, Notice, Problem, Section } from "../components/ui";
import { api, useAction, useApi } from "../lib/api";
import { num, pct, pnl, rupees, tone } from "../lib/format";
import type { Dashboard } from "../lib/types";

export default function Overview() {
  const { data: d, error, reload } = useApi<Dashboard>("/dashboard"), demo = useAction();
  if (error) return <Problem>{error}</Problem>;
  if (!d) return <Loading />;
  const s = d.stats;
  if (!s.trades) return (
    <div className="max-w-[62ch]">
      <h1>{d.open_trades ? "No closed trades yet" : "Find out what your trades are telling you"}</h1>
      <p className="mt-3 text-lg">Enter a trade. The app rebuilds the market around it from historical candles, measures what happened, and shows the evidence for each mistake.</p>
      <div className="flex flex-wrap gap-3 mt-6"><Link className="btn" to="/trades/new">Add your first trade</Link><button className="btn-quiet" disabled={demo.busy} onClick={() => demo.run(async () => { await api("/demo", "POST"); await reload(); })}>{demo.busy ? "Loading sample data…" : "Explore with sample data"}</button></div>
      <Problem>{demo.error}</Problem>
      <p className="mt-6 text-soft">Everything stays on this computer. To download real candles, <Link className="link" to="/settings">connect Upstox</Link>.</p>
    </div>
  );
  const worst = d.patterns.find((p) => p.recurring && !p.by_result && p.net < 0), u = d.uncertainty, missing = d.coverage.closed - d.coverage.analysed;
  const reach = u ? 1.1 * Math.max(Math.abs(u.mean_lo), Math.abs(u.mean_hi)) : 1;
  return (
    <>
      <h1 className="max-w-[42ch]">{s.trades} closed trades {s.net < 0 ? "lost" : s.net > 0 ? "made" : "broke even at"} {rupees(Math.abs(s.net))} after fees{worst ? `. ${worst.title}: ${worst.count} trades, ${pnl(worst.net)}.` : "."}</h1>
      <p className="mt-3 max-w-[70ch] text-soft">
        {u ? (u.mean_lo < 0 && u.mean_hi > 0 ? `The average trade is ${pnl(s.expectancy)}, but with this many trades the true average could plausibly be anywhere from ${pnl(u.mean_lo)} to ${pnl(u.mean_hi)}. That is not enough to say whether the approach makes or loses money.`
          : `The average trade is ${pnl(s.expectancy)}, and the plausible range (${pnl(u.mean_lo)} to ${pnl(u.mean_hi)}) stays on one side of zero.`)
          : "Fewer than 20 closed trades: treat every figure here as provisional."}
      </p>
      {d.has_demo && <Notice>This includes sample trades on synthetic prices. <button className="link" disabled={demo.busy} onClick={() => demo.run(async () => { await api("/demo", "DELETE"); await reload(); })}>Remove sample data</button><Problem>{demo.error}</Problem></Notice>}
      <dl className="grid grid-cols-2 xl:grid-cols-4 gap-3 sm:gap-4 mt-6">
        <Metric hue="blue" icon="M3 14l4.5-5 3.5 3 6-7" label="Net result" value={pnl(s.net)} tone={tone(s.net)} note={`${s.trades} closed trades`}><Spark values={[0, ...s.equity]} /></Metric>
        <Metric hue="violet" icon="M10 2.5a7.5 7.5 0 1 0 0 15 7.5 7.5 0 0 0 0-15M10 6.5a3.5 3.5 0 1 0 0 7 3.5 3.5 0 0 0 0-7" label="Win rate" value={pct(s.win_rate)} note={`Likely ${pct(s.win_rate_lo)} to ${pct(s.win_rate_hi)}`}><Range lo={s.win_rate_lo} hi={s.win_rate_hi} at={s.win_rate} mark={0.5} min={0} max={1} /></Metric>
        <Metric hue="green" icon="M4 16V9M10 16V4M16 16v-5" label="Average trade" value={pnl(s.expectancy)} tone={tone(s.expectancy)} note={s.expectancy_r == null ? "After fees" : `${num(s.expectancy_r)}R after fees`}>{u && <Range lo={u.mean_lo} hi={u.mean_hi} at={s.expectancy} mark={0} min={-reach} max={reach} />}</Metric>
        <Metric hue="orange" icon="M3 5l5 5 3-3 6 7M17 9.5V14h-4.5" label="Largest drawdown" value={rupees(s.max_drawdown)} note={s.max_drawdown_pct == null ? "From a previous high" : `${num(s.max_drawdown_pct, 1)}% down from the high`}><Spark values={[0, ...s.drawdown.map((v) => -v)]} /></Metric>
      </dl>
      <div className="grid lg:grid-cols-[1fr_20rem] gap-4 mt-4">
        <div className="min-w-0"><EquityChart stats={s} /></div>
        <Coach d={d} />
      </div>
      <div className="panel mt-4 px-4 sm:px-5 grid sm:grid-cols-2 lg:grid-cols-3 gap-x-8 py-2">
        {([["Profit factor", num(s.profit_factor), "Money won for each rupee lost"], ["Win size to loss size", num(s.payoff), `${rupees(s.avg_win)} against ${rupees(s.avg_loss)}`], u && ["Bad-luck drawdown", rupees(u.dd_p95), "Reshuffled, 1 in 20 runs is worse"],
          ["Longest winning streak", s.max_win_streak, "Trades in a row"], ["Longest losing streak", s.max_loss_streak, "Trades in a row"], ["Open trades", d.open_trades, "Not counted above"]] as const).map((r) => r && (
          <div key={r[0]} className="flex justify-between gap-4 py-2.5"><span>{r[0]}<span className="block text-sm text-soft">{r[2]}</span></span><span className="font-semibold text-lg">{r[1]}</span></div>))}
      </div>
      <Section title="What keeps happening" note="How trades with each pattern did compared with the rest. This shows what goes together, not proof of cause. Patterns picked by how the trade ended have no comparison." action={<AnalyseAll missing={missing} onDone={reload} watch={d.has_demo} />}>
        {d.patterns.length ? (
          <div className="overflow-x-auto"><table className="w-full">
            <thead><tr className="border-b border-rule"><th className="py-1.5 pr-3">Pattern</th><th className="text-right px-3">Trades</th><th className="text-right px-3">Net</th><th className="text-right px-3 hidden sm:table-cell">Average with it</th><th className="text-right pl-3 hidden sm:table-cell">Average without</th></tr></thead>
            <tbody>{d.patterns.map((p) => (
              <tr key={p.code} className="border-b border-rule last:border-0"><td className="py-2 pr-3"><Link className="link" to={`/patterns#${p.code}`}>{p.title}</Link></td><td className="text-right px-3">{p.count}</td><td className={`text-right px-3 font-medium ${tone(p.net)}`}>{pnl(p.net)}</td><td className="text-right px-3 hidden sm:table-cell">{pnl(p.average)}</td><td className="text-right pl-3 hidden sm:table-cell">{p.by_result ? "–" : pnl(p.average_other)}</td></tr>
            ))}</tbody></table></div>
        ) : <p className="text-soft">No check has flagged any trade so far.</p>}
      </Section>
      <div className="grid lg:grid-cols-2 gap-x-4">
        <Section title="By strategy"><Bars head="Strategy" rows={d.by_strategy} /></Section>
        <Section title="By entry hour"><Bars head="Hour (IST)" rows={d.by_hour} name={(k) => `${String(k).padStart(2, "0")}:00`} /></Section>
        <Section title="By instrument"><Bars head="Instrument" rows={d.by_symbol.length > 10 ? [...d.by_symbol.slice(0, 5), ...d.by_symbol.slice(-5)] : d.by_symbol} /></Section>
        <Section title="By weekday"><Bars head="Day" rows={d.by_weekday} name={(k) => ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"][Number(k)] ?? ""} /></Section>
      </div>
    </>
  );
}
