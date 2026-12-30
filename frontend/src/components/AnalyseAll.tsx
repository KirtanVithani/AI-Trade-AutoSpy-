import { useEffect, useState } from "react";
import { api, useAction } from "../lib/api";
import type { Job } from "../lib/types";
import { Problem } from "./ui";

export default function AnalyseAll({ missing, onDone, watch = false }: { missing: number; onDone: () => void; watch?: boolean }) {
  const [job, setJob] = useState<Job | null>(null), act = useAction();
  useEffect(() => { void api<Job>("/analyse-all").then((j) => { if (j.running) setJob(j); }).catch(() => {}); }, [watch]);
  useEffect(() => {
    if (!job?.running) return;
    const t = window.setTimeout(() => void api<Job>("/analyse-all").then((j) => { setJob(j); if (!j.running) onDone(); }).catch(() => setJob(null)), 700);
    return () => clearTimeout(t);
  }, [job, onDone]);
  if (job?.running) return <p role="status">Examining trades: {job.done} of {job.total}</p>;
  return (
    <div>
      {missing > 0 && <button className="btn-quiet" disabled={act.busy} onClick={() => act.run(async () => setJob(await api<Job>("/analyse-all", "POST")))}>Examine {missing} remaining trade{missing > 1 ? "s" : ""}</button>}
      <Problem>{act.error ?? job?.stopped ?? (job?.errors.length ? `${job.errors.length} trades could not be examined. First problem: ${job.errors[0]!.message}` : null)}</Problem>
    </div>
  );
}
