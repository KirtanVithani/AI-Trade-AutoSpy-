import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { Blocks, Checked } from "../components/Answer";
import { Problem } from "../components/ui";
import { api, useAction, useApi } from "../lib/api";
import type { Report, Settings } from "../lib/types";

type Answer = Pick<Report, "blocks" | "evidence" | "verification" | "model"> & { focus: number | null };
type Msg = { role: "user"; text: string } | ({ role: "assistant" } & Answer);
const IDEAS = ["What is my most expensive habit?", "What happened in my worst trade?", "Which strategy is doing better, and is the difference meaningful?"];
const SAVED = "ata-chat";
const saved = { get: () => { try { return localStorage.getItem(SAVED); } catch { return null; } }, set: (v: string | null) => { try { v ? localStorage.setItem(SAVED, v) : localStorage.removeItem(SAVED); } catch { /* private mode */ } } };

export default function Ask() {
  const [msgs, setMsgs] = useState<Msg[]>([]), [sid, setSid] = useState<string | null>(saved.get), [q, setQ] = useState(""), act = useAction(), end = useRef<HTMLDivElement>(null);
  const s = useApi<Settings>("/settings").data;
  useEffect(() => { if (sid) void api<Msg[]>(`/chat/${sid}`).then((old) => setMsgs((now) => (now.length ? now : old))).catch(() => {}); }, []); // eslint-disable-line
  useEffect(() => { if (msgs.length) end.current?.scrollIntoView({ block: "end" }); }, [msgs, act.busy]);
  async function ask(text: string) {
    if (!text.trim() || act.busy) return;
    const before = msgs;
    setMsgs([...before, { role: "user", text }]); setQ("");
    const ok = await act.run(async () => {
      const r = await api<Answer & { session_id: string }>("/chat", "POST", { message: text, session_id: sid });
      setSid(r.session_id); saved.set(r.session_id);
      setMsgs([...before, { role: "user", text }, { role: "assistant", ...r }]);
    });
    if (!ok) { setMsgs(before); setQ(text); }
  }
  // A question typed on the overview arrives in the navigation state and is asked once.
  const loc = useLocation(), nav = useNavigate(), sent = useRef(false), passed = (loc.state as { q?: string } | null)?.q;
  useEffect(() => { if (passed && !sent.current) { sent.current = true; nav("/ask", { replace: true, state: null }); void ask(passed); } }, [passed]); // eslint-disable-line
  const model = s && s.ai.models[s.ai.provider];
  return (
    <div className="max-w-3xl">
      <div className="flex flex-wrap justify-between items-end gap-3"><h1>Ask about your trades</h1>{msgs.length > 0 && <button className="btn-quiet" onClick={() => void act.run(async () => { await api("/chat", "DELETE"); setMsgs([]); setSid(null); saved.set(null); })}>Delete chat history</button>}</div>
      <p className="mt-2 text-soft">Answers use only your calculated results. {s && (model ? <>Using {model}{s.ai.leaves_device ? `, which is not on this computer. Your calculated facts are sent there, never raw candles.` : " on this computer."}</> : <><Link className="link" to="/settings">Choose a model in Settings</Link> first.</>)}</p>
      <div className="mt-8 space-y-8" aria-live="polite">
        {msgs.map((m, i) => m.role === "user" ? <p key={i} className="font-semibold text-lg">{m.text}</p> : (
          <div key={i} className="panel p-4 sm:p-5">{m.blocks.length ? <Blocks blocks={m.blocks} evidence={m.evidence} /> : <p>Nothing the model wrote passed the evidence check, so there is no answer to show. Try a narrower question or a larger model.</p>}<Checked v={m.verification} model={m.model} /></div>))}
        {act.busy && <p className="text-soft" role="status">Thinking, then checking every number…</p>}
      </div>
      {!msgs.length && <ul className="mt-6 space-y-2">{IDEAS.map((x) => <li key={x}><button className="link text-left min-h-8" onClick={() => void ask(x)}>{x}</button></li>)}</ul>}
      <Problem>{act.error}</Problem>
      <form className="flex gap-3 mt-8" onSubmit={(e: FormEvent) => { e.preventDefault(); void ask(q); }}><input aria-label="Your question" maxLength={2000} placeholder="Mention a trade by number, like #12" value={q} onChange={(e) => setQ(e.target.value)} /><button className="btn" disabled={act.busy || !q.trim()}>Ask</button></form>
      <div ref={end} className="h-6" />
    </div>
  );
}
