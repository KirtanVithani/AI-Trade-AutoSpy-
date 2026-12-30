import { useState } from "react";
import { Chip } from "./ui";
import type { Block, Fact, Report } from "../lib/types";

const KIND = { mistake: ["bad", "Went wrong"], strength: ["good", "Went right"], action: ["act", "Try next"] } as const;

function Cited({ block, facts }: { block: Block; facts: Map<string, Fact> }) {
  const [open, setOpen] = useState(false);
  const kind = KIND[block.kind as keyof typeof KIND];
  const ids = (block.evidence ?? []).filter((e) => facts.has(e));
  return (
    <li className="border-t border-rule first:border-0 pt-4 first:pt-0">
      {(block.title || kind) && <div className="flex flex-wrap items-center gap-x-3 gap-y-1 mb-1">{block.title && <h3>{block.title}</h3>}{kind && <Chip tone={kind[0]}>{kind[1]}</Chip>}</div>}
      <p className="max-w-[70ch]">{block.text}</p>
      {ids.length > 0 && <button className="link text-sm min-h-8" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide evidence" : `Evidence (${ids.length})`}</button>}
      {open && <ul className="text-sm text-soft">{ids.map((id) => { const f = facts.get(id)!; return <li key={id}>{f.label}: <span className="text-ink font-medium">{f.display}</span> <span className="opacity-80">({f.group})</span></li>; })}</ul>}
    </li>
  );
}
export function Blocks({ blocks, evidence = [] }: { blocks: Block[]; evidence?: Fact[] }) {
  const facts = new Map(evidence.map((f) => [f.id, f]));
  return <ul className="space-y-4">{blocks.map((b, i) => <Cited key={i} block={b} facts={facts} />)}</ul>;
}
export function Checked({ v, model }: { v: Report["verification"]; model: string }) {
  const n = v.removed.length;
  return (
    <div className="text-sm text-soft mt-4">
      <p>Written by {model}. Every number was checked against your calculated results. {n ? `${n} sentence${n > 1 ? "s" : ""} failed the check and ${n > 1 ? "were" : "was"} removed.` : "Nothing had to be removed."} The reasoning is the model's own, so judge it against the evidence.</p>
      {n > 0 && <details className="mt-1"><summary className="cursor-pointer link">Show what was removed</summary><ul className="mt-1 space-y-1 max-w-[70ch]">{v.removed.map((r, i) => <li key={i}><s>{r.text.replace(/\[\[(E\d+)\]\]/g, "[$1]")}</s> <span className="text-ink">{r.reason}</span></li>)}</ul></details>}
    </div>
  );
}
