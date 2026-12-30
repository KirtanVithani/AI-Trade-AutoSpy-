#include "ata/simd.hpp"

#if defined(__x86_64__) && (defined(__GNUC__) || defined(__clang__))
#define ATA_AVX2 1
#include <immintrin.h>
#elif defined(__aarch64__)
#define ATA_NEON 1
#include <arm_neon.h>
#endif

namespace ata::simd {
namespace {

std::size_t first_equal(const double* x, std::size_t n, double v) noexcept {
    for (std::size_t i = 0; i < n; ++i)
        if (x[i] == v) return i;
    return n;
}

#if ATA_AVX2
template <bool Max>
__attribute__((target("avx2"), always_inline)) inline __m256d pick(const __m256d& a, const __m256d& b) noexcept {
    if constexpr (Max) return _mm256_max_pd(a, b); else return _mm256_min_pd(a, b);
}
template <bool Max>
__attribute__((target("avx2"))) Extreme extreme_avx2(const double* x, std::size_t n) noexcept {
    // Four accumulators hide the 4-cycle latency of vminpd/vmaxpd.
    __m256d a = _mm256_loadu_pd(x), b = _mm256_loadu_pd(x + 4), c = _mm256_loadu_pd(x + 8), d = _mm256_loadu_pd(x + 12);
    std::size_t i = 16;
    for (; i + 16 <= n; i += 16) {
        a = pick<Max>(a, _mm256_loadu_pd(x + i));
        b = pick<Max>(b, _mm256_loadu_pd(x + i + 4));
        c = pick<Max>(c, _mm256_loadu_pd(x + i + 8));
        d = pick<Max>(d, _mm256_loadu_pd(x + i + 12));
    }
    alignas(32) double lanes[4];
    _mm256_store_pd(lanes, pick<Max>(pick<Max>(a, b), pick<Max>(c, d)));
    double best = lanes[0];
    for (int k = 1; k < 4; ++k)
        if (Max ? lanes[k] > best : lanes[k] < best) best = lanes[k];
    for (; i < n; ++i)
        if (Max ? x[i] > best : x[i] < best) best = x[i];
    // Locate the first occurrence.
    const __m256d v = _mm256_set1_pd(best);
    std::size_t j = 0;
    for (; j + 4 <= n; j += 4) {
        const int m = _mm256_movemask_pd(_mm256_cmp_pd(_mm256_loadu_pd(x + j), v, _CMP_EQ_OQ));
        if (m) { j += static_cast<std::size_t>(__builtin_ctz(static_cast<unsigned>(m))); return {x[j], j}; }
    }
    j += first_equal(x + j, n - j, best);
    return {x[j], j};
}
bool has_avx2() noexcept {
    static const bool ok = __builtin_cpu_supports("avx2");
    return ok;
}
#endif

#if ATA_NEON
template <bool Max>
Extreme extreme_neon(const double* x, std::size_t n) noexcept {
    const auto pick = [](float64x2_t p, float64x2_t q) {
        if constexpr (Max) return vmaxq_f64(p, q); else return vminq_f64(p, q);
    };
    float64x2_t a = vld1q_f64(x), b = vld1q_f64(x + 2), c = vld1q_f64(x + 4), d = vld1q_f64(x + 6);
    std::size_t i = 8;
    for (; i + 8 <= n; i += 8) {
        a = pick(a, vld1q_f64(x + i));
        b = pick(b, vld1q_f64(x + i + 2));
        c = pick(c, vld1q_f64(x + i + 4));
        d = pick(d, vld1q_f64(x + i + 6));
    }
    const float64x2_t m = pick(pick(a, b), pick(c, d));
    double best = Max ? vmaxvq_f64(m) : vminvq_f64(m);
    for (; i < n; ++i)
        if (Max ? x[i] > best : x[i] < best) best = x[i];
    const std::size_t j = first_equal(x, n, best);
    return {x[j], j};
}
#endif

}  // namespace

Extreme min_first_scalar(const double* x, std::size_t n) noexcept {
    std::size_t k = 0;
    for (std::size_t i = 1; i < n; ++i)
        if (x[i] < x[k]) k = i;
    return {x[k], k};
}
Extreme max_first_scalar(const double* x, std::size_t n) noexcept {
    std::size_t k = 0;
    for (std::size_t i = 1; i < n; ++i)
        if (x[i] > x[k]) k = i;
    return {x[k], k};
}

Extreme min_first(const double* x, std::size_t n) noexcept {
#if ATA_AVX2
    if (n >= 32 && has_avx2()) return extreme_avx2<false>(x, n);
#elif ATA_NEON
    if (n >= 16) return extreme_neon<false>(x, n);
#endif
    return min_first_scalar(x, n);
}
Extreme max_first(const double* x, std::size_t n) noexcept {
#if ATA_AVX2
    if (n >= 32 && has_avx2()) return extreme_avx2<true>(x, n);
#elif ATA_NEON
    if (n >= 16) return extreme_neon<true>(x, n);
#endif
    return max_first_scalar(x, n);
}

const char* level() noexcept {
#if ATA_AVX2
    return has_avx2() ? "avx2" : "scalar";
#elif ATA_NEON
    return "neon";
#else
    return "scalar";
#endif
}
}  // namespace ata::simd
