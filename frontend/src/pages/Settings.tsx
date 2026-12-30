import { useEffect, useState } from "react";
import { Field, Loading, Notice, Problem, Section } from "../components/ui";
import { api, useAction, useApi } from "../lib/api";
import { date, rupees } from "../lib/format";
import type { ProviderId, Settings as S } from "../lib/types";

function Secret({ label, hint, saved, onSave, onRemove, button = "Save key" }: { label: string; hint?: string; saved: { configured: boolean; hint: string | null; storage: string }; onSave: (v: string) => Promise<unknown>; onRemove: () => Promise<unknown>; button?: string }) {
  const [v, setV] = useState(""), act = useAction();
  return (
    <form onSubmit={(e) => { e.preventDefault(); void act.run(async () => { await onSave(v.trim()); setV(""); }); }}>
      <Field label={label} hint={saved.configured ? `Saved in the ${saved.storage}, ends ${saved.hint ?? "hidden"}.` : hint}><input type="password" autoComplete="off" value={v} onChange={(e) => setV(e.target.value)} placeholder={saved.configured ? "Paste a new one to replace it" : "Paste it here"} /></Field>
      <div className="flex gap-3 mt-2"><button className="btn" disabled={act.busy || v.trim().length < 8}>{act.busy ? "Checking…" : button}</button>{saved.configured && <button type="button" className="btn-quiet" disabled={act.busy} onClick={() => void act.run(onRemove)}>Remove</button>}</div>
      <Problem>{act.error}</Problem>
    </form>);
}

