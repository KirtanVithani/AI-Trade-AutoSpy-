#include "ata/portfolio.hpp"

#include <algorithm>
#include <cmath>
#include <numeric>
#include <thread>

namespace ata {

PortfolioStats portfolio_stats(const std::vector<std::int64_t>& net_e4, const std::vector<double>& r,
                               const std::vector<std::int64_t>& close_ts, double capital) {
    const std::size_t n = net_e4.size();
    if (r.size() != n || close_ts.size() != n) throw std::invalid_argument("input lengths differ");
    PortfolioStats s;
    s.trades = n;
    if (n == 0) return s;

    std::vector<std::size_t> order(n);
    std::iota(order.begin(), order.end(), std::size_t{0});
    std::stable_sort(order.begin(), order.end(), [&](auto a, auto b) { return close_ts[a] < close_ts[b]; });

    std::int64_t equity = 0, peak = 0, peak_ts = 0, max_dd = 0;
    std::size_t win_run = 0, loss_run = 0;
    double r_sum = 0;
    s.equity_ts.reserve(n); s.equity_e4.reserve(n); s.drawdown_e4.reserve(n);

    for (const auto i : order) {
        const auto x = net_e4[i];
        equity = checked_add(equity, x);
        if (x > 0) {
            ++s.wins; s.gross_profit_e4 += x; ++win_run; loss_run = 0;
            s.largest_win_e4 = std::max(s.largest_win_e4, x);
        } else if (x < 0) {
            ++s.losses; s.gross_loss_e4 -= x; ++loss_run; win_run = 0;
            s.largest_loss_e4 = std::min(s.largest_loss_e4, x);
        } else { ++s.breakeven; win_run = loss_run = 0; }
        s.max_win_streak = std::max(s.max_win_streak, win_run);
        s.max_loss_streak = std::max(s.max_loss_streak, loss_run);

        if (equity >= peak) {
            if (s.dd_trough_ts != 0 && s.dd_recovery_ts == 0) s.dd_recovery_ts = close_ts[i];
            peak = equity; peak_ts = close_ts[i];
        }
        const auto dd = peak - equity;
        if (dd > max_dd) {
            max_dd = dd;
            s.dd_peak_ts = peak_ts; s.dd_trough_ts = close_ts[i]; s.dd_recovery_ts = 0;
            if (capital > 0) s.max_drawdown_pct = 100.0 * to_double(dd) / (capital + to_double(peak));
        }
        s.equity_ts.push_back(close_ts[i]);
        s.equity_e4.push_back(equity);
        s.drawdown_e4.push_back(dd);
        if (!std::isnan(r[i])) { r_sum += r[i]; ++s.r_trades; }
    }
    const double dn = static_cast<double>(n);
    s.net_e4 = equity;
    s.max_drawdown = to_double(max_dd);
    s.current_drawdown = to_double(peak - equity);
    if (capital > 0 && max_dd == 0) s.max_drawdown_pct = 0;
    s.win_rate = static_cast<double>(s.wins) / dn;
    constexpr double z = 1.959963984540054;
    const double den = 1 + z * z / dn, mid = s.win_rate + z * z / (2 * dn);
    const double half = z * std::sqrt(s.win_rate * (1 - s.win_rate) / dn + z * z / (4 * dn * dn));
    s.win_rate_lo = std::max(0.0, (mid - half) / den);
    s.win_rate_hi = std::min(1.0, (mid + half) / den);
    if (s.gross_loss_e4 > 0) s.profit_factor = static_cast<double>(s.gross_profit_e4) / static_cast<double>(s.gross_loss_e4);
    s.expectancy = to_double(s.net_e4) / dn;
    if (s.wins) s.avg_win = to_double(s.gross_profit_e4) / static_cast<double>(s.wins);
    if (s.losses) s.avg_loss = to_double(s.gross_loss_e4) / static_cast<double>(s.losses);
    if (s.wins && s.losses) s.payoff = s.avg_win / s.avg_loss;
    if (n > 1) {
        double ss = 0;
        for (const auto i : order) { const double d = to_double(net_e4[i]) - s.expectancy; ss += d * d; }
        s.stdev = std::sqrt(ss / (dn - 1));
    }
    if (s.r_trades > 0) {
        const double rn = static_cast<double>(s.r_trades);
        s.expectancy_r = r_sum / rn;
        if (s.r_trades > 1) {
            double ss = 0;
            for (const auto i : order) if (!std::isnan(r[i])) { const double d = r[i] - s.expectancy_r; ss += d * d; }
            const double sd = std::sqrt(ss / (rn - 1));
            if (sd > 0) s.sqn = std::sqrt(rn) * s.expectancy_r / sd;
        }
    }
    return s;
}

namespace {
struct SplitMix64 {
    std::uint64_t s;
    std::uint64_t next() noexcept {
        std::uint64_t z = (s += 0x9E3779B97F4A7C15ULL);
        z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ULL;
        z = (z ^ (z >> 27)) * 0x94D049BB133111EBULL;
        return z ^ (z >> 31);
    }
};
double quantile(std::vector<double>& v, double q) {
    const auto k = static_cast<std::size_t>(q * static_cast<double>(v.size() - 1) + 0.5);
    std::nth_element(v.begin(), v.begin() + static_cast<std::ptrdiff_t>(k), v.end());
    return v[k];
}
}  // namespace

BootstrapResult bootstrap(const std::vector<std::int64_t>& net_e4, std::size_t paths, std::uint64_t seed, unsigned threads) {
    BootstrapResult r;
    r.paths = paths;
    r.trades = net_e4.size();
    if (net_e4.size() < 2 || paths < 2) return r;
    if (net_e4.size() > 0xFFFFFFFFULL) throw std::invalid_argument("too many trades");
    std::int64_t biggest = 0;
    for (const auto x : net_e4) biggest = std::max(biggest, x < 0 ? -x : x);
    (void)checked_mul(biggest, static_cast<std::int64_t>(net_e4.size()));  // no path can overflow

    const std::uint64_t n = net_e4.size();
    std::vector<double> means(paths), dds(paths);
    const auto run = [&](std::size_t from, std::size_t to) {
        for (std::size_t p = from; p < to; ++p) {
            SplitMix64 mix{seed ^ (0xD1B54A32D192ED03ULL * (p + 1))};
            SplitMix64 rng{mix.next()};
            std::int64_t eq = 0, peak = 0, dd = 0;
            for (std::uint64_t k = 0; k < n; ++k) {
                eq += net_e4[static_cast<std::size_t>(((rng.next() >> 32) * n) >> 32)];
                peak = std::max(peak, eq);
                dd = std::max(dd, peak - eq);
            }
            means[p] = to_double(eq) / static_cast<double>(n);
            dds[p] = to_double(dd);
        }
    };
    if (threads == 0) threads = std::max(1U, std::thread::hardware_concurrency());
    // Below ~1M draws, starting threads costs more than it saves (see docs/PERFORMANCE.md).
    if (paths * n < 1'000'000) threads = 1;
    threads = static_cast<unsigned>(std::min<std::size_t>(threads, paths));
    if (threads <= 1) run(0, paths);
    else {
        std::vector<std::thread> pool;  // not jthread: older Apple libc++ does not ship it
        for (unsigned t = 0; t < threads; ++t) pool.emplace_back(run, paths * t / threads, paths * (t + 1) / threads);
        for (auto& th : pool) th.join();
    }
    r.prob_mean_le_zero = static_cast<double>(std::count_if(means.begin(), means.end(), [](double m) { return m <= 0; })) /
                          static_cast<double>(paths);
    r.mean_lo = quantile(means, 0.025);
    r.mean_hi = quantile(means, 0.975);
    r.dd_median = quantile(dds, 0.5);
    r.dd_p95 = quantile(dds, 0.95);
    return r;
}
}  // namespace ata
