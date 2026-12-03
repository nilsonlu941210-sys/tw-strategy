#!/usr/bin/env python3
"""E6: TAIEX at its prior 20-session high, with vs. without a large down candle."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

SNAPSHOT = "d6c9707d8c6f6bb8816ad056d463533857a6650001c01af6ab2ef61de8168408"
SPLIT = pd.Timestamp("2016-01-01")
HORIZONS = (5, 10, 20)
DRAWS = 5000


def make_rows(raw):
    cols = ["open", "high", "close"]
    df = raw.sort_index().copy()
    if df.index.has_duplicates or df.index.hasnans:
        raise ValueError("Trading dates must be unique and nonmissing")
    df = df.loc["2005-01-01":"2026-12-31", cols]
    if not np.isfinite(df.to_numpy()).all() or (df <= 0).any().any():
        raise ValueError("Nonpositive or missing OHLC in pinned input")

    top = df.high.shift(1).rolling(20, min_periods=20).max()
    touch = df.high.between(top * 0.99, top * 1.01) & (df.close <= top)
    black = df.close <= df.open * 0.985
    entry = df.close.shift(-1)
    for h in HORIZONS:
        df[f"r{h}"] = 100 * (df.close.shift(-(1 + h)) / entry - 1)
    df["group"] = np.select([touch & black, touch], ["event", "control"], default="other")
    df["era"] = np.where(df.index < SPLIT, "A", "B")
    df["month"] = df.index.to_period("M")
    return df.loc[top.notna() & df.r20.notna()]


def monthly_matrix(era, col):
    def grouped(group):
        return era[col].where(era.group.eq(group)).groupby(era.month).agg(["count", "sum"])
    return np.column_stack([grouped("event").to_numpy(), grouped("control").to_numpy()])


def contrast(matrix):
    with np.errstate(divide="ignore", invalid="ignore"):
        return matrix[..., 1] / matrix[..., 0] - matrix[..., 3] / matrix[..., 2]


def summarize(rows, h, rng):
    col = f"r{h}"
    mats = [monthly_matrix(rows[rows.era.eq(era)], col) for era in ("A", "B")]
    totals = np.stack([m.sum(axis=0) for m in mats])
    deltas = contrast(totals)
    weights = totals[:, 0]
    effect = float(np.average(deltas, weights=weights)) if weights.sum() else np.nan
    resampled = []
    for mat in mats:
        if len(mat):
            pick = rng.integers(0, len(mat), size=(DRAWS, len(mat)))
            resampled.append(mat[pick].sum(axis=1))
        else:
            resampled.append(np.zeros((DRAWS, 4)))
    a, b = resampled
    valid = (a[:, 0] > 0) & (a[:, 2] > 0) & (b[:, 0] > 0) & (b[:, 2] > 0)
    aa, bb = a[valid], b[valid]
    draws = (contrast(aa) * aa[:, 0] + contrast(bb) * bb[:, 0]) / (aa[:, 0] + bb[:, 0])
    clean = lambda x: float(x) if np.isfinite(x) else None
    return {
        "days": h,
        "events": [int(t) for t in totals[:, 0]],
        "controls": [int(t) for t in totals[:, 2]],
        "event_mean_pct": clean(rows.loc[rows.group.eq("event"), col].mean()),
        "control_mean_pct": clean(rows.loc[rows.group.eq("control"), col].mean()),
        "all_eligible_mean_pct": clean(rows[col].mean()),
        "within_era_diff_pp": [clean(t) for t in deltas],
        "weighted_diff_pp": clean(effect),
        "ci95_pp": np.percentile(draws, [2.5, 97.5]).tolist() if len(draws) else None,
        "valid_bootstrap": int(valid.sum()),
    }


def decision(result):
    if result["weighted_diff_pp"] is None or result["ci95_pp"] is None:
        return "insufficient_data"
    passed = (
        result["weighted_diff_pp"] <= -1.0
        and result["ci95_pp"][1] < 0
        and all(x < 0 for x in result["within_era_diff_pp"])
        and min(result["events"]) >= 10
    )
    return "passed" if passed else "not_passed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("research_data/risk_taiex.csv.gz"))
    args = parser.parse_args()
    if hashlib.sha256(args.data.read_bytes()).hexdigest() != SNAPSHOT:
        parser.error("Not the registered input snapshot; see E6 reproducibility instructions")
    raw = pd.read_csv(args.data, parse_dates=["date"]).set_index("date")
    rows = make_rows(raw)
    rng = np.random.default_rng(20261203)
    summaries = [summarize(rows, h, rng) for h in HORIZONS]
    print(json.dumps({
        "source_date_range": [str(raw.index.min().date()), str(raw.index.max().date())],
        "eligible_signal_date_range": [str(rows.index.min().date()), str(rows.index.max().date())],
        "eligible_dates": len(rows),
        "summaries": summaries,
        "decision": decision(summaries[-1]),
    }, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
