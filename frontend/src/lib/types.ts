export interface Instrument { key: string; symbol: string; name: string; exchange: string; segment: string; lot_size: number; source: string; type?: string; expiry_ts?: number | null; strike?: number | null }
export interface Metrics {
  gross: number; net: number; fees: number; entry_qty: number; exit_qty: number; open_qty: number; avg_entry: number; avg_exit: number | null; avg_open: number | null;
  return_pct: number | null; holding_seconds: number | null; closed: boolean; risk: number | null; r_multiple: number | null; planned_rr: number | null; peak_notional: number;
}
export type Direction = "LONG" | "SHORT";
export interface Fill { id?: number; kind: "ENTRY" | "EXIT"; ts: number; price: number; qty: number; fees: number; intended_price: number | null }
export interface Trade {
  id: number; status: "OPEN" | "CLOSED"; direction: Direction; strategy: string; emotion: string; is_demo: boolean; opened_ts: number; closed_ts: number | null;
  stop_loss: number | null; target: number | null; instrument: Instrument; metrics: Metrics; journal?: string; fills?: Fill[];
}
export interface Ev { label: string; value: number | string | boolean; unit: string }
export interface Finding { code: string; title: string; severity: "high" | "medium" | "low"; confidence: string; summary: string; rule: string; evidence: Ev[] }
export interface Ctx {
  timeframe_minutes: number; trend: string; adx: number | null; rsi: number | null; atr: number; atr_pct_of_price: number; volatility: string | null; vwap_distance_atr: number | null;
  ema20_distance_atr: number | null; runup_atr: number; relative_volume: number | null; session_position: number | null; gap_pct: number | null; patterns: string[];
  breaks_20bar_high: boolean | null; breaks_20bar_low: boolean | null;
}
export interface Autopsy {
  timeframe: string; trusted: boolean; warnings: { code: string; text: string }[]; source: string;
  excursion: null | { mae: number; mfe: number; mae_possible: number; mfe_possible: number; mae_ts: number | null; mfe_ts: number | null; worst_price: number | null; best_price: number | null; exit_efficiency: number | null; giveback: number | null; stop_touched: boolean; stop_touch_ts: number | null };
  execution: { kind: string; ts: number; price: number; qty: number; quality: number | null; slippage: number | null; slippage_bps: number | null; vs_typical_bps: number | null; in_range: boolean; bar_found: boolean }[];
  context: { entry: Ctx | null; exit: Ctx | null; daily: null | { trend: string; adx: number | null; rsi: number | null; atr_pct_of_price: number; position_in_range: number | null; range_days: number } };
  scenarios: { code: string; label: string; reason: string; price: number; gross: number; difference: number; ambiguous: boolean }[];
  after_exit: null | { bars: number; minutes: number; favourable: number; adverse: number };
  sizing: null | { qty: number; actual_qty: number; risk_budget: number; actual_risk: number; risk_pct_of_capital: number };
}
export interface Block { title: string | null; text: string; kind: string; evidence?: string[] }
export interface Fact { id: string; group: string; label: string; display: string }
export interface Report { provider: string; model: string; created_at: number; blocks: Block[]; evidence: Fact[]; verification: { attempts: number; removed: { text: string; reason: string }[] }; outdated: boolean }
export interface View { autopsy: Autopsy | null; findings: Finding[]; strengths: { title: string; evidence: Ev[] }[]; written: Block[] }
export interface Group { key: string | number; trades: number; wins: number; net: number; win_rate: number; expectancy: number; profit_factor: number | null; expectancy_r: number | null }
export interface Pattern { code: string; title: string; rule: string; count: number; share: number; trade_ids: number[]; net: number; average: number; average_other: number | null; win_rate: number; recurring: boolean; by_result: boolean; if_obeyed: number | null }
export interface Dashboard {
  open_trades: number; capital: number; has_demo: boolean; coverage: { analysed: number; closed: number };
  stats: {
    trades: number; wins: number; losses: number; net: number; win_rate: number; win_rate_lo: number; win_rate_hi: number; profit_factor: number | null; expectancy: number; expectancy_r: number | null; avg_win: number | null; avg_loss: number | null;
    payoff: number | null; max_drawdown: number; max_drawdown_pct: number | null; current_drawdown: number; max_loss_streak: number; max_win_streak: number; sqn: number | null; equity_ts: number[]; equity: number[]; drawdown: number[];
  };
  uncertainty: null | { mean_lo: number; mean_hi: number; prob_mean_le_zero: number; dd_median: number; dd_p95: number };
  by_strategy: Group[]; by_symbol: Group[]; by_hour: Group[]; by_weekday: Group[]; patterns: Pattern[];
}
export interface ChartData {
  minutes: number; options: number[]; candles: null | { ts: number[]; open: number[]; high: number[]; low: number[]; close: number[]; volume: number[] };
  overlays?: { ema20: (number | null)[]; ema50: (number | null)[]; vwap: (number | null)[] | null };
}
export interface Key { configured: boolean; hint: string | null; storage: string }
export type ProviderId = "ollama" | "openai" | "anthropic" | "gemini";
export interface Settings {
  risk: { capital: number; risk_pct: number; max_trades_per_day: number | null };
  ai: { provider: ProviderId; models: Record<ProviderId, string>; ollama_url: string; allow_cloud: boolean; share_journal: boolean; leaves_device: boolean; providers: Record<ProviderId, { label: string; cloud: boolean; key: Key | null }> };
  upstox: Key & { expires_at: number | null; instruments: Record<string, number> };
  data: { path: string; candles: number; trades: number };
}
export interface Job { running: boolean; done: number; total: number; errors: { trade_id: number; message: string }[]; stopped: string | null }
