#!/usr/bin/env python3
"""Feature study: ridge regression (numpy) predicting clipped forward return,
trained on first half of dev window, tested on second half."""
import collections, math
import numpy as np
from explore import load

FEATS = ["log_real","log_age","rise60","rise300","netflow60_rel","buys60","sells60",
         "ub60","us60","avg_buy","max_buy_rel","top_share","dev_sold","dd_peak",
         "real_frac","vol300","last_buy","streak","buy60_rel","sell60_rel"]

def build():
    evs = load()
    by = collections.defaultdict(list); meta = {}
    for e in evs:
        if e["event"] == "CreateEvent":
            meta[e["mint"]] = e
        elif e["event"] == "TradeEvent":
            by[e["mint"]].append(e)
    X, Y, T = [], [], []
    for mint, trades in by.items():
        if mint not in meta:
            continue
        created = int(meta[mint]["timestamp"]); creator = meta[mint]["creator"]
        rows = []
        for e in trades:
            vs, vt = int(e["virtual_sol_reserves"]), int(e["virtual_token_reserves"])
            rows.append((int(e["timestamp"]), vs/vt, int(e["real_sol_reserves"])/1e9,
                         int(e["sol_amount"])/1e9 if e["is_buy"] else 0.0,
                         0.0 if e["is_buy"] else int(e["sol_amount"])/1e9, e["user"]))
        peak_price = peak_real = 0.0
        dev_sold = 0
        last_obs = -10**9
        for i, (ts, price, real, b, s, user) in enumerate(rows):
            peak_price = max(peak_price, price); peak_real = max(peak_real, real)
            if user == creator and s > 0:
                dev_sold = 1
            age = ts - created
            if ts - last_obs < 20 or not (1 <= real <= 40) or age > 3600 or age < 20:
                continue
            win60 = [r for r in rows[:i+1] if r[0] >= ts-60]
            win300 = [r for r in rows[:i+1] if r[0] >= ts-300]
            buy60 = sum(r[3] for r in win60); sell60 = sum(r[4] for r in win60)
            buyers = collections.Counter()
            for r in win60:
                if r[3] > 0:
                    buyers[r[5]] += r[3]
            streak = 0
            for r in reversed(rows[:i+1]):
                if r[3] > 0:
                    streak += 1
                else:
                    break
            rets = [math.log(win300[k][1]/win300[k-1][1]) for k in range(1, len(win300))]
            vol = float(np.std(rets)) if len(rets) > 2 else 0.0
            f = [math.log(real), math.log(age+1),
                 price/win60[0][1]-1 if win60 else 0,
                 price/win300[0][1]-1 if win300 else 0,
                 (buy60-sell60)/real,
                 sum(1 for r in win60 if r[3] > 0), sum(1 for r in win60 if r[4] > 0),
                 len(buyers), len({r[5] for r in win60 if r[4] > 0}),
                 buy60/max(1, sum(1 for r in win60 if r[3] > 0)),
                 max([r[3] for r in win60], default=0)/real,
                 (max(buyers.values())/buy60 if buy60 > 0 else 0),
                 dev_sold, price/peak_price-1 if peak_price else 0,
                 real/peak_real if peak_real else 1, vol,
                 1 if b > 0 else 0, streak, buy60/real, sell60/real]
            later = [r for r in rows[i+1:] if r[0] <= ts+900]
            if not later:
                continue
            fwd = later[-1][1]/price - 1
            X.append(f); Y.append(max(-0.9, min(3.0, fwd))); T.append(ts)
            last_obs = ts
    return np.array(X), np.array(Y), np.array(T)

if __name__ == "__main__":
    X, Y, T = build()
    print("obs", len(X), "fwd15m clipped mean %.3f median %.3f" % (Y.mean(), np.median(Y)))
    order = np.argsort(T); X, Y = X[order], Y[order]
    half = len(X)//2
    Xtr, Ytr, Xte, Yte = X[:half], Y[:half], X[half:], Y[half:]
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-9
    Ztr, Zte = (Xtr-mu)/sd, (Xte-mu)/sd
    for lam in [1, 10, 100, 1000]:
        A = Ztr.T@Ztr + lam*np.eye(X.shape[1])
        w = np.linalg.solve(A, Ztr.T@(Ytr-Ytr.mean()))
        pred = Zte@w + Ytr.mean()
        for q in [0.9, 0.95, 0.99]:
            thr = np.quantile(pred, q)
            sel = Yte[pred >= thr]
            print(f"lam={lam} top{int((1-q)*100)}% n={len(sel)} test mean fwd {sel.mean():+.3f} "
                  f"median {np.median(sel):+.3f} hit>3% {(sel>0.03).mean():.2f}")
    lam = 100
    w = np.linalg.solve(Ztr.T@Ztr + lam*np.eye(X.shape[1]), Ztr.T@(Ytr-Ytr.mean()))
    print("\nweights (lam=100):")
    for name, wi in sorted(zip(FEATS, w), key=lambda t: -abs(t[1])):
        print(f"  {name:16s} {wi:+.4f}")
    print("\nunivariate: top decile by feature, test-half mean fwd")
    for j, name in enumerate(FEATS):
        thr = np.quantile(Xte[:, j], 0.9)
        sel = Yte[Xte[:, j] >= thr]
        thr10 = np.quantile(Xte[:, j], 0.1)
        sel10 = Yte[Xte[:, j] <= thr10]
        print(f"  {name:16s} top10% {sel.mean():+.3f}  bottom10% {sel10.mean():+.3f}")
