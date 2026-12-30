import type { ReactNode } from "react";

/** One headline figure on a lit card. The picture under it is data, never decoration. */
export default function Metric({ label, value, note, hue, icon, tone = "", children }: { label: string; value: string; note: string; hue: "blue" | "violet" | "green" | "orange"; icon: string; tone?: string; children?: ReactNode }) {
  return (
    <div className="panel lamp p-4 sm:p-5 flex flex-col min-w-0" style={{ "--hue": `var(--${hue})` } as React.CSSProperties}>
      <dt className="flex items-center gap-2.5 text-soft">
        <span className="hidden sm:grid place-items-center w-8 h-8 shrink-0 rounded-lg text-ink" style={{ background: "color-mix(in srgb, var(--hue) 28%, var(--sheet))", boxShadow: "inset 0 0 0 1px color-mix(in srgb, var(--hue) 55%, transparent)" }}><svg viewBox="0 0 20 20" className="w-4.5 h-4.5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={icon} /></svg></span>{label}
      </dt>
      <dd className={`mt-3 text-[1.65rem] sm:text-3xl leading-tight font-semibold tracking-tight ${tone}`}>{value}</dd>
      <dd className="text-sm text-ink/80">{note}</dd>
      {children && <dd className="mt-auto pt-4 text-ink" aria-hidden>{children}</dd>}
    </div>
  );
}
export function Spark({ values }: { values: number[] }) {
  const lo = Math.min(0, ...values), hi = Math.max(0, ...values), span = hi - lo || 1, n = Math.max(1, values.length - 1);
  const y = (v: number) => 30 - ((v - lo) / span) * 28;
  return (
    <svg viewBox="0 0 120 32" preserveAspectRatio="none" className="w-full h-9">
      <path d={`M0 ${y(0)}H120`} stroke="currentColor" strokeOpacity="0.35" strokeDasharray="2 3" vectorEffect="non-scaling-stroke" />
      <path d={values.map((v, i) => `${i ? "L" : "M"}${(i / n) * 120} ${y(v)}`).join("")} fill="none" stroke="currentColor" strokeWidth="1.75" strokeLinejoin="round" vectorEffect="non-scaling-stroke" />
    </svg>);
}
/** A plausible range with its estimate, against a reference mark (a coin toss, or zero). */
export function Range({ lo, hi, at, mark, min, max }: { lo: number; hi: number; at: number; mark: number; min: number; max: number }) {
  const x = (v: number) => `${Math.min(100, Math.max(0, ((v - min) / (max - min || 1)) * 100))}%`;
  return (
    <div className="relative h-9">
      <i className="absolute inset-x-0 top-1/2 h-1.5 -mt-[3px] rounded-full bg-ink/15" />
      <i className="absolute top-1/2 h-1.5 -mt-[3px] rounded-full bg-ink/60" style={{ left: x(lo), right: `calc(100% - ${x(hi)})` }} />
      <i className="absolute inset-y-1.5 border-l border-dashed border-ink/60" style={{ left: x(mark) }} />
      <i className="absolute top-1/2 w-3.5 h-3.5 -mt-[7px] -ml-[7px] rounded-full bg-ink border-2 border-sheet" style={{ left: x(at) }} />
    </div>);
}
