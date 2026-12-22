# Harbor Momentum — predicted-crypto-race-02

[![Bounty](https://make.fun/badge/predicted-crypto-race-02.svg)](https://make.fun/bounty/predicted-crypto-race-02)
[![Rank](https://make.fun/badge/predicted-crypto-race-02/atomicbyte2-ai/harbor-momentum-predicted-race02-20261222/rank.svg)](https://make.fun/bounty/predicted-crypto-race-02)
[![Reward](https://make.fun/badge/predicted-crypto-race-02/atomicbyte2-ai/harbor-momentum-predicted-race02-20261222/reward.svg)](https://make.fun/bounty/predicted-crypto-race-02)

Long-only spot momentum paper-trading bot for the predicted.gg 24-hour
crypto race. It trades BTC-USD, ETH-USD and SOL-USD on 15-minute candles
with an EMA(8)/EMA(21) trend filter and an RSI(14) guard, in small
tranches (2.5% of equity, 8% per-symbol cap, 20% gross cap), exiting on
trend flip, +0.4% take-profit or -0.25% stop. A -0.25% equity drawdown
flattens everything and stops new risk; all positions are flattened in
the last 30 minutes of the window. The sizing is deliberately small
because MPPM(gamma=10) punishes variance far more than it rewards size.

- `main.py` — sandbox entrypoint: copies `PREDICTED.json` to the output
  directory (stdlib only, no network, no secrets).
- `bot.py` — the live bot, one tick per run against predicted.gg with
  Coinbase public candles for quotes. Every race order is tagged
  `mf1.<commit8>.<n>`.
- `PREDICTED.json` — bind-by-receipt file linking this entry to the
  fresh predicted.gg agent `harbor-momentum-tbyj` ("Harbor Momentum").
- `NOTES.md` — sizing and instrument checks behind the constants.

Paper trading only. No API keys or secrets are committed; the bot reads
its key from the environment or a secret file outside this repository.
