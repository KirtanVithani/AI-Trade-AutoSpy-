import { useEffect, useId, useState } from "react";
import { api, message } from "../lib/api";
import { date } from "../lib/format";
import type { Instrument } from "../lib/types";

export default function InstrumentPicker({ value, onChange, error }: { value: Instrument | null; onChange: (i: Instrument | null) => void; error?: string }) {
  const [q, setQ] = useState(""), [items, setItems] = useState<Instrument[]>([]), [note, setNote] = useState<string | null>(null), [open, setOpen] = useState(false), [at, setAt] = useState(0), [done, setDone] = useState("");
  const id = useId();
  useEffect(() => {
    if (q.trim().length < 2) { setItems([]); setDone(""); return; }
    let dead = false;
    const t = setTimeout(() => void api<{ items: Instrument[]; note: string | null }>(`/instruments?q=${encodeURIComponent(q)}`).then((r) => { if (!dead) { setItems(r.items); setNote(r.note); setAt(0); setDone(q); } }).catch((e) => !dead && setNote(message(e))), 250);
    return () => { dead = true; clearTimeout(t); };
  }, [q]);
  const pick = (i: Instrument) => { onChange(i); setOpen(false); setQ(""); };
  const manual = async (exchange: string) => { try { pick(await api<Instrument>("/instruments/manual", "POST", { symbol: q.trim(), exchange })); } catch (e) { setNote(message(e)); } };
  if (value) return (
    <div><span className="font-medium">Instrument</span><div className="flex items-center justify-between gap-3 border border-edge bg-field rounded-xl px-3 min-h-10"><span><b>{value.symbol}</b> <span className="text-soft">{value.exchange}{value.name && `, ${value.name}`}</span></span><button type="button" className="link" onClick={() => onChange(null)}>Change</button></div></div>);
  return (
    <div className="relative">
      <label htmlFor={id} className="font-medium">Instrument</label>
      <input id={id} role="combobox" aria-expanded={open && items.length > 0} aria-controls={`${id}-l`} aria-activedescendant={items[at] ? `${id}-${at}` : undefined} autoComplete="off" placeholder="Search by symbol or company" value={q}
        onChange={(e) => { setQ(e.target.value); setOpen(true); }} onBlur={() => setTimeout(() => setOpen(false), 150)} onFocus={() => setOpen(true)}
        onKeyDown={(e) => { if (e.key === "ArrowDown") { e.preventDefault(); setAt((a) => Math.min(items.length - 1, a + 1)); } else if (e.key === "ArrowUp") { e.preventDefault(); setAt((a) => Math.max(0, a - 1)); } else if (e.key === "Enter") { e.preventDefault(); if (items[at]) pick(items[at]); } else if (e.key === "Escape") setOpen(false); }} />
      {open && items.length > 0 && <ul id={`${id}-l`} role="listbox" className="absolute z-10 inset-x-0 mt-1 bg-raised border border-edge rounded-xl max-h-72 overflow-auto shadow-xl shadow-black/30">
        {items.map((i, k) => <li key={i.key} id={`${id}-${k}`} role="option" aria-selected={k === at} className={`px-3 py-2 cursor-pointer ${k === at ? "bg-act/20" : ""}`} onMouseDown={(e) => { e.preventDefault(); pick(i); }} onMouseEnter={() => setAt(k)}><b>{i.symbol}</b> <span className="text-soft">{i.exchange}{i.expiry_ts ? `, expires ${date(i.expiry_ts)}` : ""}{i.name ? `, ${i.name}` : ""}</span></li>)}</ul>}
      {error && <p className="text-sm text-loss">{error}</p>}
      {note && <p className="text-sm text-loss">{note}</p>}
      {done && done === q && !items.length && <p className="text-sm mt-1">No match. Connect Upstox or download an instrument list in Settings. Or add {q.trim().toUpperCase()} without market data on {["NSE", "BSE", "MCX"].map((x) => <button key={x} type="button" className="link mr-2" onClick={() => void manual(x)}>{x}</button>)}</p>}
    </div>
  );
}
