#!/usr/bin/env python3
"""Event study 2: dip/capitulation entries + early-life features vs outcome."""
import collections, statistics as st
from explore import load

H = [180, 600, 1800, 3600]

def main():
    evs = load()
    by = collections.defaultdict(list)
    meta = {}
    for e in evs:
        if e["event"] == "CreateEvent":
            meta[e["mint"]] = e
        elif e["event"] == "TradeEvent":
            by[e["mint"]].append(e)
    obs = []
    coin_rows = {}
    for mint, trades in by.items():
        rows = []
        for e in trades:
            vs, vt = int(e["virtual_sol_reserves"]), int(e["virtual_token_reserves"])
            rows.append(dict(ts=int(e["timestamp"]), price=vs/vt,
                             real=int(e["real_sol_reserves"])/1e9,
                             buy=int(e["sol_amount"])/1e9 if e["is_buy"] else 0.0,
                             sell=0.0 if e["is_buy"] else int(e["sol_amount"])/1e9,
                             user=e["user"]))
        coin_rows[mint] = rows
        created = int(meta[mint]["timestamp"]) if mint in meta else rows[0]["ts"]
        creator = meta[mint]["creator"] if mint in meta else None
        peak_price = peak_real = 0.0
        last_obs = -10**9
        dev_sold = False
        for i, r in enumerate(rows):
            peak_price = max(peak_price, r["price"])
            peak_real = max(peak_real, r["real"])
            if creator and r["user"] == creator and r["sell"] > 0:
                dev_sold = True
            if r["ts"] - last_obs < 30 or r["real"] < 1:
                continue
            fwd = {}
            for h in H:
                later = [x for x in rows[i+1:] if x["ts"] <= r["ts"] + h]
                fwd[h] = (later[-1]["price"]/r["price"] - 1) if later else None
            obs.append((dict(age=(r["ts"]-created)/60, real=r["real"],
                             dd=r["price"]/peak_price-1 if peak_price else 0,
                             real_frac=r["real"]/peak_real if peak_real else 1,
                             peak_real=peak_real, dev_sold=dev_sold), fwd))
            last_obs = r["ts"]
    print("obs", len(obs))
    def report(name, pred):
        sel = [(f, w) for f, w in obs if pred(f)]
        line = f"{name:54s} n={len(sel):6d}"
        for h in H:
            rs = [w[h] for f, w in sel if w[h] is not None]
            if rs:
                line += " | %ds mean %+6.1f%% med %+6.1f%% hit>3%% %.2f" % (
                    h, 100*st.mean(rs), 100*st.median(rs),
                    sum(1 for r in rs if r > 0.03)/len(rs))
        print(line)
    for pf in [0.7, 0.5, 0.35, 0.2]:
        report(f"dip real_frac<={pf} peak_real>=10 age<120",
               lambda f, pf=pf: f["real_frac"] <= pf and f["peak_real"] >= 10 and f["age"] < 120)
    report("dip real_frac 0.3-0.6 peak>=20", lambda f: 0.3 <= f["real_frac"] <= 0.6 and f["peak_real"] >= 20)
    report("dip dd -0.6..-0.4 real>=3 age<60", lambda f: -0.6 <= f["dd"] <= -0.4 and f["real"] >= 3 and f["age"] < 60)
    report("dev not sold, real 5-30, age 5-60", lambda f: not f["dev_sold"] and 5 <= f["real"] <= 30 and 5 <= f["age"] <= 60)
    report("dev sold, real 5-30, age 5-60", lambda f: f["dev_sold"] and 5 <= f["real"] <= 30 and 5 <= f["age"] <= 60)
    report("real 5-30 age 5-60 (any dev)", lambda f: 5 <= f["real"] <= 30 and 5 <= f["age"] <= 60)

    # early-life features -> outcome: price multiple from real>=2 crossing to max later price,
    # and completion (peak real >= 84)
    print("\nearly features vs outcome (coins reaching real>=2):")
    recs = []
    for mint, rows in coin_rows.items():
        if mint not in meta:
            continue
        created = int(meta[mint]["timestamp"]); creator = meta[mint]["creator"]
        cross = next((r for r in rows if r["real"] >= 2), None)
        if not cross:
            continue
        first = rows[0]
        buyers60 = len({r["user"] for r in rows if r["buy"] > 0 and r["ts"] <= created + 60})
        buy60 = sum(r["buy"] for r in rows if r["ts"] <= created + 60)
        dev_buy = sum(r["buy"] for r in rows if r["user"] == creator and r["ts"] <= created + 60)
        max_price_after = max(r["price"] for r in rows if r["ts"] >= cross["ts"])
        peak_real = max(r["real"] for r in rows)
        recs.append(dict(first_buy=first["buy"], buyers60=buyers60, buy60=buy60,
                         dev_buy=dev_buy, t_cross=(cross["ts"]-created),
                         mult=max_price_after/cross["price"], complete=peak_real >= 84,
                         name_len=len(meta[mint].get("name", ""))))
    print("coins", len(recs), "complete rate %.3f" % st.mean(r["complete"] for r in recs))
    def bucket(name, key, cuts):
        for lo, hi in zip([float("-inf")]+cuts, cuts+[float("inf")]):
            sel = [r for r in recs if lo <= r[key] < hi]
            if sel:
                print(f"  {name} {lo}..{hi}: n={len(sel):4d} complete {st.mean(r['complete'] for r in sel):.3f} "
                      f"mean max-mult {st.mean(r['mult'] for r in sel):.2f} med {st.median(r['mult'] for r in sel):.2f}")
    bucket("first_buy SOL", "first_buy", [0.05, 0.2, 0.5, 1, 2])
    bucket("buyers60", "buyers60", [2, 4, 7, 12])
    bucket("buy60 SOL", "buy60", [0.5, 2, 5, 10])
    bucket("dev_buy60", "dev_buy", [0.01, 0.2, 0.5, 1])
    bucket("t_cross sec", "t_cross", [10, 30, 60, 300])
    bucket("name_len", "name_len", [5, 10, 20])

if __name__ == "__main__":
    main()
