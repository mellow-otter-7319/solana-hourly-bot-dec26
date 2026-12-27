# solana-hourly-bot-dec26

[![make.fun · u-anhtan7d123-hourly-solana-trading-bb48c7e2](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-bb48c7e2.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-bb48c7e2?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-hourly-solana-trading-bb48c7e2)
[![rank](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-bb48c7e2/mellow-otter-7319/solana-hourly-bot-dec26/rank.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-bb48c7e2/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-hourly-solana-trading-bb48c7e2)
[![reward](https://make.fun/badge/u-anhtan7d123-hourly-solana-trading-bb48c7e2/mellow-otter-7319/solana-hourly-bot-dec26/reward.svg)](https://make.fun/bounty/u-anhtan7d123-hourly-solana-trading-bb48c7e2?utm_source=github&utm_medium=readme&utm_campaign=u-anhtan7d123-hourly-solana-trading-bb48c7e2)

Risk-adjusted momentum rotation for hourly Solana bars (`agent-fun/bars-replay/v1`, long only): every 6 hours rank 7 symbols by 18h momentum over realised volatility, hold the top 3 rising names at 22% of equity each (inside the 25% weight cap), sit in cash when nothing rises. Hourly hard stop, trailing stop, hysteresis to cut fee churn, trade-count pacing.

Dev grade-local: net PnL -181.15 USDC (-1.81%) vs buy-and-hold -869.34 USDC, 29 trades (guardrail: 8), max drawdown 2.63% (guardrail: 25%), 0 rejected.

Paper trading only: no real funds, no keys, no network. Deterministic, offline, Python standard library only.

## Run it

```sh
python3 main.py
```

The bot speaks the competition's line protocol on stdin/stdout (hello, then one batch at a time, one reply per batch).
