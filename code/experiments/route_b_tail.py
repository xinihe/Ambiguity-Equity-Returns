#!/usr/bin/env python3
"""Tail-trimming robustness for the negative CEA quintile spread.

Produces, for each horizon:
  - baseline Q5-Q1 spread;
  - Q5-Q1 after dropping the pooled top 1% of CEA;
  - Q5-Q1 after dropping the pooled top 5% of CEA;
  - mean forward return of the top 1% and top 5% of CEA (tail concentration),
    relative to the remaining sample.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE / "v4"))
import run_v4_experiments as rv4  # noqa: E402

HORIZONS = (1, 5, 20)
MIN_CROSS_SECTION = 100


def qcut5(x: pd.Series) -> pd.Series:
    return pd.qcut(x.rank(method="first"), 5, labels=False)


def spread(d, outcome):
    rows = []
    for date, g in d.groupby("date", sort=True):
        g = g[["acea", outcome, "date_idx"]].replace([np.inf, -np.inf], np.nan).dropna()
        if len(g) < MIN_CROSS_SECTION:
            continue
        g = g.copy()
        g["q"] = qcut5(g.acea)
        m = g.groupby("q")[outcome].mean()
        if len(m) < 5:
            continue
        rows.append({"date": date, "date_idx": int(g.date_idx.iloc[0]),
                     "q1": float(m.loc[0]), "q5": float(m.loc[4]),
                     "q5_q1": float(m.loc[4] - m.loc[0])})
    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", type=Path, default=REPO_ROOT / "data" / "local_only")
    ap.add_argument("--output-dir", type=Path, default=REPO_ROOT / "outputs" / "local_only")
    args = ap.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    d, _ = rv4.make_panel(args.input_dir)

    # Pooled percentiles of CEA.
    p99 = d.acea.quantile(0.99)
    p95 = d.acea.quantile(0.95)
    print(f"CEA threshold: 99th pct = {p99:.4f}, 95th pct = {p95:.4f}")

    out = {}
    for h in HORIZONS:
        y = f"ret_f{h}"
        dd = d.dropna(subset=[y, "acea"]).copy()

        base = spread(dd, y)
        trim1 = spread(dd[dd.acea <= p99], y)
        trim5 = spread(dd[dd.acea <= p95], y)

        # Tail concentration: mean return of top 1% / top 5% vs the rest.
        top1 = dd[dd.acea > p99][y]
        top5 = dd[dd.acea > p95][y]
        rest1 = dd[dd.acea <= p99][y]
        rest5 = dd[dd.acea <= p95][y]

        def bp(x):
            return float(x.mean() * 10000)

        out[str(h)] = {
            "threshold": {"p99": float(p99), "p95": float(p95)},
            "baseline_q5_q1": rv4.mean_hac(base.q5_q1, base.date_idx, h),
            "trim_top1pct_q5_q1": rv4.mean_hac(trim1.q5_q1, trim1.date_idx, h),
            "trim_top5pct_q5_q1": rv4.mean_hac(trim5.q5_q1, trim5.date_idx, h),
            "mean_return_bp": {
                "top1pct": bp(top1), "rest_after_top1pct": bp(rest1),
                "top5pct": bp(top5), "rest_after_top5pct": bp(rest5),
                "n_top1pct": int(len(top1)), "n_top5pct": int(len(top5)),
            },
        }

    print(json.dumps(out, indent=2, ensure_ascii=False))
    with open(args.output_dir / "route_b_tail_results.json", "w") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)

    print("\n=== TAIL-TRIMMING SUMMARY (basis points) ===")
    print(f"{'h':>3} | {'base Q5-Q1':>12} | {'trim1% Q5-Q1':>13} | {'trim5% Q5-Q1':>13} | {'top1% avg':>10} | {'top5% avg':>10} | {'rest avg':>9}")
    for h in HORIZONS:
        s = out[str(h)]
        b = s["baseline_q5_q1"]["mean_bp"]
        t1 = s["trim_top1pct_q5_q1"]["mean_bp"]
        t5 = s["trim_top5pct_q5_q1"]["mean_bp"]
        m = s["mean_return_bp"]
        def f(x):
            return "      na" if x is None else f"{x:9.2f}"
        print(f"{h:>3} | {f(b)} | {f(t1)} | {f(t5)} | {f(m['top1pct'])} | {f(m['top5pct'])} | {f(m['rest_after_top1pct'])}")


if __name__ == "__main__":
    main()