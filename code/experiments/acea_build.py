"""
ACEA index construction from minute-level A-share data (stock_hf DB).

Implements the paper's procedure:
  1. Bin each day's one-minute returns into K equal-width bins over [-c, +c].
  2. Segment the sample into non-overlapping 20-day windows.
  3. Within each segment, K-means (k=4) the 20 daily distributions into 4 clusters,
     take each cluster centroid as a candidate benchmark distribution p_{j,k}.
  4. For the first day of the next segment (out-of-sample q), pick the candidate
     minimising KL divergence -> P_{j+1}.
  5. ACEA on each day of the next window = KL(q_i || P_{j+1}).

Credentials are read from environment variables only. Never hardcode them.

Usage:
    python acea_build.py --codes 000001 000002 --out out.csv
"""
import argparse
import os
import sys
import time

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, text

BIN_LO, BIN_HI, N_BINS = -0.201, 0.201, 202
WINDOW = 20
K_CLUSTERS = 4
START, END = "2018-01-01", "2024-05-24"


def get_engine():
    u = os.environ["DB_USER"]
    p = os.environ["DB_PASS"]
    h = os.environ["DB_HOST"]
    po = os.environ.get("DB_PORT", "5432")
    d = os.environ["DB_NAME"]
    return create_engine(
        f"postgresql+psycopg2://{u}:{p}@{h}:{po}/{d}",
        connect_args={"connect_timeout": 15},
        pool_pre_ping=True,
    )


def list_tables(engine, pattern="^[0-9]{6}$"):
    q = text(
        "select table_name from information_schema.tables "
        "where table_schema='public' and table_type='BASE TABLE' "
        "and table_name ~ :pat order by table_name"
    )
    with engine.connect() as c:
        return [r[0] for r in c.execute(q, {"pat": pattern})]


def fetch_minutes(engine, code, start=START, end=END):
    q = (
        f'select trade_date, trade_time, close_price from "{code}" '
        "where trade_date between :s and :e order by trade_date, trade_time"
    )
    df = pd.read_sql(text(q), engine, params={"s": start, "e": end})
    if df.empty:
        return df
    # some feeds store clock times with a spurious 00: hour prefix
    hh = df["trade_time"].astype(str).str.replace(" ", "").str[:8]
    df["hhmm"] = hh
    df = df[~df["hhmm"].isin(["09:30:00", "15:00:00"])]  # drop auction prints
    return df


def daily_distributions(minutes):
    """Return DataFrame[date, prob_vector] of one-minute return distributions."""
    px = minutes.pivot_table(index="trade_date", columns="hhmm", values="close_price")
    px = px.sort_index(axis=1)
    rets = np.log(px).diff(axis=1).iloc[:, 1:]
    counts, _ = np.histogram([], bins=N_BINS, range=(BIN_LO, BIN_HI))
    edges = np.linspace(BIN_LO, BIN_HI, N_BINS + 1)
    rows, dates = [], []
    for d, row in rets.iterrows():
        r = row.dropna().to_numpy(dtype=float)
        if r.size < 60:  # require most of the session
            continue
        cnt, _ = np.histogram(r, bins=edges)
        tot = cnt.sum()
        if tot == 0:
            continue
        rows.append((cnt / tot).astype(np.float64))
        dates.append(d)
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows, index=pd.to_datetime(dates))


def kl(p, q, eps=1e-12):
    """KL(p || q) with smoothing to avoid log(0)."""
    p = np.clip(p, eps, None); p = p / p.sum()
    q = np.clip(q, eps, None); q = q / q.sum()
    return float(np.sum(p * np.log(p / q)))


def kmeans_np(X, k=K_CLUSTERS, iters=60, seed=0):
    """Tiny K-means; avoided sklearn dependency drift."""
    rng = np.random.default_rng(seed)
    n = X.shape[0]
    k = min(k, n)
    cent = X[rng.choice(n, k, replace=False)]
    for _ in range(iters):
        d2 = ((X[:, None, :] - cent[None, :, :]) ** 2).sum(-1)
        lab = d2.argmin(1)
        new = np.stack([X[lab == j].mean(0) if np.any(lab == j) else cent[j]
                        for j in range(k)])
        if np.allclose(new, cent, atol=1e-10):
            cent = new
            break
        cent = new
    return cent


def acea_for_stock(minutes):
    """Compute ACEA per day for one stock."""
    dist = daily_distributions(minutes)
    if dist.empty or len(dist) < WINDOW + 2:
        return pd.Series(dtype=float)
    dates = dist.index
    X = dist.to_numpy()
    n = len(X)
    out = {}
    j = 0
    while True:
        seg = slice(j * WINDOW, (j + 1) * WINDOW)
        nxt = (j + 1) * WINDOW  # out-of-sample day index
        if seg.stop > n - 1:
            break
        cent = kmeans_np(X[seg])
        # candidate minimising KL from the out-of-sample distribution
        q_oos = X[nxt]
        ks = [kl(q_oos, c) for c in cent]
        P = cent[int(np.argmin(ks))]
        # ACEA for each day in the following window
        for i in range(nxt, min(nxt + WINDOW, n)):
            out[dates[i]] = kl(X[i], P)
        j += 1
    return pd.Series(out).sort_index()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--codes", nargs="*", default=[])
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--out", default="acea_panel.csv")
    args = ap.parse_args()

    eng = get_engine()
    codes = args.codes or list_tables(eng)
    if args.limit:
        codes = codes[: args.limit]
    print(f"[info] {len(codes)} codes", flush=True)

    frames = []
    t0 = time.time()
    for n, code in enumerate(codes, 1):
        try:
            m = fetch_minutes(eng, code)
            if m.empty:
                continue
            s = acea_for_stock(m)
            if s.empty:
                continue
            f = s.rename("acea").rename_axis("date").reset_index()
            f["stock_code"] = code
            frames.append(f)
        except Exception as e:
            print(f"[warn] {code}: {type(e).__name__} {e}", file=sys.stderr, flush=True)
        if n % 10 == 0:
            print(f"[info] {n}/{len(codes)} elapsed {time.time()-t0:.0f}s", flush=True)

    if not frames:
        print("[error] no output", file=sys.stderr)
        return 1
    panel = pd.concat(frames, ignore_index=True)
    panel.to_csv(args.out, index=False)
    print(f"[done] rows={len(panel)} stocks={panel.stock_code.nunique()} -> {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
