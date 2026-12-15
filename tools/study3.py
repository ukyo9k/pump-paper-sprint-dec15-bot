#!/usr/bin/env python3
"""Study 3: older, quiet, still-alive coins."""
import collections, statistics as st
from explore import load

H = [300, 900, 1800, 3600]

def main():
    evs = load()
    by = collections.defaultdict(list); meta = {}
    for e in evs:
        if e["event"] == "CreateEvent":
            meta[e["mint"]] = e
        elif e["event"] == "TradeEvent":
            by[e["mint"]].append(e)
    obs = []
    for mint, trades in by.items():
        if mint not in meta:
            continue
        created = int(meta[mint]["timestamp"])
        rows = []
        for e in trades:
            vs, vt = int(e["virtual_sol_reserves"]), int(e["virtual_token_reserves"])
            rows.append((int(e["timestamp"]), vs/vt, int(e["real_sol_reserves"])/1e9,
                         int(e["sol_amount"])/1e9 if e["is_buy"] else 0.0,
                         0.0 if e["is_buy"] else int(e["sol_amount"])/1e9, e["user"]))
        peak_price = peak_real = 0.0
        last_obs = -10**9
        for i, (ts, price, real, b, s, user) in enumerate(rows):
            peak_price = max(peak_price, price); peak_real = max(peak_real, real)
            age_min = (ts-created)/60
            if ts-last_obs < 60 or real < 2 or age_min < 20:
                continue
            win60 = [r for r in rows[:i+1] if r[0] >= ts-60]
            win600 = [r for r in rows[:i+1] if r[0] >= ts-600]
            fwd = {}
            for h in H:
                later = [r for r in rows[i+1:] if r[0] <= ts+h]
                fwd[h] = (later[-1][1]/price-1) if later else None
            obs.append((dict(age=age_min, real=real, n60=len(win60), n600=len(win600),
                             buy600=sum(r[3] for r in win600), sell600=sum(r[4] for r in win600),
                             rise600=price/win600[0][1]-1 if win600 else 0,
                             dd=price/peak_price-1 if peak_price else 0,
                             real_frac=real/peak_real if peak_real else 1,
                             ub600=len({r[5] for r in win600 if r[3] > 0})), fwd))
            last_obs = ts
    print("obs", len(obs))
    def report(name, pred):
        sel = [(f, w) for f, w in obs if pred(f)]
        line = f"{name:56s} n={len(sel):6d}"
        for h in H:
            rs = [w[h] for f, w in sel if w[h] is not None]
            if rs:
                line += " | %ds mean %+6.1f%% med %+6.1f%% hit>3%% %.2f" % (
                    h, 100*st.mean(rs), 100*st.median(rs),
                    sum(1 for r in rs if r > 0.03)/len(rs))
        print(line)
    report("age>=20m real>=2", lambda f: True)
    for lo, hi in [(20,60),(60,180),(180,600),(600,99999)]:
        report(f"age {lo}-{hi}m", lambda f, lo=lo, hi=hi: lo <= f["age"] < hi)
    report("age>=60 real>=5 n600<=10", lambda f: f["age"] >= 60 and f["real"] >= 5 and f["n600"] <= 10)
    report("age>=60 real>=5 n600 3-20 buy600>sell600",
           lambda f: f["age"] >= 60 and f["real"] >= 5 and 3 <= f["n600"] <= 20 and f["buy600"] > f["sell600"])
    report("age>=60 real 5-40 rise600 -0.1..0.1 n600>=3",
           lambda f: f["age"] >= 60 and 5 <= f["real"] <= 40 and -0.1 <= f["rise600"] <= 0.1 and f["n600"] >= 3)
    report("age>=120 real>=10", lambda f: f["age"] >= 120 and f["real"] >= 10)
    report("age>=120 real 10-50 dd>-0.5", lambda f: f["age"] >= 120 and 10 <= f["real"] <= 50 and f["dd"] > -0.5)
    report("age 30-180 real 5-30 ub600>=3 buy600>=sell600*1.5",
           lambda f: 30 <= f["age"] <= 180 and 5 <= f["real"] <= 30 and f["ub600"] >= 3
           and f["buy600"] >= 1.5*f["sell600"])
    report("age>=60 real>=5 real_frac>=0.8", lambda f: f["age"] >= 60 and f["real"] >= 5 and f["real_frac"] >= 0.8)
    report("age>=60 real>=5 real_frac 0.4-0.8", lambda f: f["age"] >= 60 and f["real"] >= 5 and 0.4 <= f["real_frac"] < 0.8)

if __name__ == "__main__":
    main()
