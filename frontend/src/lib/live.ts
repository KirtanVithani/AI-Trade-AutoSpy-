import { useEffect, useState } from "react";

export interface Tick { ltp: number; ts: number; prev_close: number | null }
export interface Mark { unrealised: number; total_gross: number; net?: number }
export interface Live { status: string; detail: string | null; ticks: Record<string, Tick>; marks: Record<string, Mark> }

export function useLive(keys: string[]): Live {
  const [s, set] = useState<Live>({ status: "idle", detail: null, ticks: {}, marks: {} });
  const id = [...new Set(keys)].sort().join(",");
  useEffect(() => {
    if (!id) return;
    let ws: WebSocket, timer = 0, closed = false;
    const open = () => {
      ws = new WebSocket(`ws://${location.host}/api/live`);
      ws.onopen = () => ws.send(JSON.stringify({ subscribe: id.split(",") }));
      ws.onmessage = (e) => {
        const m = JSON.parse(e.data);
        set((o) => m.type === "status" ? { ...o, status: m.status, detail: m.detail ?? null } : m.type === "ticks" ? { ...o, ticks: { ...o.ticks, ...m.ticks }, marks: { ...o.marks, ...m.marks } } : o);
      };
      ws.onclose = () => { if (!closed) timer = window.setTimeout(open, 5000); };
    };
    open();
    return () => { closed = true; clearTimeout(timer); ws.close(); };
  }, [id]);
  return s;
}
