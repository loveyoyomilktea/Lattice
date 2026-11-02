# 权威方案第一部分：NT 原生能力审计

evidence_class=HISTORICAL_ONLY
source_revision=6de5fa69465243cdd25b210da7c458f74d6c5344
worktree_revision=331d9357f305372c9fddc3909146620a58c72eba
runtime_verified=false
superseded_by=docs/CURRENT-PROJECT-STATUS-20261008.md

状态：AUDIT_COMPLETE / IMPLEMENTATION_INCOMPLETE / TESTNET_NOT_RUN。
此文件是源码审计记录，不是验证 receipt，不提供 Testnet 或 Production 通过结论。
执行顺序遵循用户《LATTICE 做市系统完整方案（从立项到生产）》：第一、第二部分可并行；第三部分依赖前两部分；第四部分依赖第三部分；每步报告并等待用户确认。

## 实际来源

- 项目 HEAD：6de5fa69465243cdd25b210da7c458f74d6c5344，工作树已有未提交修改。
- NT 源码 HEAD：9a34c92e8db532a0f463a76c0d65580ea8a4881a，vendor 工作树有未提交修改。
- MMRS HEAD：36899f3e910997400bc95c3a8f3606776c002fbe。
- SIM HEAD：ca9fe4c1dd0b14587e0658ad23d41b7ba836d447。
- 构建基线：LATTICE_BUILD_BASELINE.md。源代码存在与 loaded wheel 能力必须分别证明；本步未导入 wheel、构建或运行策略。

## NT 十项 owner/caller 审计

| # | 能力及 native owner | 当前 canonical caller | 裁决及缺口 |
|---|---|---|---|
| 1 | NT BinanceDataClientFactory / BinanceExecutionClientFactory | app/lattice_live.py:2698 的订单 LiveNode builder 注册 Data/Execution | SOURCE_WIRED；环境硬编码 TESTNET；未证明同代码 Production 参数化。use_ws_trading=False 是原生传输选项，不是旁路或架构违规。 |
| 2 | NT Strategy market callbacks / DataEngine | 数据路径 on_quote、on_trade、on_book；订单路径 on_start 订阅 quote，DataTester 注册完整 instrument 列表 | PARTIAL；现有 on_book 是定时 book callback，不能等同 on_book_deltas 或增量连续性证明；真实策略 Rust 信号 consumer 未闭环。 |
| 3 | NT OrderFactory / ExecutionClient | order_factory.limit、submit_order；flatten 使用 native market order | SOURCE_WIRED；当前是 scalar entry quantity 和方向型 bounded lifecycle，尚非双边做市。 |
| 4 | NT Order / Cache / native events | on_order_submitted/accepted/filled/canceled/expired/rejected/denied，通过 Rust router 校验 instrument/client-order/strategy/cycle | SOURCE_WIRED；不能据此声称当前多标的长时间真实运行完成。 |
| 5 | NT Portfolio / Cache 的 native Position facts | positions_open 按 instrument 和 strategy 做 owned cleanup，account-scope readback 不过滤 strategy | PARTIAL；NT facts 保持权威；MMRS 库存报价及组合风险实时消费未完成。 |
| 6 | NT MessageBus / Strategy / LiveNode | 原生 Strategy 回调进入同一 LiveNode | SOURCE_WIRED；Python 当前仍包含大量生命周期和决策逻辑，违反目标薄控制面，后续需迁回 Rust/MMRS，避免第二状态 owner。 |
| 7 | NT subscribe_socket_state / reconnect_socket | _request_active_position_reconnect 调用原生 reconnect_socket | PARTIAL；仍由 reconnect_after_position 配置开关控制；重连后的先对账再恢复报价 gate 未证明。 |
| 8 | NT LiveNode startup reconciliation | 订单 builder .with_reconciliation(True) | CONFIGURED_UNPROVEN；启用不等同完成。现有 per-symbol Cache 三查询是同节点观察，remote completion/coverage 保持 UNKNOWN；不能使用空 Cache/node.is_running 替代远端证明。 |
| 9 | NT CacheDatabaseFactory / RedisCacheConfig | read-only build_node 仅 network_enabled=false 时注册 with_cache_database_factory；订单 builder 无数据库注册 | MISSING_CANONICAL_ORDER_CALLER；没有本步 Testnet load/save/restart 证据。不能直接把只读研究配置的 localhost 默认值搬入 live runner。 |
| 10 | NT LiveRiskEngineConfig / native RiskEngine | 订单 builder .with_risk_engine_config(LiveRiskEngineConfig()) | SOURCE_WIRED；源码 bypass 默认 false，原生 submit/modify rate 参数存在；本步无 loaded artifact/实际限速证据。需显式 bypass=false，声明并消费权威限额参数。 |

## 跨部分依赖

1. 当前配置 parser 仍要求旧 order_lifecycle；不得单独删除 caller 所依赖字段制造半迁移，也不得补临时 order_lifecycle 或默认值让 runner 启动。
2. MMRS GLFT/AdaptiveSpread/组合风险等研究入口的 default_quote_impact=false、orders_enabled=false 不能充当 canonical 策略 consumer。第一部分审计不把这些项升级为已完成。
3. SIM bridge 已有 quote/fill/position 接线，但实际成交、费用、仓位、分标的 markout 的 Testnet cohort 仍未证明；现有归因 tracker 跨标的隔离需在第三部分核对。
4. 固定 entry/flatten/max-runtime timer 使用 NT Clock 只证明原生时钟 caller，不证明报价/风控驱动撤单或 supervisor 单一 owner。
5. 未提交 NT 修改属于 source draft，不因当前工作树包含这些改动而推断 wheel 已加载；不在本审计内重建 NT 或接受 draft。

## 下一实施步

在同一 canonical 订单 builder 接通 NT 原生 CacheDatabase，建立显式权威连接参数、启动恢复与远端对账门禁，再通过同一 Testnet runner 产出实际 save/load/recovery 证据。该步骤需要第二部分提供声明式持久化参数，不能依靠临时配置或 localhost 默认值绕过。

本步未修改策略、schema、私有配置、vendor 或凭证；未进行网络调用、下单、Local/Mock/Sandbox/Backtest 验证或 Testnet 启动。第一部分保持 IN_PROGRESS；后续阶段保持 PENDING。用户确认本步报告后推进下一实施步。
