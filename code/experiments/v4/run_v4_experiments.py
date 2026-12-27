#!/usr/bin/env python3
"""Prespecified V4 diagnostics for the ACEA-return relation.

This script reads only the two local CSVs from the 598-stock exploratory
replication. It reconstructs forward returns on the common observed trading
calendar, estimates daily cross-sectional regressions (Fama-MacBeth), and uses
Newey-West/HAC inference on the daily coefficient series. It does not search
over cutoffs to obtain a preferred sign.

Run from any directory:
  python3 run_v4_experiments.py --input-dir ../ --output-dir ../../v4
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import t as student_t


CONTROLS = ["rv", "skew", "kurt", "turnover"]
HORIZONS = (1, 5, 20)
MIN_CROSS_SECTION = 100


def exact_shift(values: pd.Series, date_idx: pd.Series, h: int) -> pd.Series:
    """Shift by h observed market sessions, rejecting gaps in a stock series."""
    v = values.shift(h)
    ix = date_idx.shift(h)
    return v.where(date_idx - ix == h)


def make_panel(input_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    a = pd.read_csv(input_dir / "acea_panel.csv", dtype={"stock_code": "string"},
                    parse_dates=["date"])
    p = pd.read_csv(input_dir / "minute_panel.csv", dtype={"stock_code": "string"},
                    parse_dates=["date"])
    if a.duplicated(["stock_code", "date"]).any() or p.duplicated(["stock_code", "date"]).any():
        raise ValueError("Duplicate stock-date keys found in an input panel")
    calendar = pd.Index(sorted(p.date.unique()))
    date_to_idx = pd.Series(np.arange(len(calendar)), index=calendar)
    d = p.merge(a[["date", "stock_code", "acea"]], on=["date", "stock_code"],
                how="inner", validate="one_to_one")
    d = d.replace([np.inf, -np.inf], np.nan).sort_values(["stock_code", "date"])
    d["date_idx"] = d.date.map(date_to_idx).astype("int32")

    pieces = []
    for _, g in d.groupby("stock_code", sort=False):
        g = g.copy()
        log_close = np.log(g.close.where(g.close > 0))
        for h in HORIZONS:
            future = log_close.shift(-h)
            future_idx = g.date_idx.shift(-h)
            g[f"ret_f{h}"] = (future - log_close).where(future_idx - g.date_idx == h)
        g["ret_t"] = log_close - exact_shift(log_close, g.date_idx, 1)
        c_lag1 = exact_shift(log_close, g.date_idx, 1)
        c_lag6 = exact_shift(log_close, g.date_idx, 6)
        c_lag21 = exact_shift(log_close, g.date_idx, 21)
        g["ret_prev5"] = c_lag1 - c_lag6
        g["mom_prev20"] = c_lag1 - c_lag21
        pieces.append(g)
    d = pd.concat(pieces, ignore_index=True)

    # Common market state: equal-weighted return and cross-sectional RV,
    # computed only from stocks present on that date. Classification is based
    # on information available by the end of t.
    state = d.groupby("date", sort=True).agg(
        market_ret=("ret_t", "mean"), market_rv=("rv", "mean"), n_stocks=("stock_code", "nunique"))
    state["market_mom_prev20"] = state.market_ret.shift(1).rolling(20, min_periods=15).sum()
    # Real-time stress classification: compare with the trailing 252-session
    # 75th percentile, using information available before the current session.
    rv_cutoff = state.market_rv.rolling(252, min_periods=126).quantile(0.75).shift(1)
    state["high_market_rv"] = state.market_rv >= rv_cutoff
    state["bear_market"] = state.market_mom_prev20 < 0
    state = state.reset_index()
    d = d.merge(state[["date", "high_market_rv", "bear_market", "market_rv", "market_mom_prev20"]],
                on="date", how="left", validate="many_to_one")
    d["date_idx"] = d.date.map(date_to_idx).astype("int32")
    return d, state


def zscore(s: pd.Series) -> pd.Series:
    sd = s.std(ddof=1)
    if not np.isfinite(sd) or sd == 0:
        return pd.Series(np.nan, index=s.index)
    return (s - s.mean()) / sd


def nw_cov(X: np.ndarray, resid: np.ndarray, date_idx: np.ndarray, lags: int) -> np.ndarray:
    """Newey-West covariance for a date-level regression with calendar gaps."""
    n, k = X.shape
    bread = np.linalg.pinv(X.T @ X)
    score = X * resid[:, None]
    meat = score.T @ score
    by_date = {int(di): score[i] for i, di in enumerate(date_idx)}
    for lag in range(1, lags + 1):
        cross = np.zeros((k, k), dtype=float)
        for di, s0 in by_date.items():
            s1 = by_date.get(di - lag)
            if s1 is not None:
                cross += np.outer(s0, s1)
        weight = 1.0 - lag / (lags + 1.0)
        meat += weight * (cross + cross.T)
    # Finite-sample scaling for the date-level regression.
    return bread @ meat @ bread * (n / max(n - k, 1))


def fit_daily_betas(d: pd.DataFrame, outcome: str, predictors: list[str]) -> pd.DataFrame:
    rows = []
    cols = [outcome, *predictors]
    for date, g0 in d.groupby("date", sort=True):
        g = g0[cols + ["date_idx"]].replace([np.inf, -np.inf], np.nan).dropna()
        if len(g) < MIN_CROSS_SECTION:
            continue
        Xparts = [np.ones(len(g))]
        for x in predictors:
            zx = zscore(g[x])
            if zx.isna().any() or zx.std(ddof=1) == 0:
                break
            Xparts.append(zx.to_numpy(float))
        else:
            X = np.column_stack(Xparts)
            y = g[outcome].to_numpy(float)
            beta, *_ = np.linalg.lstsq(X, y, rcond=None)
            rows.append({"date": date, "date_idx": int(g.date_idx.iloc[0]),
                         "n": len(g), **{name: float(beta[i + 1])
                                           for i, name in enumerate(predictors)}})
    return pd.DataFrame(rows)


def mean_hac(series: pd.Series, date_idx: pd.Series, lags: int) -> dict:
    x = pd.DataFrame({"b": series, "date_idx": date_idx}).dropna().sort_values("date_idx")
    n = len(x)
    if n < 30:
        return {"n_dates": n, "mean": float(x.b.mean()), "se_hac": None, "t": None, "p": None}
    X = np.ones((n, 1))
    b = x.b.to_numpy(float)
    cov = nw_cov(X, b - b.mean(), x.date_idx.to_numpy(int), min(lags, n - 1))
    # nw_cov returns the covariance of the estimated mean itself.
    se = math.sqrt(max(float(cov[0, 0]), 0.0))
    tstat = float(b.mean() / se) if se > 0 else np.nan
    pval = float(2 * student_t.sf(abs(tstat), df=n - 1)) if np.isfinite(tstat) else np.nan
    return {"n_dates": n, "mean": float(b.mean()), "se_hac": se,
            "t": tstat, "p": pval, "mean_bp": float(b.mean() * 10000),
            "se_bp": float(se * 10000)}


def state_contrast(beta: pd.DataFrame, state: pd.Series, state_name: str,
                   lags: int) -> dict:
    q = beta[["date", "date_idx", "acea"]].merge(
        pd.DataFrame({"date": state.index, "state": state.to_numpy()}), on="date", how="inner")
    q = q.dropna().sort_values("date_idx")
    x = q.state.astype(float).to_numpy()
    X = np.column_stack([np.ones(len(q)), x])
    y = q.acea.to_numpy(float)
    b, *_ = np.linalg.lstsq(X, y, rcond=None)
    cov = nw_cov(X, y - X @ b, q.date_idx.to_numpy(int), min(lags, len(q) - 1))
    contrasts = {"low_state": np.array([1., 0.]),
                 "high_state": np.array([1., 1.]),
                 "high_minus_low": np.array([0., 1.])}
    out = {"state_definition": state_name, "n_dates": len(q)}
    for name, c in contrasts.items():
        est = float(c @ b)
        se = math.sqrt(max(float(c @ cov @ c), 0.0))
        tstat = est / se if se > 0 else np.nan
        out[name] = {"mean": est, "mean_bp": est * 10000, "se_hac": se,
                     "t": tstat,
                     "p": float(2 * student_t.sf(abs(tstat), df=len(q) - 2))}
    out["high_state_share"] = float(q.state.mean())
    return out


def daily_quintile_spread(d: pd.DataFrame, outcome: str, lags: int) -> pd.DataFrame:
    rows = []
    for date, g in d.groupby("date", sort=True):
        g = g[["acea", outcome, "date_idx"]].replace([np.inf, -np.inf], np.nan).dropna()
        if len(g) < MIN_CROSS_SECTION:
            continue
        g = g.copy()
        g["q"] = pd.qcut(g.acea.rank(method="first"), 5, labels=False)
        m = g.groupby("q")[outcome].mean()
        rows.append({"date": date, "date_idx": int(g.date_idx.iloc[0]),
                     "n": len(g), "q1": float(m.loc[0]), "q5": float(m.loc[4]),
                     "q5_q1": float(m.loc[4] - m.loc[0])})
    return pd.DataFrame(rows)


def nw_mean_table(spreads: pd.DataFrame, lags: int) -> dict:
    out = {}
    for col in ("q1", "q5", "q5_q1"):
        out[col] = mean_hac(spreads[col], spreads.date_idx, lags)
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", type=Path, required=True)
    ap.add_argument("--output-dir", type=Path, required=True)
    args = ap.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    d, states = make_panel(args.input_dir)
    controls = ["rv", "skew", "kurt", "turnover"]
    specs = {
        "base": ["acea", *controls],
        "reversal_controlled": ["acea", *controls, "ret_t", "ret_prev5", "mom_prev20"],
    }
    fmb_rows, all_betas, quintiles = [], [], []
    for h in HORIZONS:
        y = f"ret_f{h}"
        for spec_name, predictors in specs.items():
            b = fit_daily_betas(d, y, predictors)
            b["horizon"] = h
            b["spec"] = spec_name
            all_betas.append(b)
            stat = mean_hac(b.acea, b.date_idx, lags=h)
            fmb_rows.append({"horizon": h, "spec": spec_name, **stat})
        # Daily equal-weight portfolio sorts; inference accounts for overlap.
        dd = d.dropna(subset=[y, "acea"])
        q = daily_quintile_spread(dd, y, lags=h)
        q["horizon"] = h
        quintiles.append(q)

    betas = pd.concat(all_betas, ignore_index=True)
    state_by_date = states.set_index("date")
    betas["high_market_rv"] = betas.date.map(state_by_date.high_market_rv)
    betas["bear_market"] = betas.date.map(state_by_date.bear_market)
    fmb = pd.DataFrame(fmb_rows)
    qdaily = pd.concat(quintiles, ignore_index=True)
    fmb.to_csv(args.output_dir / "fmb_summary.csv", index=False)
    betas.to_csv(args.output_dir / "daily_acea_slopes.csv", index=False)
    qdaily.to_csv(args.output_dir / "daily_quintile_spreads.csv", index=False)

    heterogeneity = {}
    state_map = states.set_index("date")
    for h in HORIZONS:
        b = betas[(betas.horizon == h) & (betas.spec == "reversal_controlled")]
        state_map_h = state_map
        heterogeneity[str(h)] = {
            "high_market_rv_top_quartile": state_contrast(
                b, state_map_h.high_market_rv, "daily mean cross-sectional RV >= trailing 252-session 75th percentile, cutoff lagged one session", h),
            "bear_market_prior20d": state_contrast(
                b, state_map_h.bear_market, "equal-weighted sample market return over prior 20 sessions < 0", h),
        }
    # Prespecified temporal stability check on the high-volatility condition.
    # The split is chronological and does not alter the state threshold.
    periods = {"2018-2021": ("2018-01-01", "2021-12-31"),
               "2022-2024": ("2022-01-01", "2024-12-31")}
    for h in HORIZONS:
        b_all = betas[(betas.horizon == h) & (betas.spec == "reversal_controlled")]
        heterogeneity[str(h)]["high_market_rv_by_period"] = {}
        for label, (lo, hi) in periods.items():
            b = b_all[(b_all.date >= lo) & (b_all.date <= hi)]
            heterogeneity[str(h)]["high_market_rv_by_period"][label] = state_contrast(
                b, state_map.high_market_rv,
                "daily mean cross-sectional RV >= trailing 252-session 75th percentile, cutoff lagged one session",
                h)

    # Multiplicity adjustment for the six primary regime-interaction tests
    # (two prespecified regimes x three horizons).
    tests = []
    for h in HORIZONS:
        for key in ("high_market_rv_top_quartile", "bear_market_prior20d"):
            tests.append((str(h), key, heterogeneity[str(h)][key]["high_minus_low"]["p"]))
    ordered = sorted(tests, key=lambda z: z[2])
    running = 0.0
    m = len(ordered)
    for rank, (h, key, pval) in enumerate(ordered):
        adj = min(1.0, (m - rank) * pval)
        running = max(running, adj)
        heterogeneity[h][key]["high_minus_low"]["p_holm_6_tests"] = running
    with open(args.output_dir / "heterogeneity.json", "w") as f:
        json.dump(heterogeneity, f, indent=2)

    summaries = {}
    for h in HORIZONS:
        spreads = qdaily[qdaily.horizon == h]
        summaries[str(h)] = nw_mean_table(spreads, lags=h)
    with open(args.output_dir / "portfolio_summary.json", "w") as f:
        json.dump(summaries, f, indent=2)

    validation = {
        "paired_rows": int(len(d)),
        "stocks": int(d.stock_code.nunique()),
        "dates": int(d.date.nunique()),
        "start": str(d.date.min().date()),
        "end": str(d.date.max().date()),
        "duplicate_keys_after_merge": int(d.duplicated(["stock_code", "date"]).sum()),
        "outcome_nonmissing": {str(h): int(d[f"ret_f{h}"].notna().sum()) for h in HORIZONS},
        "return_t_nonmissing": int(d.ret_t.notna().sum()),
    }
    with open(args.output_dir / "data_validation.json", "w") as f:
        json.dump(validation, f, indent=2)
    print(json.dumps({"validation": validation, "fmb": fmb_rows,
                      "heterogeneity": heterogeneity, "portfolio": summaries}, indent=2))


if __name__ == "__main__":
    main()
