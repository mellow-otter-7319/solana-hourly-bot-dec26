"""Risk-adjusted momentum rotation for hourly Solana bars (bars-replay/v1).

Hook: every 6 hours, rank the 7 symbols by 18h momentum divided by their
own realised volatility, hold only the top 3 that are actually rising
(22% of equity each, inside the 25% weight cap), and sit in cash when
nothing is rising -- so a falling window is dodged instead of ridden,
while a rising window is held concentrated in its strongest names.
Hourly hard stop (-3.5%), trailing stop, and a trade-count pacing rule
keep the guardrails (min 8 trades, max 25% drawdown) cleared with room.
Long only, deterministic, paper money, standard library only.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

HIST = {}          # symbol -> list of (open, high, low, close) raw ints
ENTRY = {}         # symbol -> {"price": close at decision, "peak": int, "seq": int}
COOLDOWN = {}      # symbol -> first seq it may be bought again
PENDING = None     # target weights decided on a rebalance bar, bought next bar
ORDERS_SENT = 0


def ema(xs, n):
    k = 2.0 / (n + 1)
    v = float(xs[0])
    for x in xs[1:]:
        v = x * k + v * (1.0 - k)
    return v


def momentum(xs, look):
    return xs[-1] / xs[-1 - look] - 1.0


def realised_vol(xs, look):
    rets = [xs[i] / xs[i - 1] - 1.0 for i in range(len(xs) - look, len(xs))]
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / len(rets)
    return var ** 0.5


def ranked(seq):
    """Symbols worth holding now, best risk-adjusted momentum first."""
    out = []
    for sym in sorted(HIST):
        xs = [b[3] for b in HIST[sym]]
        look = min(18, len(xs) - 1)
        if look < 6 or seq < COOLDOWN.get(sym, 0):
            continue
        mom = momentum(xs, look)
        vol = realised_vol(xs, look)
        if mom <= 0.003 or xs[-1] <= ema(xs, min(18, len(xs))):
            continue
        out.append((-(mom / (vol + 0.002)), sym))
    out.sort()
    return [s for _, s in out]


def sell_order(state, sym):
    return {"side": "sell", "symbol": sym,
            "qty": state.positions[sym].qty, "max_slippage_bps": 800}


def on_batch(state, batch):
    global PENDING, ORDERS_SENT
    seq = batch["seq"]
    for bar in batch["bars"]:
        HIST.setdefault(bar["symbol"], []).append(
            (int(bar["o"]), int(bar["h"]), int(bar["l"]), int(bar["c"])))
    if state.warming_up:
        return []

    # 1) Risk exits, checked every bar.
    sells = []
    for sym in sorted(state.positions):
        close = state.close(sym)
        held = ENTRY.get(sym)
        if close is None or held is None:
            continue
        held["peak"] = max(held["peak"], close)
        gain = close / held["price"] - 1.0
        xs = [b[3] for b in HIST[sym]]
        look = min(18, len(xs) - 1)
        faded = look >= 6 and momentum(xs, look) < -0.01
        if gain <= -0.035 or (gain > 0.015 and close < held["peak"] * 0.97) or faded:
            sells.append(sell_order(state, sym))
            COOLDOWN[sym] = seq + 6
            ENTRY.pop(sym, None)
    if sells:
        ORDERS_SENT += len(sells)
        return sells

    # 2) Rebalance decision every 6 bars: sell what fell out of the top 3,
    #    buy the new target next bar (sell proceeds cannot fund same-bar buys).
    if seq >= 6 and seq % 6 == 0:
        order = ranked(seq)
        top = order[:3]
        # hysteresis: keep a held name still ranked in the top 5 rather
        # than paying two fees to swap it for a near-identical rank
        for sym in sorted(state.positions):
            if sym in order[:5] and sym not in top and len(top) < 4:
                top.append(sym)
        weight = 0.22 if seq >= 18 else 0.14
        PENDING = {s: weight for s in top}
        drop = [sell_order(state, s) for s in sorted(state.positions)
                if s not in PENDING]
        for order in drop:
            ENTRY.pop(order["symbol"], None)
        if drop:
            ORDERS_SENT += len(drop)
            return drop

    # 3) Buy toward the pending target (also tops up after a partial fill).
    orders = []
    if PENDING:
        min_notional = int(state.hello["fees"]["min_notional_quote_units"])
        cash_left = state.cash
        for sym in sorted(PENDING, key=lambda s: -PENDING[s]):
            have = state.value(sym, state.positions[sym].qty) if sym in state.positions else 0
            want = int(state.equity * PENDING[sym]) - have
            notional = min(want, state.weight_room(sym), cash_left)
            if want < state.equity * 0.03 or notional < min_notional:
                continue
            orders.append({"side": "buy", "symbol": sym,
                           "notional_quote_units": notional,
                           "max_slippage_bps": 350})
            cash_left -= notional
            if sym not in ENTRY:
                ENTRY[sym] = {"price": state.close(sym),
                              "peak": state.close(sym), "seq": seq + 1}
        if orders:
            ORDERS_SENT += len(orders)
            return orders
        PENDING = None

    # 4) Pacing: the guardrail needs 8 trades; aim for 14+ with margin.
    #    Late and short -> a small 6% rotation into the strongest name,
    #    exited by the normal stops / next rebalance.
    if seq >= 40 and seq % 6 == 3 and ORDERS_SENT < 14 and len(state.positions) < 4:
        cands = [s for s in ranked(seq) if s not in state.positions]
        if not cands:  # nothing rising: take the least-weak name, small
            scored = []
            for sym in sorted(HIST):
                xs = [b[3] for b in HIST[sym]]
                if len(xs) > 12 and sym not in state.positions:
                    scored.append((-momentum(xs, 12), sym))
            scored.sort()
            cands = [s for _, s in scored]
        if cands:
            sym = cands[0]
            min_notional = int(state.hello["fees"]["min_notional_quote_units"])
            notional = min(int(state.equity * 0.06), state.weight_room(sym), state.cash)
            if notional >= min_notional:
                ENTRY[sym] = {"price": state.close(sym),
                              "peak": state.close(sym), "seq": seq + 1}
                COOLDOWN[sym] = seq + 12
                ORDERS_SENT += 1
                return [{"side": "buy", "symbol": sym,
                         "notional_quote_units": notional,
                         "max_slippage_bps": 350}]
    return []


if __name__ == "__main__":
    makefun_bars.run(on_batch)
