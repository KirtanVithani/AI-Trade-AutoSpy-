import { Component, StrictMode, useEffect, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Link, NavLink, Route, Routes, useLocation } from "react-router-dom";
import "./index.css";
import { setTheme, useTheme } from "./lib/theme";
import Ask from "./pages/Ask";
import Overview from "./pages/Overview";
import Patterns from "./pages/Patterns";
import Settings from "./pages/Settings";
import TradeForm from "./pages/TradeForm";
import TradePage from "./pages/TradePage";
import Trades from "./pages/Trades";

const I = ({ d }: { d: string }) => <svg viewBox="0 0 20 20" className="w-5 h-5 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden><path d={d} /></svg>;
const NAV = [
  ["/", "Overview", "M3 14l4.5-5 3.5 3 6-7M3 17.5h14", "blue"],
  ["/trades", "Trades", "M6 2.5v3M6 13v3.5M4 5.5h4V13H4zM14 4v3M14 14v3.5M12 7h4v7h-4z", "green"],
  ["/patterns", "Patterns", "M3 5h14M3 10h9M3 15h5M15.5 12.5v5M13 15h5", "violet"],
  ["/ask", "Ask", "M3.5 4h13v9.5H9L5.5 17v-3.5h-2z", "orange"],
  ["/settings", "Settings", "M3 6h7M14 6h3M3 14h3M10 14h7M12 4v4M8 12v4", "violet"],
] as const;

function ThemeSwitch() {
  const dark = useTheme() === "dark";
  const flip = () => {
    const root = document.documentElement;
    root.classList.add("theming");
    setTheme(dark ? "light" : "dark");
    window.setTimeout(() => root.classList.remove("theming"), 250);
  };
  return (
    <button role="switch" aria-checked={dark} aria-label="Dark theme" title={dark ? "Switch to light" : "Switch to dark"} onClick={flip} className="flex items-center gap-3 min-h-10 rounded-lg lg:px-3 lg:w-full text-soft hover:text-ink">
      <span className="hidden lg:inline">Dark theme</span>
      <span className={`relative lg:ml-auto w-12 h-7 rounded-full border transition-colors ${dark ? "bg-act/25 border-act" : "bg-raised border-edge"}`}>
        <span className={`absolute top-0.5 left-0.5 grid place-items-center w-[1.375rem] h-[1.375rem] rounded-full transition-transform ${dark ? "translate-x-5 bg-act text-sheet" : "bg-ink text-sheet"}`}>
          <svg viewBox="0 0 20 20" className="w-3.5 h-3.5" fill={dark ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2" strokeLinecap="round" aria-hidden><path d={dark ? "M16 11.8A6.8 6.8 0 0 1 8.2 4a6.8 6.8 0 1 0 7.8 7.8z" : "M10 6.8a3.2 3.2 0 1 0 0 6.4 3.2 3.2 0 0 0 0-6.4M10 1.8v1.4M10 16.8v1.4M1.8 10h1.4M16.8 10h1.4M4.2 4.2l1 1M14.8 14.8l1 1M15.8 4.2l-1 1M5.2 14.8l-1 1"} /></svg>
        </span>
      </span>
    </button>
  );
}
function Side() {
  const { pathname } = useLocation();
  // Braces matter: newer browsers return a promise here, and React would call it as a cleanup.
  useEffect(() => { window.scrollTo(0, 0); }, [pathname]);
  return (
    <header className="bg-board border-rule border-b lg:border-b-0 lg:border-r lg:w-60 lg:shrink-0 lg:h-dvh lg:sticky lg:top-0 px-4 lg:px-3 py-2 lg:py-4 flex flex-wrap lg:flex-col lg:flex-nowrap items-center lg:items-stretch gap-x-4 gap-y-1">
      <Link to="/" className="font-semibold text-lg flex items-center gap-2.5 min-h-10 lg:px-2 lg:mb-3"><img src="/icon.svg" alt="" className="w-7 h-7" />Trade Autopsy</Link>
      <Link to="/trades/new" className="btn ml-auto lg:ml-0 lg:mb-3"><I d="M10 4v12M4 10h12" /><span className="max-sm:sr-only">Add trade</span></Link>
      <nav aria-label="Main" className="order-last lg:order-none w-full flex lg:flex-col sm:gap-1 overflow-x-auto">
        {NAV.map(([to, t, d, hue]) => <NavLink key={to} style={{ "--hue": `var(--${hue})` } as React.CSSProperties} to={to} end={to === "/"} className={({ isActive }) => `flex items-center gap-3 px-2 sm:px-2.5 lg:px-3 min-h-10 rounded-xl whitespace-nowrap ${isActive ? "nav-on" : "text-soft hover:text-ink hover:bg-raised"}`}><span className="hidden sm:block" style={{ color: "color-mix(in srgb, var(--hue) 70%, var(--ink))" }}><I d={d} /></span>{t}</NavLink>)}
      </nav>
      <div className="lg:mt-auto"><ThemeSwitch /></div>
    </header>
  );
}
class Boundary extends Component<{ children: ReactNode; at: string }, { failed: string | null }> {
  state = { failed: null };
  static getDerivedStateFromError = (e: Error) => ({ failed: e.message });
  componentDidUpdate(p: { at: string }) { if (p.at !== this.props.at && this.state.failed) this.setState({ failed: null }); }
  render() { return this.state.failed ? <div role="alert"><h1>This screen stopped working</h1><p className="mt-2">Your data is safe. Reload the page, or open another section. Details: {this.state.failed}</p></div> : this.props.children; }
}
const Guard = ({ children }: { children: ReactNode }) => <Boundary at={useLocation().pathname}>{children}</Boundary>;

createRoot(document.getElementById("root")!).render(
  <StrictMode><BrowserRouter><div className="lg:flex"><Side /><div className="min-w-0 grow">
    <main className="max-w-[78rem] mx-auto px-4 lg:px-8 pt-6 lg:pt-8 pb-12">
      <Guard><Routes>
        <Route path="/" element={<Overview />} />
        <Route path="/trades" element={<Trades />} />
        <Route path="/trades/new" element={<TradeForm />} />
        <Route path="/trades/:id" element={<TradePage />} />
        <Route path="/trades/:id/edit" element={<TradeForm />} />
        <Route path="/patterns" element={<Patterns />} />
        <Route path="/ask" element={<Ask />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<><h1>Page not found</h1><p className="mt-2"><Link className="link" to="/">Go to the overview</Link></p></>} />
      </Routes></Guard>
    </main>
    <footer className="max-w-[78rem] mx-auto px-4 lg:px-8 pb-8 text-sm text-soft">Reviews past trades only. It cannot place orders, and nothing here is investment advice.</footer>
  </div></div></BrowserRouter></StrictMode>,
);
