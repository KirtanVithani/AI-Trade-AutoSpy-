import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Blocks, Checked } from "../components/Answer";
import TradeChart from "../components/TradeChart";
import { Chip, EvidenceList, Loading, Notice, Problem, Readings, Section } from "../components/ui";
import { api, useAction, useApi } from "../lib/api";
import { date, dateTime, duration, num, pct, pnl, price, rupees, signed, time, timeSec, tone } from "../lib/format";
import { useLive } from "../lib/live";
import type { Ctx, Report, Settings, Trade, View } from "../lib/types";

const SEV = { high: ["bad", "Serious"], medium: ["warn", "Worth fixing"], low: ["plain", "Minor"] } as const;
const REASON: Record<string, string> = { stop: "Stopped out", target: "Reached the target", end: "Neither level traded" };

function Conditions({ c }: { c: Ctx }) {
  return <Readings rows={[
    [`Trend, ${c.timeframe_minutes === 60 ? "hourly" : c.timeframe_minutes >= 1440 ? "daily" : `${c.timeframe_minutes}-minute`}`, `${c.trend}${c.adx != null ? ` (ADX ${num(c.adx, 0)})` : ""}`],
    ["Momentum, RSI", num(c.rsi, 0)],
    ["Volatility", `${c.volatility ?? "unknown"} (ATR ${num(c.atr_pct_of_price)}%)`],
    c.vwap_distance_atr != null && ["Distance from VWAP", `${signed(c.vwap_distance_atr, 1)} ATR`],
    ["Previous six bars moved", `${signed(c.runup_atr, 1)} ATR`],
    c.session_position != null && ["Place in day's range", pct(c.session_position), "0% is the low so far, 100% the high"],
    c.relative_volume != null && ["Volume against average", `${num(c.relative_volume, 1)}x`],
    c.gap_pct != null && ["Opening gap", `${signed(c.gap_pct)}%`],
    (c.breaks_20bar_high || c.breaks_20bar_low) && ["20-bar range", c.breaks_20bar_high ? "broke above" : "broke below"],
    c.patterns.length > 0 && ["Candle shape", c.patterns.join(", ")],
  ]} />;
}

