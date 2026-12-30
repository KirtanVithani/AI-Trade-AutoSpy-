#include <pybind11/numpy.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

#include <cmath>
#include <optional>
#include <string>

#include "ata/indicators.hpp"
#include "ata/portfolio.hpp"
#include "ata/position.hpp"
#include "ata/simd.hpp"

namespace py = pybind11;
using namespace ata;
using I64 = py::array_t<std::int64_t, py::array::c_style | py::array::forcecast>;
using F64 = py::array_t<double, py::array::c_style | py::array::forcecast>;

namespace {
/// Undefined metrics become None, never NaN or a made-up zero.
py::object opt(double x) { return std::isfinite(x) ? py::object(py::float_(x)) : py::object(py::none()); }
py::object opt_ts(std::int64_t t) { return t ? py::object(py::int_(t)) : py::object(py::none()); }

Direction dir_of(const std::string& s) {
    if (s == "LONG") return Direction::Long;
    if (s == "SHORT") return Direction::Short;
    throw std::invalid_argument("direction must be LONG or SHORT");
}

/// fills: rows of (ts, is_entry, price_e4, qty, fee_e4, intended_e4)
std::vector<Fill> fills_of(const I64& a) {
    if (a.ndim() != 2 || a.shape(1) != 6) throw std::invalid_argument("fills must have shape (n, 6)");
    const auto v = a.unchecked<2>();
    std::vector<Fill> out;
    for (py::ssize_t i = 0; i < v.shape(0); ++i) out.push_back({v(i, 0), v(i, 1) != 0, v(i, 2), v(i, 3), v(i, 4), v(i, 5)});
    return out;
}

/// Holds references so the numpy buffers outlive GIL-free sections.
struct CandleArrays {
    I64 ts; F64 o, h, l, c, v; std::int64_t bar;
    [[nodiscard]] Candles view() const {
        const auto n = ts.size();
        for (const auto* a : {&o, &h, &l, &c, &v}) if (a->size() != n) throw std::invalid_argument("candle columns differ in length");
        if (bar <= 0) throw std::invalid_argument("bar_seconds must be positive");
        const auto* t = ts.data();
        for (py::ssize_t i = 0; i < n; ++i) {
            if (i && t[i] <= t[i - 1]) throw std::invalid_argument("candles must be strictly increasing in time");
            if (!std::isfinite(o.data()[i]) || !std::isfinite(h.data()[i]) || !std::isfinite(l.data()[i]) || !std::isfinite(c.data()[i]) || !std::isfinite(v.data()[i]))
                throw std::invalid_argument("candles contain non-finite values");
        }
        return {t, o.data(), h.data(), l.data(), c.data(), v.data(), static_cast<std::size_t>(n), bar};
    }
};
CandleArrays candles_of(const py::tuple& t, std::int64_t bar) {
    if (t.size() != 6) throw std::invalid_argument("candles must be (ts, open, high, low, close, volume)");
    return {t[0].cast<I64>(), t[1].cast<F64>(), t[2].cast<F64>(), t[3].cast<F64>(), t[4].cast<F64>(), t[5].cast<F64>(), bar};
}
F64 arr(const std::vector<double>& v) { return F64(static_cast<py::ssize_t>(v.size()), v.data()); }
}  // namespace

