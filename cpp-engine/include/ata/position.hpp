#pragma once
#include "ata/types.hpp"

namespace ata {

struct PositionResult {
    std::int64_t gross_e4{};       ///< realised, FIFO-matched, before fees
    std::int64_t fees_e4{};
    std::int64_t net_e4{};
    std::int64_t entry_qty{}, exit_qty{}, open_qty{}, peak_qty{};
    std::int64_t peak_notional_e4{};
    std::int64_t open_cost_e4{};   ///< FIFO cost of what is still open
    double avg_entry{kNaN}, avg_exit{kNaN}, avg_open{kNaN};
    double return_pct{kNaN};       ///< net / peak notional
    std::int64_t first_entry_ts{}, last_exit_ts{};
    std::int64_t holding_seconds{};
    bool closed{};
    // Risk. Only meaningful when has_risk.
    bool has_risk{};               ///< a stop was given on the losing side of the entry
    bool stop_wrong_side{};
    std::int64_t risk_e4{};        ///< sum over entries of distance to stop * qty
    double r_multiple{kNaN};       ///< net / risk
    double planned_rr{kNaN};       ///< reward distance / risk distance, from average entry
    int adverse_adds{};            ///< entries made at a worse price than the running average
};

/// Fills may arrive in any order; they are stably sorted by time (entries first on ties).
/// Throws std::invalid_argument for non-positive prices/quantities or exits exceeding entries.
[[nodiscard]] PositionResult analyze_position(Direction dir, std::vector<Fill> fills,
                                              std::int64_t stop_e4, std::int64_t target_e4);

struct ExcursionResult {
    bool available{};
    // "Confirmed" uses only bars that lie wholly inside the holding period, plus the
    // fills themselves. "Possible" also counts bars containing a fill, whose high/low
    // may have printed before entry or after exit. The truth lies between the two.
    double mae{}, mfe{};                    ///< rupees, mae <= 0 <= mfe
    double mae_possible{}, mfe_possible{};
    double worst_price{kNaN}, best_price{kNaN};
    std::int64_t mae_ts{}, mfe_ts{};
    double exit_efficiency{kNaN};           ///< gross / mfe, closed profitable trades only
    double giveback{kNaN};                  ///< mfe - gross
    bool stop_touched{}, target_touched{};  ///< inside confirmed bars, before the last exit
    std::int64_t stop_touch_ts{}, target_touch_ts{};
    std::int64_t held_after_stop_seconds{};
    std::size_t bars_inside{}, bars_boundary{};
};
[[nodiscard]] ExcursionResult analyze_excursion(Direction dir, std::vector<Fill> fills, const Candles& c,
                                                std::int64_t stop_e4, std::int64_t target_e4);

struct ExecutionResult {
    std::int64_t ts{};
    bool bar_found{};
    bool in_range{};
    double quality{kNaN};          ///< 0 = worst price in the bar, 1 = best, for this side
    double vs_typical_bps{kNaN};   ///< + = worse than the bar's (H+L+C)/3
    std::int64_t slippage_e4{};    ///< vs intended price, + = cost; needs intended_e4
    double slippage_bps{kNaN};
    double bar_low{kNaN}, bar_high{kNaN};
};
[[nodiscard]] std::vector<ExecutionResult> analyze_execution(Direction dir, const std::vector<Fill>& fills,
                                                             const Candles& c, double tolerance);

enum class ExitReason : int { None = 0, Stop = 1, Target = 2, EndOfWindow = 3 };
struct SimResult {
    ExitReason reason{ExitReason::None};
    std::int64_t ts{};
    double price{kNaN};
    double gross{kNaN};
    bool ambiguous{};  ///< stop and target were both inside the deciding bar; stop assumed
};
/// Replays bars opening strictly after the entry bar. Gaps through a level fill at the open.
[[nodiscard]] SimResult simulate_exit(Direction dir, const Candles& c, std::int64_t entry_ts, double entry_price,
                                      std::int64_t qty, double stop, double target, std::int64_t end_ts);

struct PostExitResult {
    std::size_t bars{};
    double favourable{};  ///< further move in the trade's favour after exit, per unit, >= 0
    double adverse{};     ///< move against, per unit, >= 0
};
[[nodiscard]] PostExitResult post_exit(Direction dir, const Candles& c, std::int64_t exit_ts, double exit_price,
                                       std::size_t bars);

struct SizeResult {
    std::int64_t qty{};
    double risk_per_unit{}, risk_budget{}, risk_amount{}, notional{};
};
/// Largest lot-multiple whose loss at the stop stays inside capital * risk_fraction
/// (and, if max_notional > 0, inside that exposure cap).
[[nodiscard]] SizeResult position_size(double capital, double risk_fraction, double entry, double stop,
                                       std::int64_t lot, double max_notional);
}  // namespace ata
