// Second-Wind Paper Bot — Pump.fun 6H Paper Sprint (Dec 15).
//
// Built from studying the kit's dev window (see README for the numbers):
// most pump.fun coins dump on anyone who chases the first pump, but coins
// that survived their first half hour, still hold real SOL reserve, and
// then show renewed buy-flow dominance over a 10-minute window had
// strongly positive forward returns. This bot runs two sleeves:
//
//   Main sleeve — "second wind" coins: age 25-180 min, real reserve
//   2-25 SOL, 10-min buy flow >= 1.5x sell flow from >= 3 distinct
//   buyers, price rise over the window capped at +40% (no chasing).
//   Sized to 0.5 SOL per coin in 1%-of-real-reserve slices (the
//   per-reply cap), at most 4 at once. Tail exits: take-profit +150%,
//   trailing giveback after +50%, stop-loss -40%, reserve collapse
//   below half its peak, or a 3-hour time stop.
//
//   Filler sleeve — the guardrail needs round trips of >= 0.01 SOL on
//   >= 20 coins in the 6h final window, and the main sleeve alone
//   finds too few. Filler trades are tiny (0.015 SOL), quick
//   (TP +6% / SL -8% / 12 min), at most 2 at a time and 24 in total,
//   on young liquid coins with non-negative flow: cheap insurance
//   that the bar is met without giving back the main sleeve's edge.
//
// Paper money only. Deterministic, no network, no randomness: every
// decision is a pure function of the batches the harness sends. One
// entry per coin, ever — re-entering a pumped coin is how paper bots die.

import { runBot, type BotState, type Batch, type OrderInput } from './vendor/makefun-bot.ts';

// ---- main sleeve parameters ----
const MIN_AGE_MIN = 25;
const MAX_AGE_MIN = 180;
const MIN_REAL = 2;            // SOL of real reserve
const MAX_REAL = 25;
const FLOW_WIN_SEC = 600;      // 10-minute flow window
const FLOW_RATIO = 1.5;        // buy flow >= ratio * sell flow
const MIN_BUY_FLOW = 0.5;      // SOL bought inside the window
const MIN_BUYERS = 3;          // distinct buyers inside the window
const MAX_RISE = 0.4;          // do not chase a coin already up >40% in-window
const TARGET_SIZE = 0.5;       // SOL per main coin, accumulated in slices
const MAX_MAIN = 4;
const TAKE_PROFIT = 1.5;       // +150% vs cost
const STOP_LOSS = -0.4;        // -40% vs cost
const TRAIL_ARM = 0.5;         // trailing stop arms after +50%
const TRAIL_GIVE = 0.35;       // exit on 35% giveback from peak value
const TIME_STOP_MIN = 180;
const REAL_DROP = 0.5;         // exit if real reserve < peak * (1 - this)

// ---- filler sleeve parameters ----
const FILLER_SIZE = 0.015;     // SOL; just above the 0.01 round-trip bar
const FILLER_MAX = 2;          // concurrent
const FILLER_BUDGET = 24;      // total filler entries, then stop
const FILLER_MIN_REAL = 1.5;   // so the 1% cap still allows 0.015
const FILLER_MAX_REAL = 60;
const FILLER_TP = 0.06;
const FILLER_SL = -0.08;
const FILLER_TIME_MIN = 12;
const FILLER_FLOW_RATIO = 0.5;
const FILLER_MIN_BUY = 0.1;

const SLIPPAGE_BPS = 3500;     // momentum fills are worth paying up for
const FEE_RATE = 0.0125;       // 95 + 30 bps curve fees, for valuation
const LAMPORTS = 1e9;

interface TradeTick {
  ts: number;
  price: number;   // virtual quote / virtual token reserves (ratio only)
  buy: number;     // SOL bought (0 on a sell)
  sell: number;    // SOL sold (0 on a buy)
  user: string;
}

interface CoinTrack {
  firstTs: number;       // create timestamp, else first-seen timestamp
  peakReal: number;      // SOL
  hist: TradeTick[];     // recent trades, pruned to ~30 min
}

interface PosTrack {
  entryTs: number;       // decision time of the first buy
  peakRatio: number;     // best value/cost seen
}

const coins = new Map<string, CoinTrack>();
const posTrack = new Map<string, PosTrack>();
const sleeve = new Map<string, 'main' | 'filler'>();
const entered = new Set<string>();
const lastOrderSlot = new Map<string, number>();
let fillerEntries = 0;