PYBIND11_MODULE(_core, m) {
    m.doc() = "Deterministic trade analytics (C++20)";
    m.attr("__version__") = ATA_VERSION;
    m.attr("SCALE") = kScale;
    m.def("simd_level", &simd::level);

    m.def("analyze_position", [](const std::string& d, const I64& fills, std::int64_t stop, std::int64_t target) {
        const auto r = analyze_position(dir_of(d), fills_of(fills), stop, target);
        py::dict o;
        o["gross_e4"] = r.gross_e4; o["fees_e4"] = r.fees_e4; o["net_e4"] = r.net_e4;
        o["entry_qty"] = r.entry_qty; o["exit_qty"] = r.exit_qty; o["open_qty"] = r.open_qty; o["peak_qty"] = r.peak_qty;
        o["peak_notional_e4"] = r.peak_notional_e4; o["open_cost_e4"] = r.open_cost_e4;
        o["avg_entry"] = opt(r.avg_entry); o["avg_exit"] = opt(r.avg_exit); o["avg_open"] = opt(r.avg_open);
        o["return_pct"] = opt(r.return_pct);
        o["first_entry_ts"] = r.first_entry_ts; o["last_exit_ts"] = opt_ts(r.last_exit_ts);
        o["holding_seconds"] = r.closed ? py::object(py::int_(r.holding_seconds)) : py::object(py::none());
        o["closed"] = r.closed; o["stop_wrong_side"] = r.stop_wrong_side;
        o["risk_e4"] = r.has_risk ? py::object(py::int_(r.risk_e4)) : py::object(py::none());
        o["r_multiple"] = opt(r.r_multiple); o["planned_rr"] = opt(r.planned_rr); o["adverse_adds"] = r.adverse_adds;
        return o;
    }, py::arg("direction"), py::arg("fills"), py::arg("stop_e4") = 0, py::arg("target_e4") = 0);

    m.def("analyze_excursion", [](const std::string& d, const I64& fills, const py::tuple& c, std::int64_t bar, std::int64_t stop, std::int64_t target) {
        const auto hold = candles_of(c, bar); const auto v = hold.view(); const auto f = fills_of(fills); const auto dir = dir_of(d);
        ExcursionResult r;
        { py::gil_scoped_release nogil; r = analyze_excursion(dir, f, v, stop, target); }
        py::dict o;
        o["available"] = r.available;
        o["mae"] = r.mae; o["mfe"] = r.mfe; o["mae_possible"] = r.mae_possible; o["mfe_possible"] = r.mfe_possible;
        o["worst_price"] = opt(r.worst_price); o["best_price"] = opt(r.best_price);
        o["mae_ts"] = opt_ts(r.mae_ts); o["mfe_ts"] = opt_ts(r.mfe_ts);
        o["exit_efficiency"] = opt(r.exit_efficiency); o["giveback"] = opt(r.giveback);
        o["stop_touched"] = r.stop_touched; o["target_touched"] = r.target_touched;
        o["stop_touch_ts"] = opt_ts(r.stop_touch_ts); o["target_touch_ts"] = opt_ts(r.target_touch_ts);
        o["held_after_stop_seconds"] = r.held_after_stop_seconds;
        o["bars_inside"] = r.bars_inside; o["bars_boundary"] = r.bars_boundary;
        return o;
    }, py::arg("direction"), py::arg("fills"), py::arg("candles"), py::arg("bar_seconds"), py::arg("stop_e4") = 0, py::arg("target_e4") = 0);

    m.def("analyze_execution", [](const std::string& d, const I64& fills, const py::tuple& c, std::int64_t bar, double tol) {
        const auto hold = candles_of(c, bar);
        const auto f = fills_of(fills);
        const auto rs = analyze_execution(dir_of(d), f, hold.view(), tol);
        py::list out;
        for (std::size_t i = 0; i < rs.size(); ++i) {
            const auto& e = rs[i];
            py::dict o;
            o["ts"] = e.ts; o["bar_found"] = e.bar_found; o["in_range"] = e.in_range; o["quality"] = opt(e.quality);
            o["vs_typical_bps"] = opt(e.vs_typical_bps);
            o["slippage_e4"] = f[i].intended_e4 > 0 ? py::object(py::int_(e.slippage_e4)) : py::object(py::none());
            o["slippage_bps"] = opt(e.slippage_bps); o["bar_low"] = opt(e.bar_low); o["bar_high"] = opt(e.bar_high);
            out.append(o);
        }
        return out;
    }, py::arg("direction"), py::arg("fills"), py::arg("candles"), py::arg("bar_seconds"), py::arg("tolerance") = 0.0);

    m.def("simulate_exit", [](const std::string& d, const py::tuple& c, std::int64_t bar, std::int64_t entry_ts, double entry, std::int64_t qty,
                              std::optional<double> stop, std::optional<double> target, std::int64_t end_ts) {
        const auto hold = candles_of(c, bar);
        const auto r = simulate_exit(dir_of(d), hold.view(), entry_ts, entry, qty, stop.value_or(kNaN), target.value_or(kNaN), end_ts);
        static constexpr const char* names[] = {"none", "stop", "target", "end"};
        py::dict o;
        o["reason"] = names[static_cast<int>(r.reason)]; o["ts"] = opt_ts(r.ts); o["price"] = opt(r.price);
        o["gross"] = opt(r.gross); o["ambiguous"] = r.ambiguous;
        return o;
    }, py::arg("direction"), py::arg("candles"), py::arg("bar_seconds"), py::arg("entry_ts"), py::arg("entry_price"), py::arg("qty"),
       py::arg("stop"), py::arg("target"), py::arg("end_ts"));

    m.def("post_exit", [](const std::string& d, const py::tuple& c, std::int64_t bar, std::int64_t ts, double px, std::size_t bars) {
        const auto hold = candles_of(c, bar);
        const auto r = post_exit(dir_of(d), hold.view(), ts, px, bars);
        py::dict o; o["bars"] = r.bars; o["favourable"] = r.favourable; o["adverse"] = r.adverse; return o;
    }, py::arg("direction"), py::arg("candles"), py::arg("bar_seconds"), py::arg("exit_ts"), py::arg("exit_price"), py::arg("bars"));

    m.def("position_size", [](double cap, double rf, double e, double s, std::int64_t lot, double max_notional) {
        const auto r = position_size(cap, rf, e, s, lot, max_notional);
        py::dict o; o["qty"] = r.qty; o["risk_per_unit"] = r.risk_per_unit; o["risk_budget"] = r.risk_budget;
        o["risk_amount"] = r.risk_amount; o["notional"] = r.notional; return o;
    }, py::arg("capital"), py::arg("risk_fraction"), py::arg("entry"), py::arg("stop"), py::arg("lot") = 1, py::arg("max_notional") = 0.0);

    m.def("portfolio_stats", [](const std::vector<std::int64_t>& net, const std::vector<double>& r, const std::vector<std::int64_t>& ts, double cap) {
        const auto s = portfolio_stats(net, r, ts, cap);
        py::dict o;
        o["trades"] = s.trades; o["wins"] = s.wins; o["losses"] = s.losses; o["breakeven"] = s.breakeven;
        o["net_e4"] = s.net_e4; o["gross_profit_e4"] = s.gross_profit_e4; o["gross_loss_e4"] = s.gross_loss_e4;
        o["win_rate"] = opt(s.win_rate); o["win_rate_lo"] = opt(s.win_rate_lo); o["win_rate_hi"] = opt(s.win_rate_hi);
        o["profit_factor"] = opt(s.profit_factor); o["expectancy"] = opt(s.expectancy);
        o["avg_win"] = opt(s.avg_win); o["avg_loss"] = opt(s.avg_loss); o["payoff"] = opt(s.payoff); o["stdev"] = opt(s.stdev);
        o["r_trades"] = s.r_trades; o["expectancy_r"] = opt(s.expectancy_r); o["sqn"] = opt(s.sqn);
        o["max_drawdown"] = s.max_drawdown; o["max_drawdown_pct"] = opt(s.max_drawdown_pct); o["current_drawdown"] = s.current_drawdown;
        o["dd_peak_ts"] = opt_ts(s.dd_peak_ts); o["dd_trough_ts"] = opt_ts(s.dd_trough_ts); o["dd_recovery_ts"] = opt_ts(s.dd_recovery_ts);
        o["max_win_streak"] = s.max_win_streak; o["max_loss_streak"] = s.max_loss_streak;
        o["largest_win_e4"] = s.largest_win_e4; o["largest_loss_e4"] = s.largest_loss_e4;
        o["equity_ts"] = s.equity_ts; o["equity_e4"] = s.equity_e4; o["drawdown_e4"] = s.drawdown_e4;
        return o;
    }, py::arg("net_e4"), py::arg("r_multiples"), py::arg("close_ts"), py::arg("capital") = 0.0);

    m.def("bootstrap", [](const std::vector<std::int64_t>& net, std::size_t paths, std::uint64_t seed, unsigned threads) {
        BootstrapResult r;
        { py::gil_scoped_release nogil; r = bootstrap(net, paths, seed, threads); }
        py::dict o; o["paths"] = r.paths; o["trades"] = r.trades; o["mean_lo"] = opt(r.mean_lo); o["mean_hi"] = opt(r.mean_hi);
        o["prob_mean_le_zero"] = opt(r.prob_mean_le_zero); o["dd_median"] = opt(r.dd_median); o["dd_p95"] = opt(r.dd_p95);
        return o;
    }, py::arg("net_e4"), py::arg("paths") = 10000, py::arg("seed") = 42, py::arg("threads") = 0);

    m.def("indicators", [](const py::tuple& c, std::int64_t bar, std::int64_t offset) {
        const auto hold = candles_of(c, bar); const auto v = hold.view();
        py::dict o;
        o["ema20"] = arr(ind::ema(v.close, v.n, 20)); o["ema50"] = arr(ind::ema(v.close, v.n, 50));
        o["rsi14"] = arr(ind::rsi(v.close, v.n, 14)); o["atr14"] = arr(ind::atr(v, 14));
        const auto a = ind::adx(v, 14);
        o["adx14"] = arr(a.adx); o["plus_di"] = arr(a.plus_di); o["minus_di"] = arr(a.minus_di);
        o["vwap"] = arr(ind::session_vwap(v, offset)); o["vol_sma20"] = arr(ind::sma(v.volume, v.n, 20));
        return o;
    }, py::arg("candles"), py::arg("bar_seconds"), py::arg("utc_offset_seconds") = 19800);
}
