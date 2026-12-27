#!/usr/bin/env python3
"""Route B: robustness of the negative CEA quintile spread.

Tests whether the negative high-minus-low spread on the ambiguity index survives:
  (1) value-weighting (vs equal-weighting);
  (2) reversal-residualization (is the spread just short-horizon reversal?);
  (3) factor adjustment (CAPM / market+size+momentum alpha);
  (4) a 30 bps round-trip transaction cost.

Reads the two local CSVs (acea_panel.csv, minute_panel.csv) and reuses the
panel construction from run_v4_experiments.py.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t as student_t

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE / "v4"))
import run_v4_experiments as rv4  # noqa: E402

CONTROLS = ["rv", "skew", "kurt", "turnover"]
HORIZONS = (1, 5, 20)
MIN_CROSS_SECTION = 100
ROUND_TRIP_BP = 30.0  # basis points


def qcut5(x: pd.Series) -> pd.Series:
    return pd.qcut(x.rank(method="first"), 5, labels=False)


def daily_spread(d: pd.DataFrame, outcome: str, weight: str | None = None) -> pd.DataFrame:
    """Daily q5-q1 spread, equal-weighted (weight=None) or value-weighted by mcap_proxy."""
    rows = []
    cols = ["acea", outcome, "date_idx"] + (["mcap_proxy"] if weight else [])
    for date, g in d.groupby("date", sort=True):
        g = g[cols].replace([np.inf, -np.inf], np.nan).dropna(subset=["acea", outcome])
        if len(g) < MIN_CROSS_SECTION:
            continue
        g = g.copy()
        g["q"] = qcut5(g.acea)
        if weight:
            g = g.dropna(subset=["mcap_proxy"])
            if len(g) < MIN_CROSS_SECTION:
                continue
            m = g.groupby("q").apply(
                lambda x: np.average(x[outcome], weights=x.mcap_proxy)
                if x.mcap_proxy.sum() > 0 else np.nan, include_groups=False)
        else:
            m = g.groupby("q")[outcome].mean()
        rows.append({"date": date, "date_idx": int(g.date_idx.iloc[0]), "n": len(g),
                     "q1": float(m.loc[0]), "q5": float(m.loc[4]),
                     "q5_q1": float(m.loc[4] - m.loc[0])})
    return pd.DataFrame(rows)


def residualize(d: pd.DataFrame, outcome: str, controls: list[str]) -> pd.Series:
    """Cross-sectional residual of `outcome` on `controls`, estimated day by day."""
    resid = pd.Series(np.nan, index=d.index, dtype=float)
    cols = [outcome, *controls]
    for date, g in d.groupby("date", sort=True):
        gg = g[cols].replace([np.inf, -np.inf], np.nan).dropna()
        if len(gg) < MIN_CROSS_SECTION:
            continue
        Xparts = [np.ones(len(gg))]
        ok = True
        for x in controls:
            zx = rv4.zscore(gg[x])
            if zx.isna().any() or zx.std(ddof=1) == 0:
                ok = False
                break
            Xparts.append(zx.to_numpy(float))
        if not ok:
            continue
        X = np.column_stack(Xparts)
        y = gg[outcome].to_numpy(float)
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
        resid.loc[gg.index] = y - X @ beta
    return resid


def _tercile_return(sub: pd.DataFrame, col: str, ret: str, hi_lo: tuple[int, int]) -> float:
    """Return mean `ret` of tercile `lo` minus tercile `hi` on `col`."""
    s = sub.dropna(subset=[col, ret])
    if len(s) < MIN_CROSS_SECTION:
        return np.nan
    q = pd.qcut(s[col].rank(method="first"), 3, labels=False)
    lo_ret = s[ret][q == hi_lo[0]].mean() if (q == hi_lo[0]).any() else np.nan
    hi_ret = s[ret][q == hi_lo[1]].mean() if (q == hi_lo[1]).any() else np.nan
    return lo_ret - hi_ret


def factor_returns(d: pd.DataFrame) -> pd.DataFrame:
    """Daily market (equal & value-weighted), SMB, UMD, and reversal factors."""
    rows = []
    for date, g in d.groupby("date", sort=True):
        g = g.dropna(subset=["ret_t"])
        if len(g) < MIN_CROSS_SECTION:
            continue
        ew_mkt = g.ret_t.mean()
        w = g.mcap_proxy
        vw_mkt = np.average(g.ret_t, weights=w) if w.notna().any() and w.dropna().sum() > 0 else np.nan
        smb = _tercile_return(g, "mcap_proxy", "ret_t", (0, 2))   # small minus big
        umd = _tercile_return(g, "mom_prev20", "ret_t", (2, 0))   # winners minus losers
        rev = _tercile_return(g, "ret_t", "ret_t", (0, 2))        # losers minus winners
        rows.append({"date": date, "mkt_ew": ew_mkt, "mkt_vw": vw_mkt,
                     "smb": smb, "umd": umd, "rev": rev})
    return pd.DataFrame(rows)


def factor_alpha(spread: pd.DataFrame, factors: pd.DataFrame, lags: int,
                 use: list[str]) -> dict:
    x = spread.merge(factors, on="date", how="inner").sort_values("date_idx")
    x = x.replace([np.inf, -np.inf], np.nan).dropna(subset=["q5_q1", *use])
    n = len(x)
    if n < 60:
        return {"n_dates": n, "alpha_bp": np.nan, "se_bp": np.nan, "t": np.nan, "p": np.nan}
    X = np.column_stack([np.ones(n)] + [x[c].to_numpy(float) for c in use])
    y = x.q5_q1.to_numpy(float)
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    cov = rv4.nw_cov(X, resid, x.date_idx.to_numpy(int), min(lags, n - 1))
    alpha = float(beta[0])
    se = math.sqrt(max(float(cov[0, 0]), 0.0))
    tstat = alpha / se if se > 0 else np.nan
    pval = float(2 * student_t.sf(abs(tstat), df=n - len(use) - 1)) if np.isfinite(tstat) else np.nan
    return {"n_dates": n, "alpha_bp": alpha * 10000, "se_bp": se * 10000,
            "t": tstat, "p": pval,
            "betas": {c: float(beta[i + 1]) for i, c in enumerate(use)}}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", type=Path, default=REPO_ROOT / "data" / "local_only")
    ap.add_argument("--output-dir", type=Path, default=REPO_ROOT / "outputs" / "local_only")
    args = ap.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    d, states = rv4.make_panel(args.input_dir)

    # Reversal variables are already in the panel (ret_t, ret_prev5, mom_prev20).
    factors = factor_returns(d)

    summary = {}
    for h in HORIZONS:
        y = f"ret_f{h}"
        dd = d.dropna(subset=[y, "acea"]).copy()

        # (1) equal-weighted baseline
        ew = daily_spread(dd, y)
        # (2) value-weighted
        vw = daily_spread(dd, y, weight="mcap_proxy")
        # (3) reversal-residualized (equal-weighted)
        dd["resid"] = residualize(dd, y, ["ret_t", "ret_prev5", "mom_prev20"])
        res = daily_spread(dd.dropna(subset=["resid"]), "resid")

        def stat(df: pd.DataFrame, col: str = "q5_q1") -> dict:
            return rv4.mean_hac(df[col], df.date_idx, lags=h)

        summary[str(h)] = {
            "equal_weighted": stat(ew),
            "value_weighted": stat(vw),
            "reversal_residualized": stat(res),
            "factor_alpha_capm": factor_alpha(ew, factors, h, ["mkt_ew"]),
            "factor_alpha_3f": factor_alpha(ew, factors, h, ["mkt_ew", "smb", "umd"]),
            "factor_alpha_3f_plus_rev": factor_alpha(ew, factors, h, ["mkt_ew", "smb", "umd", "rev"]),
        }
        # (4) transaction cost: net of 30bp round-trip
        ew_net = ew.copy()
        ew_net["q5_q1_net"] = ew_net["q5_q1"] - (ROUND_TRIP_BP / 10000) / h
        summary[str(h)]["equal_weighted_net30bp"] = stat(ew_net, "q5_q1_net")

    out = {}
    for h, v in summary.items():
        out[h] = {k: {kk: vv for kk, vv in vv.items() if kk != "betas"} | ({"betas": vv["betas"]} if "betas" in vv else {})
                  for k, vv in v.items()}

    print(json.dumps(out, indent=2, ensure_ascii=False))
    with open(args.output_dir / "route_b_results.json", "w") as f:
        json.dump(out, f, indent=2, ensure_ascii=False)

    # Compact human-readable table
    print("\n=== ROUTE B SUMMARY (high-minus-low, basis points) ===")
    print(f"{'horizon':>8} | {'EW':>10} | {'VW':>10} | {'rev-resid':>10} | {'CAPM alpha':>10} | {'3F alpha':>10} | {'3F+rev alpha':>12} | {'EW net30bp':>10}")
    for h in HORIZONS:
        s = summary[str(h)]
        def bp(d, k="mean_bp"):
            return f"{d[k]:.2f}" if d.get(k) is not None else "  na"
        def sig(d):
            p = d.get("p")
            return "*" if (p is not None and p < 0.05) else ""
        print(f"{h:>8} | {bp(s['equal_weighted'])+sig(s['equal_weighted']):>10} | "
              f"{bp(s['value_weighted'])+sig(s['value_weighted']):>10} | "
              f"{bp(s['reversal_residualized'])+sig(s['reversal_residualized']):>10} | "
              f"{bp(s['factor_alpha_capm'])+sig(s['factor_alpha_capm']):>10} | "
              f"{bp(s['factor_alpha_3f'])+sig(s['factor_alpha_3f']):>10} | "
              f"{bp(s['factor_alpha_3f_plus_rev'])+sig(s['factor_alpha_3f_plus_rev']):>12} | "
              f"{bp(s['equal_weighted_net30bp'])+sig(s['equal_weighted_net30bp']):>10}")


if __name__ == "__main__":
    main()
