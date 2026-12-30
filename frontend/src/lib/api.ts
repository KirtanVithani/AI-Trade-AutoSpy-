import { useCallback, useEffect, useRef, useState } from "react";

export class ApiError extends Error {
  constructor(public code: string, message: string, public status: number, public fields: { path: string; message: string }[] = []) { super(message); }
}
export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  let r: Response;
  try {
    r = await fetch(`/api${path}`, { method, headers: body === undefined ? {} : { "Content-Type": "application/json" }, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch {
    throw new ApiError("offline", "The app's local server is not running. Start it again, then reload this page.", 0);
  }
  if (r.status === 204) return undefined as T;
  const data = await r.json().catch(() => null);
  if (!r.ok) throw new ApiError(data?.error?.code ?? "error", data?.error?.message ?? `The local server returned an error (${r.status}).`, r.status, data?.error?.fields);
  return data as T;
}
export const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null), [error, setError] = useState<string | null>(null);
  const latest = useRef(0);
  const reload = useCallback(async () => {
    if (!path) return;
    const id = ++latest.current;
    try {
      const d = await api<T>(path);
      if (id === latest.current) { setData(d); setError(null); }
    } catch (e) { if (id === latest.current) setError(message(e)); }
  }, [path]);
  useEffect(() => { setData(null); void reload(); return () => { latest.current++; }; }, [reload]);
  return { data, error, reload, setData };
}
/** Runs one action at a time and keeps its error next to the button that caused it. */
export function useAction() {
  const [busy, setBusy] = useState(false), [error, setError] = useState<string | null>(null);
  const run = useCallback(async (fn: () => Promise<unknown>) => {
    setBusy(true); setError(null);
    try { await fn(); return true; } catch (e) { setError(message(e)); return false; } finally { setBusy(false); }
  }, []);
  return { busy, error, run, setError };
}
