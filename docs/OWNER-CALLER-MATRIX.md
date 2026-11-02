# Owner / Caller Matrix

Current phase: P8 paper/shadow attribution is `WIRED_WITH_DATA_DEPENDENCY` on current revision `acc5d3d27410da97355c04519cb335127ab9c158`. A fresh bounded NT LiveNode/DataClient/Strategy read-only callback run observed 291 live QuoteTick, 61 TradeTick, and 28 OrderBook callbacks; 291 QuoteTick payloads reached the existing typed P8 bridge. No OrderFilled or PositionClosed event occurred. SIM metrics-engine owns markout series, spread capture, and adverse selection; NT `OrderFilled.commission` owns fee; NT `Position.realized_pnl` owns realized net; and `OrderFilled.last_px - QuoteTick midpoint` is an explicit `NT_DERIVED_OBSERVATION` split by maker entry and flatten. Fee, realized net, and execution deviation remain `NOT_APPLICABLE_NO_FILL`; order gate remains CLOSED and Production remains NOT_READY.

| Capability | Native owner | Lattice role | Caller | State |
|---|---|---|---|---|
| Market data transport | NT DataClient | native USD-M symbology, explicit TUNGSTENITE, subscription and callback delivery | app/lattice_live.py -> BinanceDataClientConfig -> NT Strategy.on_quote | WIRED_READONLY_SUBSCRIPTION_CALLBACK_UNPROVEN |
| Execution | NT ExecutionClient | permission/admission boundary, orders still disabled | app/lattice_live.py --run-data-only -> LiveNode.add_exec_client | WIRED_READONLY_TESTNET |
| Testnet signed read-only preflight | NT Binance Futures ExecutionClient/HTTP | bounded credential/config wiring and native reconciliation/readback | app/lattice_live.py --run-data-only -> NT LiveNode/Data/Execution/reconciliation/readback | PASS_TESTNET_READONLY_NATIVE_RECONCILIATION |
| RuntimeUniverse | Lattice Rust runtime | sole project-owned control plane | app/lattice_live.py -> lattice_py.runtime_universe_admission | WIRED_READONLY_LOCAL |
| Admission | Lattice Rust/native venue boundary | validated exchange/risk gate | app/lattice_live.py before NT LiveNode | WIRED_READONLY_LOCAL |
| Order state | NT Cache/OMS plus native lifecycle boundary | typed observation | NT event callbacks | NOT_EXERCISED_NO_ENTRY |
| CacheDatabase | NT CacheDatabaseFactory/Adapter | cache persistence boundary | app/lattice_live.py -> LiveNode.builder.with_cache_database_factory | WIRED_PARTIAL_LOCAL / runtime load-save pending |
| AdaptiveSpread | MMRS AdaptiveSpreadCalculator | explicit observation-only strategy research | app/lattice_live.py --run-adaptive-spread-research -> lattice_py.vendor_adaptive_spread_py | WIRED_RESEARCH_ONLY / default-off |
| VPIN | MMRS VPINCalculator | observation-only toxicity field | app/lattice_live.py --run-vpin-research -> lattice_py.vendor_vpin_py | WIRED_RESEARCH_ONLY / observation-only |
| CircuitBreaker | MMRS risk::CircuitBreaker | observation-only generic risk halt | app/lattice_live.py --run-circuit-breaker-research -> lattice_py.vendor_circuit_breaker_py | WIRED_RESEARCH_ONLY / generic risk |
| MultiUnderlyingManager | MMRS multi_underlying::MultiUnderlyingManager | unified risk and explicit allocation observation | app/lattice_live.py --run-multi-underlying-research -> lattice_py.vendor_multi_underlying_py | WIRED_RESEARCH_ONLY / admission caller pending |
| PortfolioPosition | MMRS risk::PortfolioPosition | short-lived risk-input projection/readback | app/lattice_live.py --run-portfolio-position-research -> lattice_py.vendor_portfolio_position_py | WIRED_PARTIAL_LOCAL / NT Portfolio authoritative |
| HedgeCalculator | MMRS risk::HedgeCalculator | observation-only cross-asset hedge ratio/residual risk | app/lattice_live.py --run-hedge-calculator-research -> lattice_py.vendor_hedge_calculator_py | PASS_LOCAL_CURRENT_REVISION / default-off |
| Default quote model | MMRS native strategy API | adapter/selection only | app/lattice_live.py --run-quote-research -> lattice_py.default_as_quote_plan_py | WIRED_RESEARCH_ONLY / default A&S |
| OBI | MMRS AdaptiveSpread API | typed observation field | app/lattice_live.py --run-obi-research -> lattice_py.vendor_orderbook_imbalance_py | WIRED_RESEARCH_ONLY / observation-only |
| Trade-flow OFI | MMRS OrderFlowAnalyzer | typed observation field | app/lattice_live.py --run-ofi-research -> lattice_py.vendor_trade_flow_ofi_py | WIRED_RESEARCH_ONLY / observation-only |
| Book-snapshot OFI | separate owner required | separate semantic field | not wired | BLOCKED_UNTIL_SOURCE |
| Microprice | market-maker-rs pinned source has no native microprice API | separate semantic field; no self-owner permitted | none | BLOCKED_NATIVE_SOURCE_API |
| SIM orderbook | SIM orderbook-core | observation adapter only | app/lattice_live.py --run-sim-attribution-research -> lattice_py.vendor_sim_attribution_py | WIRED_RESEARCH_ONLY / live NT caller pending |
| Attribution | SIM metrics-engine for markout/spread-capture/adverse-selection; NT_RAW_FIELD `OrderFilled.commission` and `Position.realized_pnl`; NT_DERIVED_OBSERVATION `OrderFilled.last_px - QuoteTick midpoint` | typed conversion and explicit layered owner boundary; no replacement SIM owner | `app/lattice_live.py --run-paper-shadow-attribution` -> RuntimeUniverse/admission -> `lattice_py.vendor_sim_attribution_bridge`; lifecycle callbacks are source-wired | WIRED_WITH_LAYERED_OWNERS / local no-fill fields NOT_APPLICABLE_NO_FILL |
| Reconciliation | NT/Lattice combined state | terminal coordination and native readback | NT LiveNode startup reconciliation + second fresh native cycle | PASS_TESTNET_READONLY_NATIVE_RECONCILIATION |
| Testnet order lifecycle | NT ExecutionClient + native lifecycle | separately authorized maker entry/flatten orchestration | app/lattice_live.py --run-order-lifecycle; fresh post-only entry accepted then canceled with zero fill | PARTIAL_COHORT_OBSERVATION_ONLY_NO_FILL |

Source presence is not caller wiring. Every future row must separately record API exposure, canonical caller, ack/error exposure, and unpreloaded injection proof where applicable.
