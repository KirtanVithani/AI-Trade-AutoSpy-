import { useEffect, useRef, useState } from "react";
import { FONT, PAINT, type Paint } from "../lib/chart";
import { useTheme } from "../lib/theme";

/* eslint-disable @typescript-eslint/no-explicit-any */
let lib: Promise<any> | null = null;
const plotly = () => (lib ??= import("plotly.js-finance-dist-min").then((m: any) => m.default ?? m));

const baseLayout = (c: Paint) => ({
  paper_bgcolor: c.surface, plot_bgcolor: c.surface, font: { ...FONT, color: c.muted }, showlegend: false, margin: { l: 8, r: 8, t: 8, b: 8 },
  hoverlabel: { bgcolor: c.tip, bordercolor: c.zero, font: { ...FONT, color: c.text } },
});
export const axis = (c: Paint) => ({ gridcolor: c.grid, zeroline: false, linecolor: c.grid, automargin: true, fixedrange: true });

export default function Plot({ data, layout, height, label, onRange }: { data: any[]; layout: any; height: number; label: string; onRange?: (a: number, b: number) => any }) {
  const ref = useRef<HTMLDivElement>(null), [failed, setFailed] = useState(false);
  const paint = PAINT[useTheme()], range = useRef(onRange);
  range.current = onRange;
  useEffect(() => {
    let dead = false;
    const el = ref.current as any;
    void plotly().then(async (P) => {
      if (dead) return;
      await P.react(el, data, { ...baseLayout(paint), ...layout, height, autosize: true }, { displayModeBar: false, responsive: true, scrollZoom: false });
      if (dead || el._bound) return;
      el._bound = true;
      el.on("plotly_relayout", (e: any) => {
        if (!range.current || !("xaxis.range[0]" in e || "xaxis.autorange" in e)) return;
        const [a, b] = el._fullLayout.xaxis.range;
        void P.relayout(el, range.current(+a, +b));
      });
    }).catch(() => setFailed(true));
    return () => { dead = true; };
  }, [data, layout, height, paint]);
  useEffect(() => { const el = ref.current; return () => { void lib?.then((P) => el && P.purge(el)); }; }, []);
  return failed ? <p className="p-4">The chart could not be drawn. Reload the page to try again.</p> : <div ref={ref} role="img" aria-label={label} style={{ height }} />;
}
