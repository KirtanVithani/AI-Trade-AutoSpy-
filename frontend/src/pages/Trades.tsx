import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Chip, Loading, Problem } from "../components/ui";
import { useApi } from "../lib/api";
import { dateTime, duration, num, pnl, price, tone } from "../lib/format";
import { useLive } from "../lib/live";
import type { Trade } from "../lib/types";

const LIVE: Record<string, string> = { live: "Live prices are on.", connecting: "Connecting to live prices…", reconnecting: "Live prices dropped. Reconnecting…", off: "Live prices are off." };

export default function Trades() {
  const { data, error } = useApi<Trade[]>("/trades"), [q, setQ] = useState(""), [show, setShow] = useState("all"), nav = useNavigate();
  const open = useMemo(() => (data ?? []).filter((t) => t.status === "OPEN"), [data]);
  const live = useLive(open.filter((t) => t.instrument.source === "upstox").map((t) => t.instrument.key));
  const rows = useMemo(() => (data ?? []).filter((t) => {
    const r = t.metrics.net;
    return (show === "all" || (show === "open" ? t.status === "OPEN" : t.status === "CLOSED" && (show === "won" ? r > 0 : r < 0))) && `${t.instrument.symbol} ${t.strategy} #${t.id}`.toLowerCase().includes(q.trim().toLowerCase());
  }), [data, q, show]);
  if (error) return <Problem>{error}</Problem>;
  if (!data) return <Loading />;
  if (!data.length) return <><h1>Trades</h1><p className="mt-3">Nothing here yet. <Link className="link" to="/trades/new">Add your first trade</Link>.</p></>;
  return (
    <>
      <h1>Trades</h1>
      <div className="flex flex-wrap gap-3 my-5"><input className="max-w-72" type="search" aria-label="Search trades" placeholder="Symbol, strategy or number" value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="max-w-40" aria-label="Show" value={show} onChange={(e) => setShow(e.target.value)}><option value="all">All trades</option><option value="open">Open</option><option value="won">Won</option><option value="lost">Lost</option></select></div>
      {open.length > 0 && LIVE[live.status] && <p className="text-soft mb-3" role="status">{LIVE[live.status]} {live.detail}</p>}
      <div className="panel px-4 py-2 overflow-x-auto"><table className="w-full">
        <thead><tr className="border-b border-edge/60"><th className="py-2 pr-3">Trade</th><th className="px-3 hidden md:table-cell">Strategy</th><th className="px-3">Opened</th><th className="px-3 text-right hidden sm:table-cell">Entry</th><th className="px-3 text-right hidden sm:table-cell">Exit</th><th className="px-3 text-right hidden md:table-cell">Held</th><th className="px-3 text-right hidden sm:table-cell">R</th><th className="pl-3 text-right">Net</th></tr></thead>
        <tbody>{rows.map((t) => {
          const m = t.metrics, tick = live.ticks[t.instrument.key], mk = live.marks[t.id], isOpen = t.status === "OPEN";
          return (
            <tr key={t.id} className="border-b border-rule last:border-0 hover:bg-raised/60 cursor-pointer" onClick={() => nav(`/trades/${t.id}`)}>
              <td className="py-2 pr-3"><Link className="font-medium hover:underline" to={`/trades/${t.id}`} onClick={(e) => e.stopPropagation()}>{t.instrument.symbol}</Link> <span className="text-soft">#{t.id}</span> <span className="ml-1"><Chip tone="plain">{t.direction === "LONG" ? "Long" : "Short"}</Chip></span></td>
              <td className="px-3 hidden md:table-cell">{t.strategy || <span className="text-soft">None</span>}</td><td className="px-3 whitespace-nowrap">{dateTime(t.opened_ts)}</td>
              <td className="px-3 text-right hidden sm:table-cell">{price(m.avg_entry)}</td><td className="px-3 text-right hidden sm:table-cell">{isOpen ? (tick ? `${price(tick.ltp)} now` : "Open") : price(m.avg_exit)}</td>
              <td className="px-3 text-right hidden md:table-cell">{duration(m.holding_seconds)}</td><td className="px-3 text-right hidden sm:table-cell">{num(m.r_multiple)}</td>
              <td className={`pl-3 text-right font-medium whitespace-nowrap ${tone(isOpen ? mk?.net : m.net)}`}>{isOpen ? (mk?.net != null ? `${pnl(mk.net)} open` : "Open") : pnl(m.net)}</td>
            </tr>);
        })}</tbody></table></div>
      {!rows.length && <p className="py-6 text-soft">No trade matches. Clear the search to see all {data.length}.</p>}
    </>
  );
}
