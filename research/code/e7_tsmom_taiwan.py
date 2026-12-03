#!/usr/bin/env python3
"""E7 preregistered Taiwan time-series momentum replication; see research log."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

HASHES = {
    "def_tw.csv": "bc065595c02c1fc059581b67e36c7e9d23791581b0455e30dc7541f9104cfb1a",
    "def_us.csv": "c3065fe276c75e33780e46fe187ff5cab9aaba0330448c0fad4a6798d4ec5af1",
    "risk_taiex.csv.gz": "d6c9707d8c6f6bb8816ad056d463533857a6650001c01af6ab2ef61de8168408",
}
END = pd.Timestamp("2026-10-30")
CUT = pd.Timestamp("2016-01-01")
SPLIT_DAY = pd.Timestamp("2025-06-18")
STOCK_FEES = (0.001425, 0.004425)
BOND_FEES = (0.0015, 0.0015)
BOOT = 5000


def validate(s):
    s = s.dropna().sort_index().loc[:END]
    if s.empty or s.index.has_duplicates or s.index.hasnans:
        raise ValueError(f"Missing or duplicate dates: {s.name}")
    if not (np.isfinite(s).all() and (s > 0).all()):
        raise ValueError(f"Invalid levels: {s.name}")
    return s


def total_0050(tw):
    p = validate(tw.loc[tw.id.eq("0050")].set_index("date").close)
    d = tw.loc[tw.id.eq("0050_div")].set_index("date").close.sort_index().loc[:END]
    if d.index.has_duplicates or d.isna().any() or not np.isfinite(d).all() or (d < 0).any():
        raise ValueError("Invalid 0050 dividends")
    if not d.index.isin(p.index).all() or SPLIT_DAY not in p.index:
        raise ValueError("Corporate action lacks a stock close")
    change = (p + d.reindex(p.index, fill_value=0)) / p.shift()
    change.loc[SPLIT_DAY] *= 4
    change.iloc[0] = 1
    if (change.sub(1).abs() > 0.105).any():
        raise ValueError("Unexplained 0050 daily price jump after corporate actions")
    return change.cumprod().rename("0050"), len(d)


def asof(s, days, strict):
    keys = days - pd.Timedelta(days=int(strict))
    v = s.reindex(keys, method="ffill", tolerance=pd.Timedelta(days=7 - int(strict)))
    return pd.Series(v.to_numpy(), index=days, name=s.name)


def holding_windows(stock, shy, fx):
    months = stock.index.to_period("M")
    # Reindex to every calendar month so the lag cannot skip a missing month.
    last = pd.Series(stock.index, index=months).groupby(level=0).max()
    last = last.reindex(pd.period_range(last.index.min(), last.index.max(), freq="M"))
    bond_signal = asof(shy, stock.index, strict=True) * asof(fx, stock.index, strict=True)
    observation = pd.DataFrame({"stock": stock, "bond": bond_signal}).reindex(last.array)
    observation.index = last.index
    cumret = observation / observation.shift(12) - 1
    sign = np.sign(cumret.stock - cumret.bond)
    daily_excess = stock.pct_change(fill_method=None) - bond_signal.pct_change(fill_method=None)
    # Weighted population variance of past daily returns, including the signal close.
    vol = daily_excess.ewm(com=60, min_periods=2, adjust=True).var(bias=True).mul(261).pow(0.5)
    vol_month = vol.reindex(last.array)
    vol_month.index = last.index

    joint = stock.index.intersection(shy.index)
    fx_trade = asof(fx, joint, strict=False)
    if fx_trade.isna().any():
        # A missing quote cannot be used for a switch or unrealized execution mark.
        joint = joint[fx_trade.notna()]
        fx_trade = fx_trade.loc[joint]
    first = pd.Series(joint, index=joint.to_period("M")).groupby(level=0).min()
    first = first.reindex(last.index)
    marks = pd.DataFrame({"stock": stock.reindex(joint), "bond": shy.reindex(joint) * fx_trade})
    r = marks.reindex(first.array)
    r.index = first.index
    h = r.shift(-1) / r - 1
    entry = first
    exit_ = first.shift(-1)
    result = pd.DataFrame({
        "signal_date": last.shift(1), "entry": entry, "exit": exit_,
        "sign": sign.shift(1), "vol": vol_month.shift(1),
        "stock": h.stock, "bond": h.bond,
    }).dropna()
    if result.empty or not (result.entry > result.signal_date).all() or not (result.exit > result.entry).all():
        raise ValueError("No valid next-month execution windows")
    if not pd.PeriodIndex(result.index).equals(pd.period_range(result.index[0], result.index[-1], freq="M")):
        raise ValueError("Non-contiguous holding windows; cannot treat gaps as adjacent monthly periods")
    if (result.vol <= 0).any():
        raise ValueError("Nonpositive volatility")
    return result


def invest(w, positions):
    fees = {"stock": STOCK_FEES, "bond": BOND_FEES}
    net = np.empty(len(w), dtype=float)
    prior = None
    for i, leg in enumerate(positions):
        multiplier = 1.0
        if leg != prior:
            if prior is not None:
                multiplier *= 1 - fees[prior][1]
            multiplier *= 1 - fees[leg][0]
        if i == len(w) - 1:
            multiplier *= 1 - fees[leg][1]
        net[i] = multiplier * (1 + w[leg].iat[i]) - 1
        prior = leg
    return net


def linear_cost(position):
    move = np.diff(position, prepend=0)
    fee = np.maximum(move, 0) * STOCK_FEES[0] + np.maximum(-move, 0) * STOCK_FEES[1]
    fee[-1] += abs(position[-1]) * STOCK_FEES[int(position[-1] > 0)]
    return fee


def hac_t(x):
    n = len(x)
    u = x - x.mean()
    lr = u @ u / n
    for lag in range(1, min(n, 4)):
        lr += 2 * (1 - lag / 4) * (u[lag:] @ u[:-lag] / n)
    return float(x.mean() / np.sqrt(lr / n)) if lr > 0 else None


def compare(strategy, benchmark, early, seed=20261203):
    x = strategy - benchmark
    groups = [x[early], x[~early]]
    rng = np.random.default_rng(seed)
    means = [float(g.mean()) if len(g) else None for g in groups]
    samples = [g[rng.integers(len(g), size=(BOOT, len(g)))].sum(axis=1) for g in groups if len(g)]
    ci = np.quantile(np.sum(samples, axis=0) / len(x), [0.025, 0.975])
    t = hac_t(x)
    if min(map(len, groups)) < 24 or t is None:
        verdict = "insufficient_data"
    else:
        verdict = "passed" if x.mean() > 0 and t >= 3 and ci[0] > 0 and min(means) > 0 else "not_passed"
    return {
        "monthly_diff_pp": float(100 * x.mean()),
        "early_late_diff_pp": [100 * v if v is not None else None for v in means],
        "ci95_pp": (100 * ci).tolist(),
        "hac_t": t, "verdict": verdict,
    }


def stats(r):
    eq = np.r_[1.0, np.cumprod(1 + r)]
    return {
        "monthly_avg_pct": float(100 * r.mean()),
        "cagr_pct": float(100 * (eq[-1] ** (12 / len(r)) - 1)),
        "month_end_mdd_pct": float(100 * (eq / np.maximum.accumulate(eq) - 1).min()),
    }


def analyze(stock, shy, fx):
    w = holding_windows(stock, shy, fx)
    early = (w.entry < CUT).to_numpy()
    position = (w.sign > 0).to_numpy()
    legs = np.where(position, "stock", "bond")
    b = invest(w, legs)
    bh = invest(w, ["stock"] * len(w))
    shy_hold = invest(w, ["bond"] * len(w))
    # Report the monthly signed equation separately, not a compounded strategy.
    scale = 0.4 / w.vol.to_numpy()
    signed = scale * w.sign.to_numpy()
    spread = (w.stock - w.bond).to_numpy()
    gross_a, gross_a_bh = signed * spread, scale * spread
    a, a_bh = gross_a - linear_cost(signed), gross_a_bh - linear_cost(scale)
    return {
        "dates": [str(w.entry.iloc[0].date()), str(w.exit.iloc[-1].date())],
        "months": len(w), "early_late_months": [int(early.sum()), int((~early).sum())],
        "stock_month_pct": float(100 * position.mean()), "switches": int(np.count_nonzero(np.diff(position))),
        "B": {"timing": stats(b), "buy_hold": stats(bh), "SHY_TWD": stats(shy_hold),
              "versus_buy_hold": compare(b, bh, early)},
        "A": {"gross_monthly_pct": float(100 * gross_a.mean()),
              "gross_passive_monthly_pct": float(100 * gross_a_bh.mean()),
              "gross_diff_pp": float(100 * (gross_a - gross_a_bh).mean()),
              "net_monthly_pct": float(100 * a.mean()), "net_passive_monthly_pct": float(100 * a_bh.mean()),
              "avg_abs_exposure": float(np.abs(signed).mean()),
              "max_abs_exposure": float(np.abs(signed).max()),
              "versus_scaled_passive": compare(a, a_bh, early)},
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=Path("research_data"))
    args = p.parse_args()
    for file, expected in HASHES.items():
        actual = hashlib.sha256((args.data / file).read_bytes()).hexdigest()
        if expected != actual:
            p.error(f"{file} differs from E7 snapshot; use the commits in the research log")
    tw = pd.read_csv(args.data / "def_tw.csv", dtype={"id": str}, parse_dates=["date"])
    us = pd.read_csv(args.data / "def_us.csv", parse_dates=["Date"]).set_index("Date")
    tx = pd.read_csv(args.data / "risk_taiex.csv.gz", parse_dates=["date"]).set_index("date")
    equity, dividends = total_0050(tw)
    shy, fx = validate(us.SHY), validate(us["TWD=X"])
    result = {"count_0050_dividends": dividends,
              "0050": analyze(equity, shy, fx), "TAIEX": analyze(validate(tx.close), shy, fx)}
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
