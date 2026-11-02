# LATTICE 配置与原生 consumer 原子迁移 Implementation Plan

evidence_class=HISTORICAL_ONLY
source_revision=not_recorded_in_original_document
worktree_revision=331d9357f305372c9fddc3909146620a58c72eba
runtime_verified=false
superseded_by=docs/CURRENT-PROJECT-STATUS-20261008.md

> **For Hermes:** Implement task-by-task with specification and code review; preserve the user's Testnet-only acceptance and per-step confirmation boundaries.

**Goal:** 移除 order_lifecycle 配置门禁和旧流程字段，同步迁移配置、Rust/MMRS consumers、Python wire、分类器、receipt、canonical runner。

**Architecture:** RuntimeUniverse → admission → NT LiveNode/Data/Execution → reconciliation，单 runner、单进程。NT Portfolio/Cache 是资金、仓位、订单事实 owner；MMRS 是报价/风控计算 owner；Python 只加载配置、读取 NT facts、PyO3 wire 和序列化。

**Tech Stack:** pinned NT rc4 / market-maker-rs / SIM / Rust / PyO3 / Python / Redis CacheDatabase。

## 当前批准的决策

quote.model=GLFT；risk_aversion=0.5；order_intensity=1.5；inventory_horizon_ms=3600000；terminal_penalty=0.0；dynamic_gamma=false；min_spread_bps=5；max_spread_bps=50。order_intensity 和 inventory_horizon_ms 显式声明，来源各自标为 INITIAL_DEFAULT；后续真实校准才可标 CALIBRATED，不把用户初始值视为校准或盈利证据。

采用 quote.parameter_sources 映射分别声明 order_intensity 与 inventory_horizon_ms 的来源，允许 INITIAL_DEFAULT/CALIBRATED；CALIBRATED 必须引用实际校准 provenance，缺失拒绝，不只凭标签放行。来源元数据属于配置审计信息，不是 outcome selector。

portfolio_risk 的资金基准是每次 admission 从 NT Portfolio 重新取得的账户 USDT free balance。不得保留旧 Account 对象、启动资金、固定资金或项目级余额缓存。原生 Portfolio.account() 返回 detached copy，源码明确要求每次重新调用获得最新账户状态（vendor/nautilus-trader/crates/portfolio/src/python/mod.rs）。取得 Account 后读取 balance_free(USDT)，将 Decimal wire 交给 Rust：max_total_delta/free ×1.5，per-symbol max position/free ×0.15，gross/free ×3.0，net/free ×1.0。账户/币种/余额缺失、非法数值、非正 free balance 均拒绝新单并保留原因。receipt 记录 account、currency、读取时间、原生事件时间若可用、free balance、multipliers 和每次计算阈值；不把本地读取时间冒充远端账户刷新时间。

order.base_qty_per_symbol：ETHUSDT="0.01"、SOLUSDT="0.1"；exact symbols coverage、正 Decimal 字符串、NT instrument size increment/precision 检查，禁止截断/默认数量。flatten 来源为实际 NT 仓位，不来源于 base quantity。

基础连接参数 api_endpoint、credentials、runtime.cache_database 与原生账户模式等继续保留；Redis 密码/凭证不进入输出或版本控制。配置移除旧 risk 占位（如确无consumer），不能以此丢弃已有真实安全 owner。

## Task 1：配置 contract 与失败判据

文件：config/schema.json、app/lattice_live.py:load_config、config/testnet.example.json、config/production.example.json、config/testnet.json（私有）。

在改实现前记录静态 contract 判据：旧 order_lifecycle 或十个旧字段必须拒绝；quote 参数/来源缺失必须拒绝；参数类型排除 bool、NaN、Infinity；qty exact coverage；min one-sided spread≥5、max≥min；horizon正整数、κ/γ正数；hedge_calculator_enabled=false。参数无隐式默认值。schema/parser一致，连接参数保持。

权威私有配置只在内存解析、差分、写回，credentials 全量保留且不输出；删除 runtime.max_runtime_secs；加入批准 quote/order/portfolio参数。配置与消费者整组就绪后才原子落地，不能先删除让其他caller破坏。

## Task 2：Rust/MMRS 真正参数化 consumer

文件：crates/lattice-adapter/src/lib.rs（可按模块拆分）、crates/lattice-py/src/lib.rs、必要 Cargo.toml。