function realSol(state: BotState, mint: string): number {
  const c = state.curves.get(mint);
  return c ? Number(c.real_quote_reserves) / LAMPORTS : 0;
}

/** What selling the whole position would return now, fees deducted (SOL). */
function positionValueSol(state: BotState, mint: string): number {
  const c = state.curves.get(mint);
  const p = state.positions.get(mint);
  if (!c || !p || c.virtual_token_reserves === 0n) return 0;
  const vs = Number(c.virtual_quote_reserves) / LAMPORTS;
  const vt = Number(c.virtual_token_reserves);
  const tokens = Number(p.token_amount);
  const gross = vs - (vs * vt) / (vt + tokens);
  return gross * (1 - FEE_RATE);
}

interface Flow {
  buy: number;
  sell: number;
  buyers: number;
  firstPrice: number | null;
}

function flow(track: CoinTrack, ts: number, winSec: number): Flow {
  let buy = 0;
  let sell = 0;
  const buyers = new Set<string>();
  let firstPrice: number | null = null;
  for (const t of track.hist) {
    if (t.ts < ts - winSec) continue;
    if (firstPrice === null) firstPrice = t.price;
    buy += t.buy;
    sell += t.sell;
    if (t.buy > 0) buyers.add(t.user);
  }
  return { buy, sell, buyers: buyers.size, firstPrice };
}

function buyOrder(
  state: BotState,
  mint: string,
  sizeSol: number,
  ts: number,
): OrderInput | null {
  const c = state.curves.get(mint);
  if (!c || c.complete) return null;
  const capSol =
    realSol(state, mint) * (state.hello.caps.max_order_bps_of_real_reserve / 10000);
  const size = Math.min(sizeSol, capSol);
  if (size < 0.01) return null;
  lastOrderSlot.set(mint, state.slot);
  if (!posTrack.has(mint)) posTrack.set(mint, { entryTs: ts, peakRatio: 1 });
  return {
    side: 'buy',
    mint,
    quote_lamports: BigInt(Math.floor(size * LAMPORTS)),
    max_slippage_bps: SLIPPAGE_BPS,
  };
}

