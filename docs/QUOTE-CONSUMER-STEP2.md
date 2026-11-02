# 扩大任务0：第二小步 quote consumer

起点 HEAD：1132c0c806e246682b2c040f7bf2589298b0da37。
状态：SOURCE_WIRED / PARSER_CHECK_OK / RELEASE_BUILD_OK / RUNNER_INITIALIZATION_BLOCKED。
本文件与源码同一独立提交；提交身份由 git log -1 --format=%H -- docs/QUOTE-CONSUMER-STEP2.md 取得。

## Owner / caller

canonical run_order_lifecycle → 每 symbol LiveGlftQuote → NT on_quote → Rust observe → NT Portfolio.net_position(instrument_id, account_id) → Rust plan → MMRS VolatilityEstimator / GLFTStrategy → tick 对齐、边界检查 → NT Price / venue admission → 原有 post-only LIMIT factory。

MMRS revision：36899f3e910997400bc95c3a8f3606776c002fbe。
报价参数来自权威 config/testnet.json 的显式 quote：GLFT、gamma 0.5、kappa 1.5、horizon 3600000 ms、phi 0.0、dynamic_gamma false、单边 min 5/max 50 bps。kappa/horizon 的 parameter_sources 都是 INITIAL_DEFAULT。
quote_contract 校验完整字段、有限数值、拒绝 bool、正 gamma/kappa、非负 phi、horizon [3000,86400000]、spread 约束和来源。当前未实现 CALIBRATED provenance consumer，明确拒绝，不能凭标签放行。

Rust 持有逐 symbol 连续一秒 NT midpoint 样本，当前秒不参与计算；缺秒重置，重复/逆序事件拒绝。至少三个完成价格样本，以免 MMRS calculate_simple 对仅一个 return 做 n-1 除法。波动率使用 MMRS 原生 VolatilityEstimator，显式 sqrt(365*24*3600) 年化因子，不使用其 daily sqrt(252) 默认。样本保留范围由显式 horizon 限定；一秒采样与365日时基是本 slice 固定算法语义，非配置fallback或运行停止门禁，尚无真实行情验证。

GLFTConfig::new 顺序 gamma/kappa/phi/horizon/min_absolute_spread；native min_absolute_spread=0，单边 bps 外层以真实 midpoint 转价格距离。MMRS rolling current_time=0、terminal_time=horizon，Unix epoch 仅用于样本顺序，不能把 horizon 当停机时限。负库存不截为0。
双边价格都由 MMRS 计算；Rust 施加单边 min、max、被动价格与NT tick。超 max 拒绝，不缩窄到允许范围；bid floor、ask ceil 后再检查边界。Python仅将已对齐Decimal字符串转换为 NT Price 并要求值相等。quote observation失败只关闭新entry，保留已有归因/flatten处理顺序。
receipt 新增 quote_parameters（含来源）、最后 quote_plan、quote_block_reason；计划包含原生 owner、volatility owner、样本数/时基/事件时间/库存。

## 实际验证

- cargo check --workspace：exit 0。
- cargo clippy -p lattice-adapter -p lattice-py --no-deps -- -D warnings：exit 101，既有 crates/lattice-py/src/lib.rs:79 facts tuple 触发 type_complexity；该行未在本步修改，未用allow压制，不宣称质量门禁全绿。
- cargo build --release -p lattice-py：exit 0，仅既有SIM vendor warnings。
- release lattice_py.so import：LiveGlftQuote_export=True；没有运行合成行情/Mock/Local lifecycle。
- liblattice_py.so 与 canonical target/release/lattice_py.so SHA256 均为 0959f267c8e1e44eefdc36f1291d86598ae488568d0ad2f6b8f29cc3a6e1000d。
- py_compile、rustfmt --check、git diff --check：exit 0。
- 真实 load_config 解析批准 quote 和上一小步逐 symbol quantities；私有配置只新增 quote，其他所有字段内存比对保持一致，凭证未输出或进Git。
- 已加载 NT Portfolio 实際方法名为 net_position(self, instrument_id, account_id=None)，而不是 Rust源码内部 net_position_for_account；caller 使用运行时实际公开 API。
- 唯一 canonical 命令 .venv-nt-wheel/bin/python app/lattice_live.py --run-order-lifecycle --config config/testnet.json：exit 1，missing required order lifecycle configuration: ['order_lifecycle']。quote和数量contract已通过；发生于NT/网络启动前。

## 剩余边界

当前仍有旧 entry_side 单边订单身份、timeout/cycles/hold/expected/reconnect selectors 与 required order_lifecycle。GLFT双边计算不等于双边订单生命周期完成。旧 POST_ONLY_CROSS 等selector与native报价矛盾，使用时明确fail-closed。
OBI/OFI signal skew 与 AdaptiveSpread 四层报价组合尚未接入本 slice；不得把 standalone GLFT slice 宣称完整四层报价完成。
schema保留旧/新规划能力，不在本步将它收窄为GLFT-only；其中 AS/dynamic_gamma/CALIBRATED仍是schema能力描述，当前consumer不支持并拒绝。完整schema/parser统一待后续步骤。
本步未证明实时采样、报价、下单、成交、flatten或远端终态；Testnet NOT_RUN，Production NOT_READY。扩大任务0未完成，不进入任务1或下一小步。