export default function TradePage() {
  const { id } = useParams(), nav = useNavigate();
  const t = useApi<Trade>(`/trades/${id}`), v = useApi<View>(`/trades/${id}/autopsy`), r = useApi<Report | null>(`/trades/${id}/report`), s = useApi<Settings>("/settings");
  const run = useAction(), ai = useAction(), del = useAction(), [version, setVersion] = useState(0), [sent, setSent] = useState<string | null>(null), [sure, setSure] = useState(false);
  const live = useLive(t.data?.status === "OPEN" && t.data.instrument.source === "upstox" ? [t.data.instrument.key] : []);
  const examine = useCallback(() => run.run(async () => { v.setData(await api<View>(`/trades/${id}/autopsy`, "POST")); setVersion((x) => x + 1); }), [id, run.run, v.setData]);
  const tried = useRef("");
  const upstoxReady = s.data?.upstox.configured, src = t.data?.instrument.source;
  // Opening an unexamined trade fetches its candles once, if a token is connected.
  useEffect(() => { if (v.data && !v.data.autopsy && upstoxReady && src === "upstox" && tried.current !== id) { tried.current = id!; void examine(); } }, [v.data, upstoxReady, src, id, examine]);

  if (t.error) return <Problem>{t.error}</Problem>;
  if (!t.data) return <Loading />;
  const d = t.data, m = d.metrics, a = v.data?.autopsy, seen = a?.trusted ? a : null, x = seen?.excursion, mark = live.marks[d.id], tick = live.ticks[d.instrument.key];
  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1>{d.instrument.symbol} {d.direction.toLowerCase()}, <span className={tone(m.closed ? m.net : mark?.net)}>{m.closed ? pnl(m.net) : mark?.net != null ? `${pnl(mark.net)} open` : "open"}</span></h1>
          <p className="text-soft mt-1">Trade #{d.id}. {date(d.opened_ts)}, {time(d.opened_ts)}{d.closed_ts ? ` to ${date(d.closed_ts) === date(d.opened_ts) ? time(d.closed_ts) : dateTime(d.closed_ts)}, held ${duration(m.holding_seconds)}` : ""}. {d.strategy || "No strategy recorded"}.{tick && ` Last price ${price(tick.ltp)}.`}{d.is_demo && " Sample trade on synthetic prices."}</p>
        </div>
        <div className="flex gap-2"><Link className="btn-quiet" to={`/trades/${d.id}/edit`}>Edit</Link>
          {sure ? <><button className="btn-quiet !border-loss text-loss" disabled={del.busy} onClick={() => del.run(async () => { await api(`/trades/${d.id}`, "DELETE"); nav("/trades"); })}>Delete for good</button><button className="btn-quiet" onClick={() => setSure(false)}>Keep</button></> : <button className="btn-quiet" onClick={() => setSure(true)}>Delete</button>}</div>
      </div>
      <Problem>{del.error}</Problem>
      <div className="mt-6"><TradeChart trade={d} autopsy={a ?? null} version={version} /></div>
      {run.busy && <p role="status" className="mt-3">Downloading candles and examining the trade…</p>}
      <Problem>{run.error ?? v.error}</Problem>
      {v.data && !a && !run.busy && src !== "manual" && !run.error && <Notice>Market conditions, MAE and MFE need historical candles. {upstoxReady ? <button className="link" onClick={examine}>Download and examine</button> : <Link className="link" to="/settings">Connect Upstox</Link>}</Notice>}
      {src === "manual" && <Notice>This instrument was added by hand, so there is no market data for it.</Notice>}
      {a?.warnings.map((w, i) => <Notice key={i}>{w.text}</Notice>)}
      {a && !a.trusted && <Notice>Because the data does not match your entries, the checks that rely on market data are off for this trade.</Notice>}

      <div className="grid lg:grid-cols-[1fr_21rem] gap-x-5">
        <div className="min-w-0">
          <Section title="Findings">
            {!v.data ? <Loading /> : v.data.findings.length ? <ul className="space-y-4">{v.data.findings.map((f) => (
              <li key={f.code} className="border-t border-rule first:border-0 pt-4 first:pt-0">
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mb-1"><h3>{f.title}</h3><Chip tone={SEV[f.severity][0]}>{SEV[f.severity][1]}</Chip></div><p className="max-w-[65ch]">{f.summary}</p><EvidenceList items={f.evidence} />
                <details className="text-sm mt-1"><summary className="cursor-pointer link">How this was decided</summary><p className="text-soft max-w-[65ch] mt-1">{f.rule} Severity: {f.severity}. Confidence: {f.confidence}.</p></details>
              </li>))}</ul> : <p>None of the checks flagged this trade.{!a && " Market-based checks have not run."}</p>}
            {!!v.data?.strengths.length && <ul className="space-y-4 mt-4">{v.data.strengths.map((f) => <li key={f.title} className="border-t border-rule pt-4"><div className="flex flex-wrap items-center gap-3"><h3>{f.title}</h3><Chip tone="good">Went right</Chip></div><EvidenceList items={f.evidence} /></li>)}</ul>}
          </Section>

          {!!a?.scenarios.length && <Section title="What if" note={`Replayed on the ${a.timeframe === "minutes/1" ? "one-minute" : a.timeframe === "days/1" ? "daily" : "15-minute"} candles after your ${d.fills!.filter((f) => f.kind === "ENTRY").length > 1 ? "last entry" : "entry"}, before fees. If a candle holds both levels, the stop is assumed to come first.`}>
            <div className="overflow-x-auto"><table className="w-full"><thead><tr className="border-b border-rule"><th className="py-1.5 pr-3">Instead</th><th className="px-3">Outcome</th><th className="px-3 text-right">Result</th><th className="pl-3 text-right">Difference</th></tr></thead>
              <tbody><tr className="border-b border-rule"><td className="py-2 pr-3">What you did</td><td className="px-3">Exited at {price(m.avg_exit)}</td><td className="px-3 text-right">{pnl(m.gross)}</td><td /></tr>
                {a.scenarios.map((z) => <tr key={z.code} className="border-b border-rule"><td className="py-2 pr-3">{z.label}</td><td className="px-3">{z.code === "hold" ? `Closed at ${price(z.price)}` : z.reason === "end" && z.code === "stop_only" ? "Stop never traded, no change" : `${REASON[z.reason]} at ${price(z.price)}`}{z.ambiguous && " (order unclear)"}</td><td className="px-3 text-right">{pnl(z.gross)}</td><td className={`pl-3 text-right font-medium ${tone(z.difference)}`}>{z.difference === 0 ? "none" : pnl(z.difference)}</td></tr>)}
              </tbody></table></div></Section>}

          <Section title="AI review" note={s.data ? s.data.ai.leaves_device ? "Sends the calculated facts below to your chosen provider. Raw candles are never sent." : "Runs on this computer through Ollama." : undefined}
            action={<button className="btn" disabled={ai.busy} onClick={() => ai.run(async () => r.setData(await api<Report>(`/trades/${id}/report`, "POST")))}>{ai.busy ? "Writing and checking…" : r.data ? "Write it again" : "Write a review"}</button>}>
            <Problem>{ai.error}</Problem>
            {r.data?.outdated && <Notice>The trade changed after this review was written.</Notice>}
            {r.data ? <><Blocks blocks={r.data.blocks} evidence={r.data.evidence} /><Checked v={r.data.verification} model={r.data.model} /></>
              : v.data && <><p className="text-soft mb-4">Until then, this is the app's own summary, written from the findings without AI.</p><Blocks blocks={v.data.written} /></>}
            <p className="mt-4 text-sm"><button className="link" aria-expanded={!!sent} onClick={async () => setSent(sent ? null : (await api<{ prompt: string }>(`/trades/${id}/report/preview`)).prompt)}>{sent ? "Hide what the AI receives" : "See exactly what the AI receives"}</button></p>
            {sent && <pre className="text-sm bg-field border border-rule rounded-xl p-3 mt-2 whitespace-pre-wrap max-h-96 overflow-auto" tabIndex={0}>{sent}</pre>}
          </Section>
          {d.journal && <Section title="Your notes"><p className="whitespace-pre-wrap max-w-[65ch]">{d.journal}</p></Section>}
        </div>

        <aside className="min-w-0">
          <Section title="Measurements"><Readings rows={[
            ["Before fees", <span className={tone(m.gross)}>{pnl(m.gross, true)}</span>], ["Fees", rupees(m.fees, true)],
            ["Return on money used", m.return_pct == null ? "–" : `${signed(m.return_pct)}%`],
            ["Risk at the stop", rupees(m.risk)], ["Result in R", m.r_multiple == null ? "–" : `${signed(m.r_multiple)}R`], ["Planned reward to risk", num(m.planned_rr)],
            x && ["Worst open loss (MAE)", <span className={tone(x.mae)}>{pnl(x.mae)}</span>, x.mae_possible < x.mae - 0.5 ? `Up to ${pnl(x.mae_possible)} if the entry and exit candles count` : undefined],
            x && ["Best open profit (MFE)", <span className={tone(x.mfe)}>{pnl(x.mfe)}</span>, x.mfe_possible > x.mfe + 0.5 ? `Up to ${pnl(x.mfe_possible)} if the entry and exit candles count` : undefined],
            x?.exit_efficiency != null && ["Kept of the best profit", pct(x.exit_efficiency)],
            seen?.after_exit && seen.after_exit.bars > 0 && [`Next ${duration(seen.after_exit.minutes * 60)} after exit`, `${price(seen.after_exit.favourable)} for, ${price(seen.after_exit.adverse)} against`, "Furthest price moved per unit"],
            a?.sizing && ["Risk share of capital", `${num(a.sizing.risk_pct_of_capital)}%`], a?.sizing && ["Size that fits your limit", a.sizing.qty.toLocaleString("en-IN"), `You took ${a.sizing.actual_qty.toLocaleString("en-IN")}`],
            d.emotion && ["Mood before entry", d.emotion],
          ]} /></Section>
          {seen?.context.entry && <Section title="Market at entry" note="Only candles that had closed before you entered."><Conditions c={seen.context.entry} />
          {seen.context.daily && <Readings rows={[["Daily trend before entry", seen.context.daily.trend], ["Daily RSI", num(seen.context.daily.rsi, 0)], seen.context.daily.position_in_range != null && [`Place in ${seen.context.daily.range_days}-day range`, pct(seen.context.daily.position_in_range)]]} />}</Section>}
          {seen?.context.exit && <Section title="Market at exit"><Conditions c={seen.context.exit} /></Section>}
          <Section title="Fills"><ul>{d.fills!.map((f, i) => { const e = a?.execution[i]; return (
            <li key={f.id} className="border-t border-rule first:border-0 py-2"><div className="flex justify-between"><span>{f.kind === "ENTRY" ? "Entry" : "Exit"}, {timeSec(f.ts)}</span><span className="font-medium">{f.qty.toLocaleString("en-IN")} at {price(f.price)}</span></div>
              <p className="text-sm text-soft">{e?.quality != null && `Better than ${pct(e.quality)} of that candle's range. `}{e?.slippage != null && `Slippage ${e.slippage > 0 ? "cost" : "saved"} ${rupees(Math.abs(e.slippage), true)} (${num(e.slippage_bps, 1)} bps).`}</p></li>); })}</ul></Section>
        </aside>
      </div>
    </>
  );
}
