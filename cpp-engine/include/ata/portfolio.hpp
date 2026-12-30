#pragma once
#include "ata/types.hpp"

namespace ata {

struct PortfolioStats {
    std::size_t trades{}, wins{}, losses{}, breakeven{};
    std::int64_t net_e4{}, gross_profit_e4{}, gross_loss_e4{};  ///< gross_loss_e4 >= 0
    double win_rate{kNaN}, win_rate_lo{kNaN}, win_rate_hi{kNaN};  ///< fractions, 95% Wilson interval
    double profit_factor{kNaN};  ///< NaN when there are no losses
    double expectancy{kNaN}, avg_win{kNaN}, avg_loss{kNaN}, payoff{kNaN};
    double stdev{kNaN};
    std::size_t r_trades{};
    double expectancy_r{kNaN}, sqn{kNaN};
    double max_drawdown{}, max_drawdown_pct{kNaN}, current_drawdown{};
    std::int64_t dd_peak_ts{}, dd_trough_ts{}, dd_recovery_ts{};  ///< 0 when not applicable
    std::size_t max_win_streak{}, max_loss_streak{};
    std::int64_t largest_win_e4{}, largest_loss_e4{};
    std::vector<std::int64_t> equity_ts, equity_e4, drawdown_e4;  ///< cumulative, in close order
};
/// `r` may contain NaN for trades without a defined risk. capital <= 0 disables percentages.
[[nodiscard]] PortfolioStats portfolio_stats(const std::vector<std::int64_t>& net_e4, const std::vector<double>& r,
                                             const std::vector<std::int64_t>& close_ts, double capital);

struct BootstrapResult {
    std::size_t paths{}, trades{};
    double mean_lo{kNaN}, mean_hi{kNaN};     ///< 95% interval for expectancy per trade
    double prob_mean_le_zero{kNaN};
    double dd_median{kNaN}, dd_p95{kNaN};    ///< resampled maximum drawdown over the same number of trades
};
/// Resamples trades with replacement. Each path seeds its own generator from (seed, path),
/// so the answer does not depend on how many threads run.
[[nodiscard]] BootstrapResult bootstrap(const std::vector<std::int64_t>& net_e4, std::size_t paths, std::uint64_t seed,
                                        unsigned threads);
}  // namespace ata
