#include <algorithm>
#include <chrono>
#include <cstdio>
#include <random>
#include <thread>

#include "ata/indicators.hpp"
#include "ata/portfolio.hpp"
#include "ata/position.hpp"
#include "ata/simd.hpp"
using namespace ata;

static volatile double sink;
/// Median of repeated runs, in microseconds.
template <class F> double measure(F f, int reps = 31) {
    std::vector<double> t;
    for (int i = 0; i < reps; ++i) {
        const auto a = std::chrono::steady_clock::now(); f();
        t.push_back(std::chrono::duration<double, std::micro>(std::chrono::steady_clock::now() - a).count());
    }
    std::nth_element(t.begin(), t.begin() + reps / 2, t.end());
    return t[static_cast<std::size_t>(reps / 2)];
}
int main() {
    std::mt19937 g(1); std::normal_distribution<double> d(0, .5);
    const std::size_t N = 200000; double p = 25000;
    std::vector<std::int64_t> ts(N); std::vector<double> o(N), h(N), l(N), c(N), v(N, 100);
    for (std::size_t i = 0; i < N; ++i) { ts[i] = static_cast<std::int64_t>(i) * 60; o[i] = p; p += d(g); c[i] = p; h[i] = std::max(o[i], c[i]) + std::abs(d(g)); l[i] = std::min(o[i], c[i]) - std::abs(d(g)); }
    std::printf("simd=%s  hardware_threads=%u\n\n| Benchmark | Median |\n|---|---|\n", simd::level(), std::thread::hardware_concurrency());
    for (const std::size_t n : {std::size_t{375}, std::size_t{7500}, N}) {
        const int k = n < 1000 ? 1000 : 1;
        const double a = measure([&] { for (int i = 0; i < k; ++i) sink = simd::min_first_scalar(l.data() + i, n - static_cast<std::size_t>(n == N ? i : 0)).value; }) / k;
        const double b = measure([&] { for (int i = 0; i < k; ++i) sink = simd::min_first(l.data() + i, n - static_cast<std::size_t>(n == N ? i : 0)).value; }) / k;
        std::printf("| min scan, %zu bars: scalar / simd | %.3f us / %.3f us (%.1fx) |\n", n, a, b, a / b);
    }
    const auto run = [&](std::size_t n) {
        Candles cs{ts.data(), o.data(), h.data(), l.data(), c.data(), v.data(), n, 60};
        const std::vector<Fill> f{{ts[20] + 5, true, static_cast<std::int64_t>(c[20] * 1e4), 75, 0, 0}, {ts[n - 20] + 5, false, static_cast<std::int64_t>(c[n - 20] * 1e4), 75, 0, 0}};
        return measure([&] { for (int i = 0; i < 100; ++i) sink = analyze_excursion(Direction::Long, f, cs, 1, 900000000).mae; }) / 100;
    };
    std::printf("| MAE/MFE, one trade over 375 one-minute bars | %.2f us |\n| MAE/MFE, one trade over 7,500 bars | %.2f us |\n", run(375), run(7500));
    Candles cs{ts.data(), o.data(), h.data(), l.data(), c.data(), v.data(), 7500, 60};
    std::printf("| All indicators, 7,500 bars | %.1f us |\n", measure([&] { sink = ind::ema(c.data(), 7500, 20)[7000] + ind::ema(c.data(), 7500, 50)[7000] + ind::rsi(c.data(), 7500, 14)[7000] + ind::atr(cs, 14)[7000] + ind::adx(cs, 14).adx[7000] + ind::session_vwap(cs, 19800)[7000] + ind::sma(v.data(), 7500, 20)[7000]; }));
    std::vector<std::int64_t> net(10000), t2(10000); for (std::size_t i = 0; i < net.size(); ++i) { net[i] = static_cast<std::int64_t>(d(g) * 1e7); t2[i] = static_cast<std::int64_t>(i); }
    const std::vector<double> r(10000, 0.1);
    std::printf("| Portfolio statistics, 10,000 trades | %.0f us |\n", measure([&] { sink = portfolio_stats(net, r, t2, 1e6).max_drawdown; }));
    net.resize(500);
    for (const unsigned th : {1U, 2U, 4U}) std::printf("| Bootstrap, 10,000 paths x 500 trades, %u thread(s) | %.1f ms |\n", th, measure([&] { sink = bootstrap(net, 10000, 1, th).mean_lo; }, 9) / 1000);
    net.resize(50);
    std::printf("| Bootstrap, 10,000 paths x 50 trades (auto: single thread) | %.1f ms |\n", measure([&] { sink = bootstrap(net, 10000, 1, 0).mean_lo; }, 9) / 1000);
}