export default function Settings() {
  const { data: s, error, reload } = useApi<S>("/settings");
  const [risk, setRisk] = useState({ capital: "", risk_pct: "", max: "" }), [models, setModels] = useState<string[]>([]), [url, setUrl] = useState(""), [ok, setOk] = useState<string | null>(null);
  const r = useAction(), up = useAction(), ai = useAction(), md = useAction();
  useEffect(() => { if (s) { setRisk({ capital: String(s.risk.capital), risk_pct: String(s.risk.risk_pct), max: String(s.risk.max_trades_per_day ?? "") }); setUrl(s.ai.ollama_url); } }, [s]);
  const p = s?.ai.provider, usable = !!s && !!p && (!s.ai.providers[p].cloud || !!s.ai.providers[p].key?.configured);
  useEffect(() => { setModels([]); md.setError(null); if (p && usable) void md.run(async () => setModels((await api<{ models: string[] }>(`/ai/models/${p}`)).models)); }, [p, usable, s?.ai.ollama_url]); // eslint-disable-line
  if (error) return <Problem>{error}</Problem>;
  if (!s || !p) return <Loading />;
  const save = (body: object) => ai.run(async () => { await api("/settings/ai", "PUT", body); await reload(); });
  const exp = s.upstox.expires_at, chosen = s.ai.models[p];
  return (
    <div className="max-w-2xl">
      <h1>Settings</h1>
      <Section title="Upstox market data" note={<>Create a free Analytics Token on the Analytics tab of your <a className="link" href="https://account.upstox.com/developer/apps" target="_blank" rel="noreferrer">Upstox developer apps page</a>. It is read-only, lasts a year, and cannot place orders.</>}>
        <Secret label="Analytics Token" button="Check and save" saved={s.upstox} onSave={async (token) => { await api("/settings/upstox", "PUT", { token }); setOk("Upstox accepted the token."); await reload(); }} onRemove={async () => { await api("/settings/keys/upstox", "DELETE"); setOk(null); await reload(); }} />
        {ok && <p role="status" className="text-gain mt-2">{ok}</p>}
        {exp && (exp * 1000 < Date.now() + 14 * 864e5 ? <Notice>This token {exp * 1000 < Date.now() ? "expired" : "expires"} on {date(exp)}. Generate a new one on the same page.</Notice> : <p className="text-soft mt-2">Expires {date(exp)}.</p>)}
        <h3 className="mt-6">Instrument lists</h3><p className="text-soft">Optional. Makes symbol search instant and offline. Without them, search asks Upstox. Options are always looked up online.</p>
        <div className="flex flex-wrap gap-3 mt-2">{["NSE", "BSE", "MCX"].map((x) => <button key={x} className="btn-quiet" disabled={up.busy} onClick={() => void up.run(async () => { await api(`/instruments/sync?exchange=${x}`, "POST"); await reload(); })}>{s.upstox.instruments[x] ? `Update ${x} (${s.upstox.instruments[x].toLocaleString("en-IN")})` : `Download ${x}`}</button>)}</div>
        {up.busy && <p role="status" className="mt-2 text-soft">Downloading…</p>}<Problem>{up.error}</Problem>
        <p className="text-soft mt-4 text-sm">Upstox data is for your private use. Do not publish it, share this database, or put this app online for other people.</p>
      </Section>

      <Section title="Your risk limits" note="Used for position size and to flag oversized trades and busy days.">
        <form onSubmit={(e) => { e.preventDefault(); void r.run(async () => { await api("/settings/risk", "PUT", { capital: Number(risk.capital), risk_pct: Number(risk.risk_pct), max_trades_per_day: risk.max ? Number(risk.max) : null }); await reload(); }); }}>
          <div className="grid sm:grid-cols-3 gap-4">
            <Field label="Trading capital, ₹"><input inputMode="decimal" value={risk.capital} onChange={(e) => setRisk({ ...risk, capital: e.target.value })} /></Field>
            <Field label="Risk per trade, %" hint={`${rupees((Number(risk.capital) * Number(risk.risk_pct)) / 100 || 0)} a trade`}><input inputMode="decimal" value={risk.risk_pct} onChange={(e) => setRisk({ ...risk, risk_pct: e.target.value })} /></Field>
            <Field label="Most trades a day" hint="Blank compares with your own habit"><input inputMode="numeric" value={risk.max} onChange={(e) => setRisk({ ...risk, max: e.target.value })} /></Field>
          </div><button className="btn mt-3" disabled={r.busy}>Save limits</button><Problem>{r.error}</Problem></form>
      </Section>

      <Section title="AI" note="Optional. All measurements and findings work without it.">
        <fieldset><legend className="font-medium">Provider</legend>{(Object.keys(s.ai.providers) as ProviderId[]).map((k) => <label key={k} className="flex items-center gap-3 min-h-10 cursor-pointer"><input type="radio" name="provider" checked={p === k} onChange={() => void save({ provider: k })} />{s.ai.providers[k].label}</label>)}</fieldset>
        <div className="mt-4 space-y-5">
          {p === "ollama" ? <form onSubmit={(e) => { e.preventDefault(); void save({ ollama_url: url.trim() }); }} className="flex items-end gap-3"><Field label="Ollama address" className="grow"><input value={url} onChange={(e) => setUrl(e.target.value)} /></Field><button className="btn-quiet" disabled={url === s.ai.ollama_url}>Save</button></form>
            : <Secret key={p} label={`${s.ai.providers[p].label} API key`} hint="Usage is billed by the provider." saved={s.ai.providers[p].key!} onSave={async (token) => { await api(`/settings/keys/${p}`, "PUT", { token }); await reload(); }} onRemove={async () => { await api(`/settings/keys/${p}`, "DELETE"); await reload(); }} />}
          {usable && <Field label="Model" hint={md.busy ? "Asking for available models…" : p === "ollama" && !models.length && !md.error ? "No models installed. In a terminal, run for example: ollama pull qwen3:8b" : undefined}><select value={chosen} onChange={(e) => void save({ models: { [p]: e.target.value } })}><option value="">Choose a model</option>{[...new Set([...(chosen ? [chosen] : []), ...models])].map((m) => <option key={m}>{m}</option>)}</select></Field>}
          <Problem>{md.error}</Problem>
          {s.ai.leaves_device && <div>
            <label className="flex items-start gap-3 py-2 cursor-pointer"><input type="checkbox" className="mt-1 shrink-0" checked={s.ai.allow_cloud} onChange={(e) => void save({ allow_cloud: e.target.checked })} /><span>Allow sending my calculated trade facts to this provider<span className="block text-sm text-soft">Prices you entered, results, indicators and findings. Never raw candles or your Upstox token.</span></span></label>
            <label className="flex items-start gap-3 py-2 cursor-pointer"><input type="checkbox" className="mt-1 shrink-0" disabled={!s.ai.allow_cloud} checked={s.ai.share_journal} onChange={(e) => void save({ share_journal: e.target.checked })} /><span>Also send my trade notes</span></label></div>}
        </div><Problem>{ai.error}</Problem>
      </Section>
      <Section title="Your data"><p>{s.data.trades.toLocaleString("en-IN")} trades and {s.data.candles.toLocaleString("en-IN")} candles, saved in <code className="break-all text-sm">{s.data.path}</code>. Copy that folder to back up.</p></Section>
    </div>
  );
}
