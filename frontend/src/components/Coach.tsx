import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { pct, pnl } from "../lib/format";
import type { Dashboard } from "../lib/types";
import { Chip } from "./ui";

/** Plain-rule summary of the findings. No AI is involved until a question is asked. */
export default function Coach({ d }: { d: Dashboard }) {
  const [q, setQ] = useState(""), nav = useNavigate();
  const fix = d.patterns.filter((p) => p.recurring && !p.by_result && p.net < 0).slice(0, 3);
  const good = [...d.by_strategy].reverse().find((g) => g.net > 0 && g.trades >= 5 && g.key !== "No strategy");
  return (
    <section className="panel lamp p-4 sm:p-5 flex flex-col" style={{ "--hue": "var(--orange)" } as React.CSSProperties}>
      <h2>What to work on</h2>
      <p className="text-soft text-sm">From fixed checks on your trades</p>
      {fix.length ? <ol className="mt-4 space-y-3.5">{fix.map((p) => (
        <li key={p.code}>
          <div className="flex justify-between gap-3"><Link className="font-semibold hover:underline" to={`/patterns#${p.code}`}>{p.title}</Link><span className="font-semibold text-loss whitespace-nowrap">{pnl(p.net)}</span></div>
          <p className="text-sm text-soft">{p.count} trades, {pct(p.win_rate)} won</p>
        </li>))}</ol> : <p className="mt-4">No costly habit has shown up often enough to name.</p>}
      {good && <div className="mt-5 pt-4 border-t border-rule"><Chip tone="good">Going better</Chip><p className="mt-1.5">{good.key}: {pnl(good.net)} over {good.trades} trades, {pct(good.win_rate)} won.</p></div>}
      <form className="mt-auto pt-6 relative" onSubmit={(e) => { e.preventDefault(); if (q.trim()) nav("/ask", { state: { q: q.trim() } }); }}>
        <input className="!rounded-full !pl-4 !pr-12 min-h-12" aria-label="Ask about your trades" placeholder="Ask about your trades" maxLength={2000} value={q} onChange={(e) => setQ(e.target.value)} />
        <button aria-label="Ask" className="btn absolute right-1 bottom-1 w-10 !px-0 !rounded-full"><svg viewBox="0 0 20 20" className="w-4.5 h-4.5" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d="M10 16V4M5 9l5-5 5 5" /></svg></button>
      </form>
    </section>
  );
}
