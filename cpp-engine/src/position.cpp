#include "ata/position.hpp"

#include <algorithm>
#include <cmath>
#include <deque>

#include "ata/simd.hpp"

namespace ata {
namespace {

void validate_and_sort(std::vector<Fill>& fills) {
    if (fills.empty()) throw std::invalid_argument("a trade needs at least one entry");
    for (const auto& f : fills) {
        if (f.price_e4 <= 0) throw std::invalid_argument("fill price must be positive");
        if (f.qty <= 0) throw std::invalid_argument("fill quantity must be positive");
        if (f.fee_e4 < 0) throw std::invalid_argument("fees cannot be negative");
    }
    std::stable_sort(fills.begin(), fills.end(), [](const Fill& a, const Fill& b) {
        return a.ts != b.ts ? a.ts < b.ts : (a.is_entry && !b.is_entry);
    });
}

struct Lot { std::int64_t price_e4, qty; };

/// FIFO book: the single place where realised P&L is computed.
struct Book {
    std::int64_t sign;
    std::deque<Lot> lots;
    std::int64_t open_qty{}, open_cost_e4{}, realised_e4{};

    void apply(const Fill& f) {
        if (f.is_entry) {
            lots.push_back({f.price_e4, f.qty});
            open_qty = checked_add(open_qty, f.qty);
            open_cost_e4 = checked_add(open_cost_e4, checked_mul(f.price_e4, f.qty));
            return;
        }
        if (f.qty > open_qty) throw std::invalid_argument("exit quantity exceeds the open position at that time");
        std::int64_t left = f.qty;
        while (left > 0) {
            Lot& lot = lots.front();
            const std::int64_t q = std::min(left, lot.qty);
            realised_e4 = checked_add(realised_e4, checked_mul(sign * (f.price_e4 - lot.price_e4), q));
            open_cost_e4 -= lot.price_e4 * q;
            lot.qty -= q;
            left -= q;
            if (lot.qty == 0) lots.pop_front();
        }
        open_qty -= f.qty;
    }
    /// Total trade P&L in rupees if the open quantity were marked at `price`.
    [[nodiscard]] double pnl_at(double price) const {
        return to_double(realised_e4) +
               static_cast<double>(sign) * (price * static_cast<double>(open_qty) - to_double(open_cost_e4));
    }
};

std::size_t first_bar_at_or_after(const Candles& c, std::int64_t ts) {
    return static_cast<std::size_t>(std::lower_bound(c.ts, c.ts + c.n, ts) - c.ts);
}
/// Index of the bar containing ts, or c.n.
std::size_t bar_containing(const Candles& c, std::int64_t ts) {
    const auto k = static_cast<std::size_t>(std::upper_bound(c.ts, c.ts + c.n, ts) - c.ts);
    if (k == 0) return c.n;
    return ts < c.ts[k - 1] + c.bar_seconds ? k - 1 : c.n;
}
}  // namespace

PositionResult analyze_position(Direction dir, std::vector<Fill> fills, std::int64_t stop_e4, std::int64_t target_e4) {
    validate_and_sort(fills);
    if (!fills.front().is_entry) throw std::invalid_argument("the first fill must be an entry");

    PositionResult r;
    Book book{sign_of(dir), {}, 0, 0, 0};
    std::int64_t entry_value = 0, exit_value = 0, risk = 0;
    bool any_wrong_side = false;
    r.first_entry_ts = fills.front().ts;

    for (const auto& f : fills) {
        if (f.is_entry && book.open_qty > 0) {
            // Worse than the running average means lower for longs, higher for shorts.
            // Compare price*qty against cost to stay in integers.
            if (sign_of(dir) * (checked_mul(f.price_e4, book.open_qty) - book.open_cost_e4) < 0) ++r.adverse_adds;
        }
        book.apply(f);
        r.fees_e4 = checked_add(r.fees_e4, f.fee_e4);
        const auto value = checked_mul(f.price_e4, f.qty);
        if (f.is_entry) {
            entry_value = checked_add(entry_value, value);
            r.entry_qty += f.qty;
            if (stop_e4 > 0) {
                const auto d = sign_of(dir) * (f.price_e4 - stop_e4);
                any_wrong_side |= d <= 0;
                risk = checked_add(risk, checked_mul(d, f.qty));
            }
        } else {
            exit_value = checked_add(exit_value, value);
            r.exit_qty += f.qty;
            r.last_exit_ts = f.ts;
        }
        r.peak_qty = std::max(r.peak_qty, book.open_qty);
        r.peak_notional_e4 = std::max(r.peak_notional_e4, book.open_cost_e4);
    }

    r.gross_e4 = book.realised_e4;
    r.net_e4 = checked_add(r.gross_e4, -r.fees_e4);
    r.open_qty = book.open_qty;
    r.open_cost_e4 = book.open_cost_e4;
    r.closed = book.open_qty == 0;
    r.avg_entry = to_double(entry_value) / static_cast<double>(r.entry_qty);
    if (r.exit_qty > 0) r.avg_exit = to_double(exit_value) / static_cast<double>(r.exit_qty);
    if (r.open_qty > 0) r.avg_open = to_double(r.open_cost_e4) / static_cast<double>(r.open_qty);
    if (r.closed) {
        r.holding_seconds = r.last_exit_ts - r.first_entry_ts;
        r.return_pct = 100.0 * static_cast<double>(r.net_e4) / static_cast<double>(r.peak_notional_e4);
    }
    if (stop_e4 > 0) {
        r.stop_wrong_side = any_wrong_side;
        if (!any_wrong_side) {
            r.has_risk = true;
            r.risk_e4 = risk;
            if (r.closed) r.r_multiple = static_cast<double>(r.net_e4) / static_cast<double>(risk);
            if (target_e4 > 0) {
                const double s = static_cast<double>(sign_of(dir));
                r.planned_rr = (s * (to_double(target_e4) - r.avg_entry)) / (s * (r.avg_entry - to_double(stop_e4)));
            }
        }
    }
    return r;
}

ExcursionResult analyze_excursion(Direction dir, std::vector<Fill> fills, const Candles& c, std::int64_t stop_e4,
                                  std::int64_t target_e4) {
    validate_and_sort(fills);
    ExcursionResult r;
    if (c.n == 0) return r;

    const bool is_long = dir == Direction::Long;
    const double stop = stop_e4 > 0 ? to_double(stop_e4) : kNaN;
    const double target = target_e4 > 0 ? to_double(target_e4) : kNaN;
    Book book{sign_of(dir), {}, 0, 0, 0};

    const auto confirmed = [&](double pnl, double price, std::int64_t ts) {
        if (pnl < r.mae) { r.mae = pnl; r.mae_ts = ts; r.worst_price = price; }
        if (pnl > r.mfe) { r.mfe = pnl; r.mfe_ts = ts; r.best_price = price; }
    };
    const auto possible = [&](double pnl) {
        r.mae_possible = std::min(r.mae_possible, pnl);
        r.mfe_possible = std::max(r.mfe_possible, pnl);
    };

    std::int64_t position_end = 0;  // 0 while still open
    std::size_t last_boundary = c.n;
    const std::int64_t data_end = c.ts[c.n - 1] + c.bar_seconds;

    for (std::size_t k = 0; k < fills.size(); ++k) {
        const Fill& f = fills[k];
        const std::size_t b = bar_containing(c, f.ts);
        if (b != c.n) {
            if (book.open_qty > 0) { possible(book.pnl_at(c.low[b])); possible(book.pnl_at(c.high[b])); }
            if (b != last_boundary) { ++r.bars_boundary; last_boundary = b; }
        }
        const double px = to_double(f.price_e4);
        if (book.open_qty > 0) confirmed(book.pnl_at(px), px, f.ts);
        book.apply(f);
        if (book.open_qty == 0) { position_end = f.ts; continue; }
        if (b != c.n) { possible(book.pnl_at(c.low[b])); possible(book.pnl_at(c.high[b])); }

        // Bars wholly between this fill and the next one: the position is constant,
        // so the extremes of the segment are all that matter.
        const std::int64_t seg_end = k + 1 < fills.size() ? fills[k + 1].ts : data_end;
        // The bar holding the fill is a boundary bar even when the fill is stamped at its open:
        // users record times to the minute, so the true position inside the bar is unknown.
        const std::size_t from = b != c.n ? b + 1 : first_bar_at_or_after(c, f.ts);
        const std::size_t to = first_bar_at_or_after(c, seg_end - c.bar_seconds + 1);  // one past the last bar closing by seg_end
        if (to <= from) continue;
        const std::size_t len = to - from;
        r.bars_inside += len;

        const auto lo_x = simd::min_first(c.low + from, len);
        const auto hi_x = simd::max_first(c.high + from, len);
        confirmed(book.pnl_at(lo_x.value), lo_x.value, c.ts[from + lo_x.index]);
        confirmed(book.pnl_at(hi_x.value), hi_x.value, c.ts[from + hi_x.index]);

        const auto find_touch = [&](double level, bool below, bool& hit, std::int64_t& ts) {
            if (hit || std::isnan(level)) return;
            if (below ? lo_x.value > level : hi_x.value < level) return;
            for (std::size_t i = from; i < to; ++i)
                if (below ? c.low[i] <= level : c.high[i] >= level) { hit = true; ts = c.ts[i]; return; }
        };
        find_touch(stop, is_long, r.stop_touched, r.stop_touch_ts);
        find_touch(target, !is_long, r.target_touched, r.target_touch_ts);
    }

    r.mae_possible = std::min(r.mae_possible, r.mae);
    r.mfe_possible = std::max(r.mfe_possible, r.mfe);
    r.available = r.bars_inside + r.bars_boundary > 0;
    if (position_end != 0) {
        const double gross = to_double(book.realised_e4);
        if (r.mfe > 0) { r.giveback = r.mfe - gross; if (gross > 0) r.exit_efficiency = gross / r.mfe; }
        if (r.stop_touched)
            r.held_after_stop_seconds = std::max<std::int64_t>(0, position_end - (r.stop_touch_ts + c.bar_seconds));
    }
    return r;
}

std::vector<ExecutionResult> analyze_execution(Direction dir, const std::vector<Fill>& fills, const Candles& c,
                                               double tolerance) {
    std::vector<ExecutionResult> out;
    out.reserve(fills.size());
    for (const auto& f : fills) {
        ExecutionResult e;
        e.ts = f.ts;
        const bool is_buy = (dir == Direction::Long) == f.is_entry;
        const double px = to_double(f.price_e4);
        const std::int64_t side = is_buy ? 1 : -1;
        if (f.intended_e4 > 0) {
            e.slippage_e4 = checked_mul(side * (f.price_e4 - f.intended_e4), f.qty);
            e.slippage_bps = 1e4 * static_cast<double>(side * (f.price_e4 - f.intended_e4)) / static_cast<double>(f.intended_e4);
        }
        const std::size_t b = bar_containing(c, f.ts);
        if (b != c.n) {
            e.bar_found = true;
            e.bar_low = c.low[b];
            e.bar_high = c.high[b];
            e.in_range = px >= c.low[b] - tolerance && px <= c.high[b] + tolerance;
            const double range = c.high[b] - c.low[b];
            if (e.in_range && range > 0)
                e.quality = std::clamp(is_buy ? (c.high[b] - px) / range : (px - c.low[b]) / range, 0.0, 1.0);
            const double typical = (c.high[b] + c.low[b] + c.close[b]) / 3.0;
            if (e.in_range) e.vs_typical_bps = 1e4 * static_cast<double>(side) * (px - typical) / typical;
        }
        out.push_back(e);
    }
    return out;
}

SimResult simulate_exit(Direction dir, const Candles& c, std::int64_t entry_ts, double entry_price, std::int64_t qty,
                        double stop, double target, std::int64_t end_ts) {
    SimResult r;
    const bool is_long = dir == Direction::Long;
    const double s = static_cast<double>(sign_of(dir));
    const auto finish = [&](ExitReason why, std::size_t i, double px) {
        r.reason = why;
        r.ts = c.ts[i];
        r.price = px;
        r.gross = s * (px - entry_price) * static_cast<double>(qty);
    };
    std::size_t last = c.n;
    for (std::size_t i = first_bar_at_or_after(c, entry_ts + 1); i < c.n && c.ts[i] + c.bar_seconds <= end_ts; ++i) {
        last = i;
        const bool stop_hit = !std::isnan(stop) && (is_long ? c.low[i] <= stop : c.high[i] >= stop);
        const bool target_hit = !std::isnan(target) && (is_long ? c.high[i] >= target : c.low[i] <= target);
        if (stop_hit) {
            const bool gapped = is_long ? c.open[i] < stop : c.open[i] > stop;
            const bool target_at_open = !std::isnan(target) && (is_long ? c.open[i] >= target : c.open[i] <= target);
            if (target_at_open) { finish(ExitReason::Target, i, c.open[i]); return r; }
            r.ambiguous = target_hit;
            finish(ExitReason::Stop, i, gapped ? c.open[i] : stop);
            return r;
        }
        if (target_hit) {
            const bool gapped = is_long ? c.open[i] > target : c.open[i] < target;
            finish(ExitReason::Target, i, gapped ? c.open[i] : target);
            return r;
        }
    }
    if (last != c.n) finish(ExitReason::EndOfWindow, last, c.close[last]);
    return r;
}

PostExitResult post_exit(Direction dir, const Candles& c, std::int64_t exit_ts, double exit_price, std::size_t bars) {
    PostExitResult r;
    const std::size_t from = first_bar_at_or_after(c, exit_ts + 1);
    r.bars = from < c.n ? std::min(bars, c.n - from) : 0;
    if (r.bars == 0) return r;
    const double up = std::max(0.0, simd::max_first(c.high + from, r.bars).value - exit_price);
    const double down = std::max(0.0, exit_price - simd::min_first(c.low + from, r.bars).value);
    const bool is_long = dir == Direction::Long;
    r.favourable = is_long ? up : down;
    r.adverse = is_long ? down : up;
    return r;
}

SizeResult position_size(double capital, double risk_fraction, double entry, double stop, std::int64_t lot,
                         double max_notional) {
    if (!(capital > 0) || !(risk_fraction > 0 && risk_fraction <= 1)) throw std::invalid_argument("capital and risk fraction must be positive");
    if (!(entry > 0) || !(stop > 0) || entry == stop) throw std::invalid_argument("entry and stop must be positive and different");
    if (lot < 1) throw std::invalid_argument("lot size must be at least 1");
    SizeResult r;
    r.risk_per_unit = std::abs(entry - stop);
    r.risk_budget = capital * risk_fraction;
    // The epsilon absorbs representation error such as 0.1 steps; it never buys an extra lot.
    double units = std::floor(r.risk_budget / r.risk_per_unit + 1e-9);
    if (max_notional > 0) units = std::min(units, std::floor(max_notional / entry + 1e-9));
    r.qty = static_cast<std::int64_t>(units) / lot * lot;
    r.risk_amount = r.risk_per_unit * static_cast<double>(r.qty);
    r.notional = entry * static_cast<double>(r.qty);
    return r;
}
}  // namespace ata
