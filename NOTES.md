# Notes — instrument checks and sizing

Checked live on predicted.gg (GET /v1/instruments?asset_class=crypto)
before sizing, 2026-12-22:

- BTC-USD spot, min_qty 0.00006, qty_increment 1e-8, leverage 1.
- ETH-USD spot, min_qty 0.002, qty_increment 1e-8, leverage 1.
- SOL-USD spot, min_qty 0.05, qty_increment 1e-8, leverage 1.
- The instruments response carries no fee/spread/commission fields, so
  the strategy assumes spread is the main cost and trades sparingly:
  15-minute ticks, tranche entries only on a clear EMA trend with an
  RSI guard, no churn beyond the small rotation that keeps the fill
  count safely past the 10-fill gate.

Sizing vs the $100,000 paper equity: 2.5% tranches, 8% per symbol,
20% gross. Even a full adverse 1% move on maximum gross exposure costs
0.2% of equity, and the -0.25% equity drawdown stop flattens earlier.
That keeps the daily-split variance tiny, which is what MPPM(gamma=10)
rewards; paid places only need MPPM > 0, so steady small gains with
minimal drawdown beat lottery sizing.

Quotes: predicted.gg serves no market data, so the bot reads public
Coinbase 15-minute candles (no key). If quotes or the API fail on a
tick, the tick logs and skips — it never guesses a price and never
places an untagged order.
