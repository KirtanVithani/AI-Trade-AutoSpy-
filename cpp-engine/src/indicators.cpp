#include "ata/indicators.hpp"

#include <algorithm>
#include <cmath>

namespace ata::ind {
namespace {
void need(std::size_t period) { if (period == 0) throw std::invalid_argument("period must be positive"); }
double true_range(const Candles& c, std::size_t i) {
    const double hl = c.high[i] - c.low[i];
    if (i == 0) return hl;
    return std::max({hl, std::abs(c.high[i] - c.close[i - 1]), std::abs(c.low[i] - c.close[i - 1])});
}
}  // namespace

Vec sma(const double* x, std::size_t n, std::size_t period) {
    need(period);
    Vec out(n, kNaN);
    // Each window is summed afresh: a running add/subtract sum drifts, and would make a
    // value depend on how much history happened to be loaded.
    for (std::size_t i = period - 1; i < n; ++i) {
        double s = 0;
        for (std::size_t k = i + 1 - period; k <= i; ++k) s += x[k];
        out[i] = s / static_cast<double>(period);
    }
    return out;
}

Vec ema(const double* x, std::size_t n, std::size_t period) {
    need(period);
    Vec out(n, kNaN);
    if (n < period) return out;
    double s = 0;
    for (std::size_t i = 0; i < period; ++i) s += x[i];
    double e = s / static_cast<double>(period);
    out[period - 1] = e;
    const double k = 2.0 / (static_cast<double>(period) + 1.0);
    for (std::size_t i = period; i < n; ++i) { e += k * (x[i] - e); out[i] = e; }
    return out;
}

Vec rsi(const double* c, std::size_t n, std::size_t period) {
    need(period);
    Vec out(n, kNaN);
    if (n <= period) return out;
    const double p = static_cast<double>(period);
    double up = 0, dn = 0;
    for (std::size_t i = 1; i <= period; ++i) { const double d = c[i] - c[i - 1]; (d > 0 ? up : dn) += std::abs(d); }
    up /= p; dn /= p;
    const auto value = [&] { return up + dn == 0 ? 50.0 : 100.0 * up / (up + dn); };
    out[period] = value();
    for (std::size_t i = period + 1; i < n; ++i) {
        const double d = c[i] - c[i - 1];
        up = (up * (p - 1) + std::max(d, 0.0)) / p;
        dn = (dn * (p - 1) + std::max(-d, 0.0)) / p;
        out[i] = value();
    }
    return out;
}

Vec atr(const Candles& c, std::size_t period) {
    need(period);
    Vec out(c.n, kNaN);
    if (c.n < period) return out;
    const double p = static_cast<double>(period);
    double a = 0;
    for (std::size_t i = 0; i < period; ++i) a += true_range(c, i);
    a /= p;
    out[period - 1] = a;
    for (std::size_t i = period; i < c.n; ++i) { a = (a * (p - 1) + true_range(c, i)) / p; out[i] = a; }
    return out;
}

Adx adx(const Candles& c, std::size_t period) {
    need(period);
    Adx r{Vec(c.n, kNaN), Vec(c.n, kNaN), Vec(c.n, kNaN)};
    if (c.n <= period) return r;
    const double p = static_cast<double>(period);
    double tr = 0, pdm = 0, mdm = 0, dx_sum = 0, a = kNaN;
    std::size_t dx_n = 0;
    for (std::size_t i = 1; i < c.n; ++i) {
        const double up = c.high[i] - c.high[i - 1], dn = c.low[i - 1] - c.low[i];
        const double plus = up > dn && up > 0 ? up : 0, minus = dn > up && dn > 0 ? dn : 0;
        if (i <= period) { tr += true_range(c, i); pdm += plus; mdm += minus; }
        else { tr += true_range(c, i) - tr / p; pdm += plus - pdm / p; mdm += minus - mdm / p; }
        if (i < period) continue;
        const double pdi = tr > 0 ? 100 * pdm / tr : 0, mdi = tr > 0 ? 100 * mdm / tr : 0;
        r.plus_di[i] = pdi; r.minus_di[i] = mdi;
        const double dx = pdi + mdi > 0 ? 100 * std::abs(pdi - mdi) / (pdi + mdi) : 0;
        if (dx_n < period) { dx_sum += dx; if (++dx_n == period) a = dx_sum / p; }
        else a = (a * (p - 1) + dx) / p;
        if (dx_n >= period) r.adx[i] = a;
    }
    return r;
}

Vec session_vwap(const Candles& c, std::int64_t offset) {
    Vec out(c.n, kNaN);
    double pv = 0, v = 0;
    std::int64_t day = std::numeric_limits<std::int64_t>::min();
    for (std::size_t i = 0; i < c.n; ++i) {
        const std::int64_t d = (c.ts[i] + offset) / 86'400;
        if (d != day) { day = d; pv = v = 0; }
        pv += (c.high[i] + c.low[i] + c.close[i]) / 3.0 * c.volume[i];
        v += c.volume[i];
        if (v > 0) out[i] = pv / v;
    }
    return out;
}
}  // namespace ata::ind
