import type { ReactNode } from "react";
import { evidence as show } from "../lib/format";
import type { Ev } from "../lib/types";

export const Section = ({ title, note, action, className = "", children }: { className?: string; title: string; note?: ReactNode; action?: ReactNode; children: ReactNode }) => (
  <section className={`panel p-4 sm:p-5 mt-4 min-w-0 ${className}`}>
    <div className="flex flex-wrap items-end justify-between gap-x-6 gap-y-2 mb-3">
      <div><h2>{title}</h2>{note && <p className="text-soft max-w-[68ch]">{note}</p>}</div>
      {action}
    </div>
    {children}
  </section>
);
export const Problem = ({ children }: { children: ReactNode }) => children ? <p role="alert" className="rounded-xl border border-loss/50 bg-loss/10 px-3 py-2 my-3 max-w-[75ch]">{children}</p> : null;
export const Notice = ({ children }: { children: ReactNode }) => <div className="rounded-xl border border-warn/40 bg-warn/10 px-3 py-2 my-3 max-w-[75ch]">{children}</div>;
export const Loading = ({ what = "Loading" }: { what?: string }) => <p className="text-soft py-8" role="status">{what}…</p>;

/** Label and value rows, the way a lab report prints measurements. */
export function Readings({ rows }: { rows: ([string, ReactNode, string?] | null | undefined | false | "")[] }) {
  return (
    <dl>
      {rows.filter((r) => !!r).map(([k, v, hint]) => (
        <div key={k} className="grid grid-cols-[1fr_auto] gap-x-4 border-b border-rule last:border-0 py-2">
          <dt className="text-soft">{k}{hint && <span className="block text-sm opacity-90">{hint}</span>}</dt>
          <dd className="font-medium text-right">{v}</dd>
        </div>
      ))}
    </dl>
  );
}
export const EvidenceList = ({ items }: { items: Ev[] }) => items.length ? (
  <ul className="mt-1.5 text-sm text-soft space-y-0.5">
    {items.map((e) => <li key={e.label + e.unit}>{e.label}: <span className="text-ink font-medium">{show(e.value, e.unit)}</span></li>)}
  </ul>
) : null;
export const Field = ({ label, hint, error, children, className = "" }: { label: string; hint?: ReactNode; error?: string; children: ReactNode; className?: string }) => (
  <label className={`block ${className}`}>
    <span className="font-medium">{label}</span>
    {children}
    {error ? <span className="block text-sm text-loss">{error}</span> : hint && <span className="block text-sm text-soft">{hint}</span>}
  </label>
);

const TONE = { bad: "bg-loss/10 text-loss", warn: "bg-warn/10 text-warn", good: "bg-gain/10 text-gain", act: "bg-act/10 text-act", plain: "bg-raised text-soft" };
export const Chip = ({ tone, children }: { tone: keyof typeof TONE; children: ReactNode }) => <span className={`chip ${TONE[tone]}`}>{children}</span>;
