"""Does anything you knew at entry separate your winners from your losers?

Most personal journals are too small for this question, so the module's main job is to
say "no" reliably. Results are shown as usable only if out-of-sample tests beat a
model that knows nothing but your win rate.
"""
from __future__ import annotations

import warnings
from functools import partial

import numpy as np

from ..models import Trade
from ..timeutil import ist

MIN_TRADES, MIN_CLASS, MIN_UNUSUAL = 60, 15, 25
FEATURES = {
    "hour": "Time of day", "weekday": "Day of week", "is_long": "Long or short", "planned_rr": "Planned reward to risk", "risk_ratio": "Size of planned risk",
    "since_last": "Time since your last exit", "last_result": "Whether the last trade won", "nth_today": "Trade number that day",
    "rsi": "RSI toward the trade", "adx": "Trend strength", "vwap": "Distance from VWAP", "runup": "Move just before entry",
    "volatility": "Volatility percentile", "session_pos": "Place in the day's range", "with_trend": "With the daily trend",
}


def _scaled(e: dict, key: str, sign: float = 1.0) -> float:
    return float("nan") if e.get(key) is None else sign * e[key]


def build_features(trades: list[Trade], autopsies: dict[int, dict]) -> np.ndarray:
    """One row per trade. Every value was knowable at entry; missing stays NaN."""
    rows, nan = [], float("nan")
    closed = sorted((t for t in trades if t.closed_ts), key=lambda t: t.closed_ts)
    for t in trades:
        known = [x for x in closed if x.closed_ts <= t.opened_ts and x.id != t.id]
        last = known[-1] if known else None
        sign = 1 if t.direction == "LONG" else -1
        a = autopsies.get(t.id)
        ctx = (a or {}).get("context") or {}
        e, d = (ctx.get("entry") or {}) if a and a["trusted"] else {}, ctx.get("daily") or {}
        when = ist(t.opened_ts)
        g = partial(_scaled, e)
        med = float(np.median([x.metrics["risk"] for x in known[-30:] if x.metrics.get("risk")] or [nan]))
        trend = {"up": 1, "down": -1, "range": 0, "mixed": 0}.get(d.get("trend"), nan)
        rsi, pos = g("rsi"), g("session_position")
        rows.append([
            when.hour + when.minute / 60, when.weekday(), t.direction == "LONG",
            t.metrics["planned_rr"] if t.metrics.get("planned_rr") is not None else nan,
            t.metrics["risk"] / med if t.metrics.get("risk") else nan,
            min(1440.0, (t.opened_ts - last.closed_ts) / 60) if last else nan, float(last.metrics["net"] > 0) if last else nan,
            1 + sum(1 for x in trades if ist(x.opened_ts).date() == when.date() and (x.opened_ts, x.id) < (t.opened_ts, t.id)),
            rsi if sign > 0 else 100 - rsi, g("adx"), g("vwap_distance_atr", sign), g("runup_atr", sign), g("atr_percentile"),
            pos if sign > 0 else 1 - pos, sign * trend,
        ])
    return np.array(rows, dtype=float).reshape(-1, len(FEATURES))


def _models():
    from sklearn.impute import SimpleImputer
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    out = {"Logistic regression": lambda: make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler(), LogisticRegression(C=0.1, max_iter=1000))}
    note = None
    try:
        from xgboost import XGBClassifier

        out["XGBoost"] = lambda: XGBClassifier(
            n_estimators=60, max_depth=2, learning_rate=0.05, subsample=0.8, colsample_bytree=0.8, min_child_weight=5, reg_lambda=5, random_state=0, n_jobs=1)
    except Exception:  # on macOS the wheel needs libomp
        note = "XGBoost could not load, so only logistic regression was tested. On a Mac, run: brew install libomp"
    return out, note


