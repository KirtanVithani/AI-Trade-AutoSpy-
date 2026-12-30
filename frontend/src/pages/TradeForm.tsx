import { useEffect, useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router-dom";
import InstrumentPicker from "../components/InstrumentPicker";
import { Field, Loading, Problem, Section } from "../components/ui";
import { api, ApiError, message } from "../lib/api";
import { rupees, toLocalInput } from "../lib/format";
import type { Direction, Instrument, Trade } from "../lib/types";

interface Row { id: number; kind: "ENTRY" | "EXIT"; time: string; price: string; qty: string; fees: string; intended: string }
let uid = 0;
const row = (kind: Row["kind"], o: Partial<Row> = {}): Row => ({ id: ++uid, kind, time: "", price: "", qty: "", fees: "", intended: "", ...o });
const MOODS = ["calm", "confident", "anxious", "frustrated", "excited", "bored", "tired"];

export default function TradeForm() {
  const { id } = useParams(), nav = useNavigate();
  const [ready, setReady] = useState(!id), [ins, setIns] = useState<Instrument | null>(null), [dir, setDir] = useState<Direction>("LONG"), [rows, setRows] = useState<Row[]>([row("ENTRY"), row("EXIT")]);
  const [f, setF] = useState({ stop: "", target: "", strategy: "", emotion: "", journal: "" }), [err, setErr] = useState<{ text: string; fields: Record<string, string> } | null>(null), [busy, setBusy] = useState(false);
  const [names, setNames] = useState<string[]>([]), [size, setSize] = useState<{ qty: number; risk_budget: number; risk_pct: number } | null>(null);
  useEffect(() => { void api<Trade[]>("/trades").then((t) => setNames([...new Set(t.map((x) => x.strategy).filter(Boolean))])).catch(() => {}); }, []);
  useEffect(() => {
    if (!id) return;
    void api<Trade>(`/trades/${id}`).then((t) => {
      setIns(t.instrument); setDir(t.direction); setF({ stop: String(t.stop_loss ?? ""), target: String(t.target ?? ""), strategy: t.strategy, emotion: t.emotion, journal: t.journal ?? "" });
      setRows(t.fills!.map((x) => row(x.kind, { time: toLocalInput(x.ts), price: String(x.price), qty: String(x.qty), fees: x.fees ? String(x.fees) : "", intended: String(x.intended_price ?? "") }))); setReady(true);
    }).catch((e) => setErr({ text: message(e), fields: {} }));
  }, [id]);
  const entry = rows.find((r) => r.kind === "ENTRY")?.price ?? "";
  useEffect(() => {
    setSize(null);
    if (!+entry || !+f.stop || entry === f.stop) return;
    const t = setTimeout(() => void api<typeof size>("/position-size", "POST", { entry, stop: f.stop, lot_size: ins?.lot_size ?? 1 }).then(setSize).catch(() => {}), 300);
    return () => clearTimeout(t);
  }, [entry, f.stop, ins]);
  const set = (i: number, k: keyof Row, v: string) => setRows((r) => r.map((x) => (x.id === i ? { ...x, [k]: v } : x)));

  async function save(e: FormEvent) {
    e.preventDefault();
    if (!ins) return setErr({ text: "Choose an instrument first.", fields: { instrument_key: "Search and pick one from the list." } });
    // A trade that is still open simply leaves the exit row blank.
    const used = rows.filter((r) => r.kind === "ENTRY" || r.price || r.qty || r.time);
    const gap = used.find((r) => !r.price || !r.qty || !r.time);
    if (gap) return setErr({ text: `Fill in the time, price and quantity for each ${gap.kind.toLowerCase()}. Leave an exit completely blank if the trade is still open.`, fields: {} });
    setBusy(true); setErr(null);
    try {
      const t = await api<Trade>(id ? `/trades/${id}` : "/trades", id ? "PUT" : "POST", {
        instrument_key: ins.key, direction: dir, stop_loss: f.stop || null, target: f.target || null, strategy: f.strategy, emotion: f.emotion, journal: f.journal,
        fills: used.map((r) => ({ kind: r.kind, time: r.time, price: r.price, qty: Number(r.qty), fees: r.fees || "0", intended_price: r.intended || null })),
      });
      nav(`/trades/${t.id}`);
    } catch (x) { setErr({ text: message(x), fields: x instanceof ApiError ? Object.fromEntries(x.fields.map((q) => [q.path, q.message])) : {} }); setBusy(false); }
  }
  if (!ready) return err ? <Problem>{err.text}</Problem> : <Loading />;
  const text = (k: keyof typeof f) => ({ value: f[k], onChange: (e: { target: { value: string } }) => setF({ ...f, [k]: e.target.value }) });
  return (
    <form onSubmit={save} noValidate className="max-w-4xl">
      <h1>{id ? `Edit trade #${id}` : "Add a trade"}</h1>
      <div className="panel p-4 sm:p-5 grid sm:grid-cols-[1fr_auto] gap-5 mt-6">
        <InstrumentPicker value={ins} onChange={setIns} error={err?.fields.instrument_key} />
        <fieldset><legend className="font-medium">Direction</legend><div className="flex">{(["LONG", "SHORT"] as const).map((x) => <label key={x} className={`px-4 min-h-10 flex items-center border border-edge cursor-pointer first-of-type:rounded-l-xl last:rounded-r-xl has-focus-visible:outline-2 ${dir === x ? "bg-(--btn-b) text-white font-semibold" : "bg-field"}`}><input type="radio" name="dir" className="sr-only" checked={dir === x} onChange={() => setDir(x)} />{x === "LONG" ? "Long" : "Short"}</label>)}</div></fieldset>
      </div>
      <Section title="Entries and exits" note="Times are IST. The time matters: it decides which candles are examined. Quantity is in shares or units, not lots.">
        <div className="space-y-4">{rows.map((r) => {
          const nth = `${r.kind === "ENTRY" ? "Entry" : "Exit"} ${rows.filter((q) => q.kind === r.kind).indexOf(r) + 1}`;
          return (
            <fieldset key={r.id} className={`rounded-xl border border-rule bg-field/60 p-3 sm:p-4`}>
              <legend className="sr-only">{nth}</legend>
              <div className="flex justify-between"><span className="font-semibold" aria-hidden>{nth}</span>{rows.filter((q) => q.kind === r.kind).length > (r.kind === "ENTRY" ? 1 : 0) && rows.length > 1 && <button type="button" className="link text-sm" onClick={() => setRows(rows.filter((q) => q.id !== r.id))}>Remove<span className="sr-only"> {nth}</span></button>}</div>
              <div className="grid grid-cols-2 md:grid-cols-[1.7fr_1fr_1fr_1fr_1fr] gap-3">
                <Field label="Time" className="col-span-2 md:col-span-1"><input type="datetime-local" step={1} value={r.time} onChange={(e) => set(r.id, "time", e.target.value)} /></Field>
                <Field label="Price"><input inputMode="decimal" value={r.price} onChange={(e) => set(r.id, "price", e.target.value)} /></Field>
                <Field label="Quantity"><input inputMode="numeric" value={r.qty} onChange={(e) => set(r.id, "qty", e.target.value)} /></Field>
                <Field label="Fees, ₹"><input inputMode="decimal" placeholder="0" value={r.fees} onChange={(e) => set(r.id, "fees", e.target.value)} /></Field>
                <Field label="Wanted price"><input inputMode="decimal" placeholder="Optional" value={r.intended} onChange={(e) => set(r.id, "intended", e.target.value)} /></Field>
              </div>
            </fieldset>);
        })}</div>
        <div className="flex gap-3 mt-4"><button type="button" className="btn-quiet" onClick={() => setRows([...rows, row("ENTRY")])}>Add entry</button><button type="button" className="btn-quiet" onClick={() => setRows([...rows, row("EXIT")])}>Add exit</button></div>
      </Section>
      <Section title="Your plan" note="Use the levels you had at entry, not where you moved them later.">
        <div className="grid sm:grid-cols-2 gap-5">
          <Field label="Stop-loss" error={err?.fields.stop_loss} hint={size && `At ${size.risk_pct}% risk (${rupees(size.risk_budget)}), the most that fits is ${size.qty.toLocaleString("en-IN")}.`}><input inputMode="decimal" {...text("stop")} /></Field>
          <Field label="Target" error={err?.fields.target}><input inputMode="decimal" {...text("target")} /></Field>
          <Field label="Strategy"><input list="strategies" maxLength={80} {...text("strategy")} /><datalist id="strategies">{names.map((n) => <option key={n} value={n} />)}</datalist></Field>
          <Field label="Mood before entry"><select {...text("emotion")}><option value="">Not recorded</option>{MOODS.map((x) => <option key={x} value={x}>{x[0]!.toUpperCase() + x.slice(1)}</option>)}</select></Field>
        </div>
        <Field label="Notes" className="mt-5" hint="Why you took it, and what you were thinking."><textarea rows={4} {...text("journal")} /></Field>
      </Section>
      <Problem>{err?.text}</Problem>
      <div className="flex gap-3 mt-6"><button className="btn" disabled={busy}>{busy ? "Saving…" : "Save trade"}</button><button type="button" className="btn-quiet" onClick={() => nav(-1)}>Cancel</button></div>
    </form>
  );
}
