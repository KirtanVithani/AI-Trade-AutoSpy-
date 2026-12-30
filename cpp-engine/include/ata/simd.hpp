#pragma once
#include <cstddef>

namespace ata::simd {
struct Extreme {
    double value;
    std::size_t index;  ///< first index holding the extreme, so ties resolve identically everywhere
};
/// n must be > 0 and inputs NaN-free. Min/max are associative, so the vector and
/// scalar paths return bit-identical results (unlike vectorised floating-point sums,
/// which this engine avoids on purpose).
[[nodiscard]] Extreme min_first(const double* x, std::size_t n) noexcept;
[[nodiscard]] Extreme max_first(const double* x, std::size_t n) noexcept;
[[nodiscard]] Extreme min_first_scalar(const double* x, std::size_t n) noexcept;
[[nodiscard]] Extreme max_first_scalar(const double* x, std::size_t n) noexcept;
[[nodiscard]] const char* level() noexcept;
}  // namespace ata::simd
