"""
Build the daily stock-day panel used by the R2 robustness experiments.

For each stock table in stock_hf we compute, from one-minute data:
    ret     : close-to-close log return (t+1 target)
    rv      : realized volatility (std of one-minute returns)
    skew    : third moment of one-minute returns
    kurt    : excess kurtosis of one-minute returns
    turnover: minute volume sum / shares proxy (volume-based activity)
    amihud  : mean(|ret_min| / amount_min) * 1e6, Amihud (2002) illiquidity
    mcap_proxy: close * median daily volume (liquidity/size proxy)
    mom     : trailing 20-day cumulative return

Output: minute_panel.csv  (stock_code, date, ret_next, rv, skew, kurt, turnover, amihud, mom)

Credentials come from environment variables only.
"""
import argparse
import os
import sys
import time

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

START, END = "2018-01-01", "2024-05-24"


def get_engine():
    u, p = os.environ["DB_USER"], os.environ["DB_PASS"]
    h, po = os.environ["DB_HOST"], os.environ.get("DB_PORT", "5432")
    d = os.environ["DB_NAME"]
    return create_engine(
        f"postgresql+psycopg2://{u}:{p}@{h}:{po}/{d}",
        connect_args={"connect_timeout": 15}, pool_pre_ping=True,
    )


def fetch(engine, code):
    q = (
        f'select trade_date, trade_time, close_price, volume, amount from "{code}" '
        "where trade_date between :s and :e order by trade_date, trade_time"
    )
    df = pd.read_sql(text(q), engine, params={"s": START, "e": END})
    if df.empty:
        return df
    df["hhmm"] = df["trade_time"].astype(str).str.replace(" ", "").str[:8]
    df = df[~df["hhmm"].isin(["09:30:00", "15:00:00"])]
    return df


def daily_metrics(df, code):
    px = df.pivot_table(index="trade_date", columns="hhmm", values="close_price").sort_index(axis=1)
    vol = df.pivot_table(index="trade_date", columns="hhmm", values="volume", aggfunc="sum").sort_index(axis=1)
    amt = df.pivot_table(index="trade_date", columns="hhmm", values="amount", aggfunc="sum").sort_index(axis=1)

    lr = np.log(px).diff(axis=1).iloc[:, 1:]
    close = px.ffill(axis=1).iloc[:, -1]

    out = pd.DataFrame(index=px.index)
    out["rv"] = lr.std(axis=1)
    out["skew"] = lr.skew(axis=1)
    out["kurt"] = lr.kurt(axis=1)
    out["turnover"] = vol.sum(axis=1) / vol.sum(axis=1).rolling(60, min_periods=20).mean()
    ratio = (lr.abs() / amt.replace(0, np.nan)).mean(axis=1) * 1e6
    out["amihud"] = ratio
    out["mcap_proxy"] = close * vol.sum(axis=1).rolling(20, min_periods=5).median()
    out["close"] = close

    dret = np.log(close).diff()
    out["ret"] = dret.shift(-1)              # t+1 return, the target
    out["mom"] = dret.rolling(20, min_periods=15).sum().shift(0)  # trailing momentum
    out["stock_code"] = code
    out.index.name = "date"
    return out.reset_index()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", nargs="*", default=[])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default="minute_panel.csv")
    a = ap.parse_args()

    eng = get_engine()
    if a.codes:
        codes = a.codes
    else:
        q = text(
            "select table_name from information_schema.tables where table_schema='public' "
            "and table_type='BASE TABLE' and table_name ~ '^[0-9]{6}$' order by table_name"
        )
        with eng.connect() as c:
            codes = [r[0] for r in c.execute(q)]
    if a.limit:
        codes = codes[: a.limit]
    print(f"[info] {len(codes)} codes", flush=True)

    frames, t0 = [], time.time()
    for n, code in enumerate(codes, 1):
        try:
            df = fetch(eng, code)
            if df.empty:
                continue
            frames.append(daily_metrics(df, code))
        except Exception as e:
            print(f"[warn] {code}: {type(e).__name__} {e}", file=sys.stderr, flush=True)
        if n % 25 == 0:
            print(f"[info] {n}/{len(codes)} {time.time()-t0:.0f}s", flush=True)
    panel = pd.concat(frames, ignore_index=True)
    panel.to_csv(a.out, index=False)
    print(f"[done] rows={len(panel)} stocks={panel.stock_code.nunique()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