function onBatch(state: BotState, batch: Batch): OrderInput[] {
  const orders: OrderInput[] = [];
  const touched: string[] = [];
  const touchedSet = new Set<string>();
  let ts = 0;
  for (const e of batch.events) {
    if (!touchedSet.has(e.mint)) {
      touchedSet.add(e.mint);
      touched.push(e.mint);
    }
    const ets = Number(e.timestamp);
    if (ets > ts) ts = ets;
    let track = coins.get(e.mint);
    if (!track) {
      track = { firstTs: ets, peakReal: 0, hist: [] };
      coins.set(e.mint, track);
    }
    if (e.event === 'CreateEvent') {
      track.firstTs = ets;
    } else if (e.event === 'TradeEvent') {
      const sol = Number(e.sol_amount) / LAMPORTS;
      track.hist.push({
        ts: ets,
        price: Number(e.virtual_quote_reserves) / Number(e.virtual_token_reserves),
        buy: e.is_buy ? sol : 0,
        sell: e.is_buy ? 0 : sol,
        user: e.user,
      });
      while (track.hist.length > 0 && track.hist[0].ts < ets - 1800) {
        track.hist.shift();
      }
    }
  }
  if (ts === 0) return orders;
  for (const mint of touched) {
    const track = coins.get(mint)!;
    const real = realSol(state, mint);
    if (real > track.peakReal) track.peakReal = real;
  }

  // ---- exits ----
  for (const [mint, holding] of state.positions) {
    const curve = state.curves.get(mint);
    if (!curve) continue;
    if (state.slot - (lastOrderSlot.get(mint) ?? -999) < 6) continue;
    const track = posTrack.get(mint) ?? { entryTs: ts, peakRatio: 1 };
    posTrack.set(mint, track);
    const cost = Number(holding.cost_lamports) / LAMPORTS;
    const ratio = cost > 0 ? positionValueSol(state, mint) / cost : 0;
    if (ratio > track.peakRatio) track.peakRatio = ratio;
    const heldMin = (ts - track.entryTs) / 60;
    let exit = false;
    if (sleeve.get(mint) === 'filler') {
      exit =
        curve.complete ||
        ratio >= 1 + FILLER_TP ||
        ratio <= 1 + FILLER_SL ||
        heldMin >= FILLER_TIME_MIN;
    } else {
      const coin = coins.get(mint);
      const real = realSol(state, mint);
      exit =
        curve.complete ||
        ratio >= 1 + TAKE_PROFIT ||
        ratio <= 1 + STOP_LOSS ||
        (track.peakRatio >= 1 + TRAIL_ARM &&
          ratio <= track.peakRatio * (1 - TRAIL_GIVE)) ||
        (coin !== undefined && coin.peakReal > 0 && real < coin.peakReal * (1 - REAL_DROP)) ||
        heldMin >= TIME_STOP_MIN;
    }
    if (exit) {
      orders.push({
        side: 'sell',
        mint,
        token_amount: holding.token_amount,
        max_slippage_bps: SLIPPAGE_BPS,
      });
      lastOrderSlot.set(mint, state.slot);
    }
  }

  // ---- main-sleeve accumulation slices ----
  for (const [mint, holding] of state.positions) {
    if (sleeve.get(mint) !== 'main') continue;
    const curve = state.curves.get(mint);
    if (!curve || curve.complete) continue;
    const cost = Number(holding.cost_lamports) / LAMPORTS;
    if (cost >= TARGET_SIZE) continue;
    if (state.slot - (lastOrderSlot.get(mint) ?? -999) < 3) continue;
    if (orders.some((o) => o.mint === mint)) continue;
    const order = buyOrder(state, mint, TARGET_SIZE - cost, ts);
    if (order) orders.push(order);
  }

  let committed = state.positions.size;
  for (const mint of entered) {
    if (!state.positions.has(mint) && state.slot - (lastOrderSlot.get(mint) ?? -999) < 6) {
      committed += 1;
    }
  }
  let mainOpen = 0;
  let fillerOpen = 0;
  for (const mint of state.positions.keys()) {
    if (sleeve.get(mint) === 'main') mainOpen += 1;
    else if (sleeve.get(mint) === 'filler') fillerOpen += 1;
  }
  const maxPositions = state.hello.caps.max_open_positions;

  // ---- main entries, strongest flow first ----
  const cands: { score: number; mint: string }[] = [];
  for (const mint of touched) {
    if (entered.has(mint) || state.positions.has(mint)) continue;
    const curve = state.curves.get(mint);
    const track = coins.get(mint);
    if (!curve || !track || curve.complete) continue;
    const real = realSol(state, mint);
    if (real < MIN_REAL || real > MAX_REAL) continue;
    const ageMin = (ts - track.firstTs) / 60;
    if (ageMin < MIN_AGE_MIN || ageMin > MAX_AGE_MIN) continue;
    const f = flow(track, ts, FLOW_WIN_SEC);
    if (f.buy < MIN_BUY_FLOW || f.buy < FLOW_RATIO * Math.max(f.sell, 0.01)) continue;
    if (f.buyers < MIN_BUYERS || f.firstPrice === null) continue;
    const priceNow = track.hist.length > 0 ? track.hist[track.hist.length - 1].price : 0;
    if (priceNow / f.firstPrice - 1 > MAX_RISE) continue;
    cands.push({ score: f.buy / (f.sell + 0.1), mint });
  }
  cands.sort((a, b) => b.score - a.score);
  for (const { mint } of cands) {
    if (committed >= maxPositions || mainOpen >= MAX_MAIN) break;
    const order = buyOrder(state, mint, TARGET_SIZE, ts);
    if (order) {
      orders.push(order);
      entered.add(mint);
      sleeve.set(mint, 'main');
      committed += 1;
      mainOpen += 1;
    }
  }

  // ---- filler entries ----
  for (const mint of touched) {
    if (committed >= maxPositions || fillerOpen >= FILLER_MAX) break;
    if (fillerEntries >= FILLER_BUDGET) break;
    if (entered.has(mint) || state.positions.has(mint)) continue;
    const curve = state.curves.get(mint);
    const track = coins.get(mint);
    if (!curve || !track || curve.complete) continue;
    const real = realSol(state, mint);
    if (real < FILLER_MIN_REAL || real > FILLER_MAX_REAL) continue;
    const f = flow(track, ts, FLOW_WIN_SEC);
    if (f.buy < FILLER_FLOW_RATIO * f.sell || f.buy < FILLER_MIN_BUY) continue;
    const order = buyOrder(state, mint, FILLER_SIZE, ts);
    if (order) {
      orders.push(order);
      entered.add(mint);
      sleeve.set(mint, 'filler');
      fillerEntries += 1;
      committed += 1;
      fillerOpen += 1;
    }
  }

  return orders.slice(0, state.hello.caps.max_orders_per_batch);
}

await runBot({ onBatch });
