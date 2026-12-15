# Second-Wind Paper Bot

[![make.fun bounty](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/ukyo9k/pump-paper-sprint-dec15-bot/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815/ukyo9k/pump-paper-sprint-dec15-bot/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)

Entry for the make.fun bounty
[Pump.fun 6H Paper Sprint (Dec 15): Free Entry, Top 10 Paid](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-15-9d39e815)
— a paper-trading bot for the `pumpfun-replay/v2` harness, scored by net
PnL on a forward 6-hour window of pump.fun bonding-curve events.
Paper money only; no real funds are traded.

## What the dev window taught me

I explored the kit's frozen dev dataset (1,222 sampled coins, 24h) before
writing the strategy, and tested every idea in my own replay simulator
(`tools/`, validated against `grade-local`: sim +1.15 SOL vs grader
+1.08 SOL on the final parameters). Findings:

- **Chasing the first pump loses.** Momentum/flow-breakout entries on
  young coins, sniping creations, and buying real-reserve threshold
  crossings all lost heavily in simulation (win rates 8–15%, fees alone
  are ~2.5% round trip). Bundled dev-buy launches almost never complete
  the curve and dump on followers.
- **Activity predicts dumps.** In a feature study, high trade/buyer
  counts and large recent rises predicted *negative* forward returns;
  older, quieter coins did better.
- **"Second wind" coins were the one positive bucket.** Coins aged
  30–180 min, still holding 5–30 SOL of real reserve, with renewed
  10-minute buy-flow dominance (buys ≥ 1.5× sells, ≥ 3 distinct buyers)
  had mean forward returns of +14% at 30 min and +17% at 60 min in the
  dev window (n=112 observations), versus deeply negative means for
  almost every other bucket.

## Strategy

Two sleeves, one entry per coin ever, deterministic, no network:

**Main sleeve (second wind).** Enter when a coin is 25–180 min old, holds
2–25 SOL real reserve, its 10-min buy flow is ≥ 1.5× sell flow from ≥ 3
distinct buyers, and it is not already up more than +40% inside the
window. Size to 0.5 SOL per coin in 1%-of-real-reserve slices (the
per-reply cap), at most 4 concurrent. Exits: take-profit +150%, trailing
stop (arms at +50%, 35% giveback), stop-loss −40%, real reserve below
half its peak, or a 3-hour time stop. Curve completion closes the
position in the harness.

**Filler sleeve (guardrail insurance).** The minimum bar is a round trip
of ≥ 0.01 SOL on ≥ 20 coins with ≤ 50% drawdown, and the main sleeve
alone finds too few coins in 6 hours. Filler trades are tiny (0.015 SOL),
quick (TP +6% / SL −8% / 12 min), at most 2 concurrent and 24 total, on
young liquid coins with non-negative flow — cheap insurance that the bar
is met without giving back the main sleeve's edge.

## Backtest results

Kit dev window, graded with the house CLI
(`grade-local --driver process --worktree`):

| Metric | Result |
| --- | --- |
| Net PnL | **+1.078 SOL** (on 10 SOL capital) |
| Max drawdown | 3.0% |
| Round trips ≥ 0.01 SOL | 44 coins |
| Win rate | 20% |
| Guardrails | compliant |

My simulator, same parameters, split into 6-hour quarters (the final
window's length; each quarter starts as a fresh bot):

| Window | Net PnL | Coins traded | Win rate | Max DD |
| --- | --- | --- | --- | --- |
| Full 24h dev | +1.15 SOL | 46 | 22% | 3.3% |
| Quarter 1 | −0.04 SOL | 29 | 24% | 0.4% |
| Quarter 2 | +0.47 SOL | 27 | 59% | 2.9% |
| Quarter 3 | +0.27 SOL | 32 | 25% | 2.7% |
| Quarter 4 | −0.34 SOL | 31 | 29% | 3.5% |

Honest caveats: the dev score is concentrated (the grader reports most
of the gain came from the 3 best coins), two of four simulated 6h
quarters lost a little, and pump.fun flow is a lottery-like,
right-skewed market. The sizing is deliberately modest (≤ ~2 SOL main
exposure) so a bad window loses a few tenths of a SOL, not the stack,
while a second-wind coin that completes the curve pays for many losers.

## Run it

The entrypoint is `main.ts` (Node ≥ 22.18, TypeScript as-is), using the
kit SDK vendored at `vendor/makefun-bot.ts`:

```sh
node main.ts   # speaks agent-fun/replay/v2 on stdin/stdout
```

Local grading with the competition kit:

```sh
node cli/makefun.mjs grade-local --kit . --bot <this repo> --driver process --worktree
```

The `tools/` directory holds my exploration and tuning scripts
(event studies + replay simulator) used to choose the parameters.
They are not run by the entry.

## License

MIT — see [LICENSE](LICENSE).
