import { useSyncExternalStore } from "react";

export type Theme = "dark" | "light";
const watchers = new Set<() => void>();
const read = (): Theme => (document.documentElement.dataset.theme === "light" ? "light" : "dark");

export function setTheme(t: Theme) {
  document.documentElement.dataset.theme = t;
  try { localStorage.setItem("ata-theme", t); } catch { /* the choice lasts until reload */ }
  watchers.forEach((f) => f());
}
// A second open tab follows along.
window.addEventListener("storage", (e) => { if (e.key === "ata-theme" && e.newValue) { document.documentElement.dataset.theme = e.newValue === "light" ? "light" : "dark"; watchers.forEach((f) => f()); } });
export const useTheme = () => useSyncExternalStore((f) => { watchers.add(f); return () => { watchers.delete(f); }; }, read);
