# NT rc4 + market-maker-rs

全新、隔离的交易系统工程。核心目标是以 NautilusTrader v2.0.0rc4 负责原生 Data/Execution/LiveNode 边界，以 Rust `market-maker-rs` 负责微观结构计算、A&S 报价、组合风险和订单生命周期语义。

## 当前边界

已完成第一条纯 Rust vertical slice：

```text
L2 MarketSnapshot + InventorySnapshot + QuoteConfig
    -> microprice / imbalance fair-value shift
    -> Avellaneda–Stoikov reservation price / spread
    -> fee-aware tick-quantized passive QuotePlan
```

当前明确状态：`NOT READY`

- 尚未接入 NautilusTrader；
- 尚未连接任何交易所或账户；
- 尚未启用订单执行；
- 没有 Testnet/生产证据；
- QuotePlan 默认 `post_only=true`、`reduce_only=false`；
- 所有非法、交叉、非有限或不足期望边际输入均 fail-closed。

## 开发门禁

每个模块按 `RED -> GREEN -> targeted verification -> full regression` 推进：

1. typed boundary；
2. 纯 Rust 计算；
3. NT RC4 native receipt；
4. deterministic L2/TradeTick Backtest/Paper；
5. maker-only order lifecycle；
6. portfolio risk / toxicity / markout；
7. dynamic universe / multi-instrument；
8. controlled Binance Futures Testnet；
9. production review。

开发 fixture、压力测试并发规模和最终实盘 universe 永不混为一谈。

## 验证

```bash
cargo test --workspace
cargo fmt --all -- --check
```
