#pragma once
#include "ata/types.hpp"

namespace ata::ind {
using Vec = std::vector<double>;
// Every output has one value per bar and is NaN until enough bars exist. Value i uses
// bars 0..i only, so an index cut-off is all a caller needs to avoid look-ahead.
[[nodiscard]] Vec sma(const double* x, std::size_t n, std::size_t period);
[[nodiscard]] Vec ema(const double* x, std::size_t n, std::size_t period);  ///< seeded with the SMA
[[nodiscard]] Vec rsi(const double* close, std::size_t n, std::size_t period);  ///< Wilder
[[nodiscard]] Vec atr(const Candles& c, std::size_t period);                    ///< Wilder
struct Adx { Vec adx, plus_di, minus_di; };
[[nodiscard]] Adx adx(const Candles& c, std::size_t period);
/// Volume-weighted typical price, restarting whenever the exchange-local day changes.
/// NaN where the session has no volume (indices).
[[nodiscard]] Vec session_vwap(const Candles& c, std::int64_t utc_offset_seconds);
}  // namespace ata::ind