def edge_test(trades: list[Trade], autopsies: dict[int, dict]) -> dict:
    from sklearn.inspection import permutation_importance
    from sklearn.metrics import log_loss, roc_auc_score

    closed = [t for t in trades if t.closed_ts]
    y = np.array([t.metrics["net"] > 0 for t in closed], dtype=int)
    n, minority = len(y), int(min(y.sum(), len(y) - y.sum())) if len(y) else 0
    if n < MIN_TRADES or minority < MIN_CLASS:
        return {"status": "not_enough", "trades": n, "needed": MIN_TRADES,
                "message": f"Needs at least {MIN_TRADES} closed trades with {MIN_CLASS} wins and {MIN_CLASS} losses. You have {n}, with {int(y.sum())} wins."}
    X = build_features(closed, autopsies)
    opened, done = np.array([t.opened_ts for t in closed]), np.array([t.closed_ts for t in closed])
    makers, note = _models()
    folds = np.array_split(np.arange(n // 2, n), 4)
    preds = {k: np.full(n, np.nan) for k in [*makers, "base"]}
    for test in folds:
        # Walk forward: train only on trades already closed when the test block starts.
        train = np.flatnonzero(done <= opened[test[0]])
        if len(train) < 20 or len(set(y[train])) < 2:
            continue
        preds["base"][test] = (y[train].sum() + 1) / (len(train) + 2)
        for k, make in makers.items():
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                preds[k][test] = make().fit(X[train], y[train]).predict_proba(X[test])[:, 1]
    ok = np.isfinite(preds["base"])
    if ok.sum() < 20 or len(set(y[ok])) < 2:
        return {"status": "not_enough", "trades": n, "needed": MIN_TRADES, "message": "Too few trades could be tested out of sample. Add more closed trades."}
    base = log_loss(y[ok], preds["base"][ok])
    rng, results = np.random.default_rng(0), []
    for k in makers:
        p, yy = preds[k][ok], y[ok]
        boots = []
        for _ in range(1000):
            i = rng.integers(0, len(yy), len(yy))
            if 0 < yy[i].sum() < len(yy):
                boots.append(roc_auc_score(yy[i], p[i]))
        # Several models are tried, so each must clear a stricter bar than 95%.
        lo, hi = np.quantile(boots, [0.025 / len(makers), 1 - 0.025 / len(makers)])
        ll = log_loss(yy, p)
        results.append({"model": k, "auc": float(roc_auc_score(yy, p)), "auc_lo": float(lo), "auc_hi": float(hi), "log_loss": float(ll),
                        "baseline_log_loss": float(base), "usable": bool(lo > 0.5 and ll < base)})
    good = sorted((r for r in results if r["usable"]), key=lambda r: r["log_loss"])
    drivers = []
    if good:
        cut = folds[-1]
        train = np.flatnonzero(done <= opened[cut[0]])
        fitted = makers[good[0]["model"]]().fit(X[train], y[train])
        if len(set(y[cut])) == 2:
            imp = permutation_importance(fitted, X[cut], y[cut], scoring="neg_log_loss", n_repeats=30, random_state=0)
            names = list(FEATURES.values())
            drivers = [{"name": names[i], "importance": float(imp.importances_mean[i])} for i in np.argsort(-imp.importances_mean)[:5]
                       if imp.importances_mean[i] > 2 * imp.importances_std[i] > 0]
    return {
        "status": "usable" if good else "no_pattern", "trades": n, "tested": int(ok.sum()), "models": results, "drivers": drivers, "note": note,
        "message": "Conditions at entry carry some information about your results. Treat it as a lead to investigate, not a forecast." if good
        else "No dependable pattern. On trades the models had not seen, they did no better than guessing from your win rate.",
    }


def unusual(trades: list[Trade], autopsies: dict[int, dict]) -> dict:
    """Trades that look least like your others (IsolationForest), with the features that stand out."""
    from sklearn.ensemble import IsolationForest

    if len(trades) < MIN_UNUSUAL:
        return {"status": "not_enough", "needed": MIN_UNUSUAL, "items": []}
    X = build_features(trades, autopsies)
    med = np.array([np.median(c[np.isfinite(c)]) if np.isfinite(c).any() else 0.0 for c in X.T])
    F = np.where(np.isfinite(X), X, med)
    score = -IsolationForest(n_estimators=200, random_state=0).fit(F).score_samples(F)
    mad = np.array([np.median(np.abs(c - m)) for c, m in zip(F.T, med, strict=True)]) * 1.4826
    sd = F.std(axis=0)
    z = (F - med) / np.where(mad > 0, mad, np.where(sd > 0, sd, 1))
    names = list(FEATURES.values())
    items = []
    for i in np.argsort(-score)[: max(1, len(trades) // 20)]:
        why = [{"name": names[j], "direction": "high" if z[i, j] > 0 else "low"} for j in np.argsort(-np.abs(z[i]))[:2] if abs(z[i, j]) >= 2]
        if why:
            items.append({"trade_id": trades[i].id, "score": float(score[i]), "why": why})
    return {"status": "ok", "items": items}