建立参数化报价入口，调用真实 GLFTStrategy/A&S 而非 vendor_* research 样例；显式 κ/horizon/γ/φ输入。滚动库存风险 horizon 是计算时间尺度，不是停机时长，不能重建 runtime deadline。价格合成、数量 inventory skew、quote validity、portfolio风险决策归 Rust/native owner；Python只传 NT行情/订单/仓位/账户事实。

复用原生 signal/AdaptiveSpread/RiskLimits/PortfolioRiskCalculator/MultiUnderlyingManager；不可把research-only receipt改标签成为live consumer。RiskParity 当前原生使用vega作为volatility proxy，须核对perpetual输入映射；不能伪造期权Greek或把未知波动填零。实现当前可证明的native语义，缺失输入明确拒绝。

使用decimal字符串跨PyO3；qty/price按NT metadata严格校验，双边正常entry LIMIT/post_only=true/reduce_only=false。flatten MARKET/reduce_only=true，实际仓位方向/量native决定。

## Task 3：策略与 runner 同步迁移

文件：app/lattice_live.py:BoundedOrderLifecycleStrategy、run_order_lifecycle；crates/lattice-runtime/src/lifecycle.rs（必要native identity/permit接口）。

逐一消除 entry_side/entry_qty/entry_timeout_secs/flatten_timeout_secs/max_runtime_secs/cycles/hold_after_flatten_secs/expected_outcome/observation_mode/reconnect_after_position 的配置读取。双边订单按instrument/client_order/role路由，防旧cycle事件污染。cancel 由Rust报价有效性和风险决定；NT Clock只调度评估，不负责固定撤单截止。flatten/retry由实际库存与risk决定，未知请求先native对账，禁止盲重发。reconnect由native socket/lifecycle事实触发，恢复后先对账。

持续运行直到人工停止/真实风控熔断；运行控制归唯一supervisor，不搬成配置或隐藏一次循环。node.run()、shutdown前readback、finally dispose 保留；所有symbol clean后才成功退出。把legacy stability/outcome/rejection selector从normal caller彻底删除；不新增entrypoint/旁路或第二状态DB。

## Task 4：分类器与 receipt

文件：app/lattice_live.py 分类器和receipt；tools/receipt_validator.py（若依赖旧contract）；docs/OWNER-CALLER-MATRIX.md。

按实际NT订单事实输出submitted/pending/no-fill/partial/full/canceled/rejected/denied、flatten、reconciliation/readback。统计cycle作为实际计数，不能以configured cycles验收。Testnet总体只能OBSERVATION_ONLY/PARTIAL；reject/no-fill是事实，与安全失败分开，不预设结果。不从空Cache或running推断remote complete。

receipt逐标的写实际生效quote参数与parameter_sources；每次admission记录新free balance和计算阈值。SIM markout/adverse selection/spread capture与NT commission/realized_pnl/fill-mid deviation分层保留。

## Task 5：原子核对与报告

核对所有app/crates/tools/config operational调用点，不仅search字符串；旧字段不能被测试fixture隐藏重新注入。历史证据不删除、不重新升级；现有legacy测试需迁移/隔离，不能引用其历史green代表新实现。

提交前静态检查：.venv-nt-wheel/bin/python -m py_compile app/lattice_live.py；JSON/schema解析；Rust编译/fmt与必要PyO3 artifact构建；git diff --check。不执行Local/Mock/Sandbox/Backtest生命周期，不把静态检查当Testnet证据。不重建NT wheel、不改vendor。新增Rust必须构建对应Lattice artifact并绑定hash；Python-only无需wheel build。

报告 files/functions/检查输出/剩余缺口/下一步。只有schema、parser、config、caller全部迁移且无隐藏defaults才可称配置重构完成；用户确认后进入下一步。

## 后续分离验收

配置重构确认后，使用同一canonical runner证明Redis初始化、真实订单/仓位持久化和NT重启恢复；空数据库/空Cache不能证明恢复。数据库load不是远端reconciliation完成。Redis恢复确认通过后，再按2-symbol Testnet阶段执行；不在本计划报告轮启动交易。Redis allkeys-lru仅本阶段保留，Production必须处理容量/eviction并实际证明恢复完整性。

## 本轮边界

本轮仅写计划，不修改业务实现、不修改私有配置、不启动NT/Redis/交易验证。不存在把等待参数的超时视为用户决策；这里两个参数与free balance基准均来自用户明确的新决策。
