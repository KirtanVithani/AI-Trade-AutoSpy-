#pragma once
#include <cstddef>
#include <cstdint>
#include <limits>
#include <stdexcept>
#include <vector>

namespace ata {

/// Money and prices are integers in units of 1/10,000 rupee. P&L is therefore
/// exact: no accumulation error, and summation order cannot change a result.
inline constexpr std::int64_t kScale = 10'000;
inline constexpr double kNaN = std::numeric_limits<double>::quiet_NaN();

[[nodiscard]] constexpr double to_double(std::int64_t e4) noexcept {
    return static_cast<double>(e4) / static_cast<double>(kScale);
}

[[nodiscard]] inline std::int64_t checked_mul(std::int64_t a, std::int64_t b) {
    constexpr auto hi = std::numeric_limits<std::int64_t>::max();
    const auto mag = [](std::int64_t x) { return x < 0 ? -x : x; };
    if (a != 0 && b != 0 && mag(a) > hi / mag(b)) throw std::overflow_error("monetary value overflows 64 bits");
    return a * b;
}
[[nodiscard]] inline std::int64_t checked_add(std::int64_t a, std::int64_t b) {
    constexpr auto hi = std::numeric_limits<std::int64_t>::max();
    if ((b > 0 && a > hi - b) || (b < 0 && a < -hi - b)) throw std::overflow_error("monetary value overflows 64 bits");
    return a + b;
}

enum class Direction : int { Long = 1, Short = -1 };
[[nodiscard]] constexpr std::int64_t sign_of(Direction d) noexcept { return static_cast<std::int64_t>(d); }

struct Fill {
    std::int64_t ts{};        ///< epoch seconds, UTC
    bool is_entry{};
    std::int64_t price_e4{};
    std::int64_t qty{};
    std::int64_t fee_e4{};
    std::int64_t intended_e4{};  ///< 0 = not supplied
};

/// Non-owning structure-of-arrays view, sorted by ts ascending; ts is the bar open time.
struct Candles {
    const std::int64_t* ts{};
    const double* open{};
    const double* high{};
    const double* low{};
    const double* close{};
    const double* volume{};
    std::size_t n{};
    std::int64_t bar_seconds{60};
};

}  // namespace ata
