# Architecture and evidence boundary

## Runtime ownership

- NautilusTrader v2.0.0rc4: native market-data events, order book synchronization, portfolio, execution, Backtest/Paper/LiveNode.
- market-maker-rs: typed market snapshots, A&S and microstructure calculations, inventory/portfolio risk, quote plans, order ownership and reconciliation policy.
- NT adapter: the only boundary between NT objects and Rust types. It must not silently convert malformed or stale data into tradable state.

## Quote semantics

The system is passive and does not predict future direction. The reservation price combines:

- A&S inventory adjustment;
- current L2 imbalance fair-value adjustment;
- current microprice.

Volatility primarily controls spread. Inventory controls reservation price and exposure. Expected edge must clear maker fees and configured minimum edge before a quote plan is emitted.

GLFT is implemented as an optional terminal-inventory enhancement over the A&S baseline. It is disabled by default (`enabled=false`) and remains `RESEARCH_ONLY` until fee-adjusted, stratified evidence supports promotion. GLFT may shift the A&S reservation center near terminal time; it does not replace the A&S spread, passivity, inventory, or risk gates.

## Evidence levels

`receipt-only`, `Backtest`, `Paper/Sandbox`, `Binance Futures Testnet`, and `production` are separate evidence classes. A passing probe never upgrades the formal strategy or production status.

## Planned typed boundary

`MarketSnapshot`, `InventorySnapshot`, `AccountSnapshot`, `QuotePlan`, `RiskDecision`, `OrderPlan`, and `MetricsEvent` will remain explicit about units, precision, event time, sequence, staleness, and finite-value requirements.
