# Opening budget native seam and fact boundary

Scope: staged rollout 0–9; current local source/API work only.

Risk owner: maker_batch_risk::opening_risk_headrooms shares checked RiskParity, reservation partitioning and directional scenarios with admit_batch. Financing owner: maker_opening_financing::decide keeps equity separate from available collateral. Typed wires pass explicit Decimal strings. Inventory/ladder remain native. No Production permission follows from source/unit/binding tests.

Verified native fact gap: canonical `_load_binance_position_risk_max_notionals` queries native position risk but exports only maxNotionalValue (vendor/nautilus-trader/crates/adapters/binance/src/python/instruments.rs:164). Loaded binance module exposes no leverage/account/IM-rate loader. AccountState free balance and reported timestamps are available through NT, but they do not prove effective per-symbol leverage, margin mode, tier-specific IM bound or which local reservations have been reflected by venue.

The plan requires fresh per-symbol fixed-10x verification before Production. A declared 10x config, maxNotionalValue or margin utilization must not be substituted for observed leverage. Missing facts leave financing verification false and normal opening denied. Required native wire extension should preserve leverage, position/margin mode, tier/IM bound, source timestamps and exact scope from the existing adapter query; it must not create a REST side path. Vendor/NT wheel changes remain separately scoped under plan clause486. Do not build or modify vendor merely from a broad rollout instruction.

Current production bootstrap is 30 TradFi symbols, read-only, with no opening policy; the rollout requires a reviewed 1–3 crypto scope and explicit capital/risk policy. No operational capital values have been synthesized from test fixtures. Redis manifest stays authoritative.

Deferred acceptance: canonical six-slot lifecycle, passive Hedge close, actual batch HTTP grouping/rate control, Stage6 real read-only run, Stage7 real orders, Stage8 actual fill attribution and Stage9 one-week observations. Existing source/unit results do not satisfy these gates.
