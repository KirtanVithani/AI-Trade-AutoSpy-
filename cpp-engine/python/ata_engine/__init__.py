"""Python facade over the C++ analytics engine.

There is deliberately no pure-Python fallback: every financial number in the
application comes from one implementation. If the extension is missing we fail loudly.
"""
try:
    from ._core import (  # noqa: F401
        SCALE, __version__, analyze_execution, analyze_excursion, analyze_position,
        bootstrap, indicators, portfolio_stats, position_size, post_exit, simd_level,
        simulate_exit,
    )
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "The compiled C++ engine (ata_engine._core) is not available. "
        "Build it with `pip install ./cpp-engine` (needs a C++20 compiler)."
    ) from exc
