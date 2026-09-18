# Project Lattice 后续开发计划

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** 在不改变默认 A&S/报价行为的前提下，把当前 receipt-only 与小样本 TESTNET 生命周期验证推进为可审计、可重复、可逐步扩展的 NT v2 研究执行系统；生产接入继续保持关闭。

**Architecture:** NautilusTrader v2.0.0rc4 负责原生 Data/Execution/LiveNode；项目负责 A&S、microprice/OBI 当前状态估计、组合风控、订单生命周期、归因和 reconciliation。Rust/PyO3 只承担已通过边界测试且有 benchmark 依据的热路径；Python 保留镜像和故障安全路径，直到逐事件 parity 完成。

**Tech Stack:** Python 3.12、pytest、NautilusTrader rc4、Rust workspace、PyO3、Binance Futures TESTNET。

---

## 当前基线与硬约束

- 当前质量基线：Python 55 passed；Rust workspace、fmt、clippy 均 PASS。
- 最新执行证据：L86 trading-stream reconnect + active position flatten；远端最终 open orders=0、positions=0、HEDGE、canTrade=true。
- L83 的不完整 reconnect cohort 必须保留为 PARTIAL，不得删除或升级。
- 默认 A&S、microprice/OBI center、volatility spread、inventory controls 和 queue weight=0 不得因单次或小样本 Testnet 观察改变。
- 当前 BTCUSDT/ETHUSDT 仅为开发 fixture，不是最终 universe、容量上限或固定名单。
- 正常订单必须 post-only maker-only、non-reduce-only；reduce-only taker 仅限明确 emergency flatten。
- 每个门禁都必须保存结构化 JSON，区分 receipt-only、Backtest/Sandbox、TESTNET execution、attribution observation 和 production。

## 阶段顺序总览

1. 修正并固化证据/运行配置审计面。
2. 完善订单生命周期与 reconnect 故障注入的本地 deterministic coverage。
3. 扩大可配置、多标的 TESTNET 生命周期 cohort，但不做策略调参。
4. 建立分 horizon 的 execution/adverse-selection attribution 样本体系。
5. 做真实运行时配置 universe 与组合风控集成验证。
6. 做 Paper/Replay/长时 shadow 稳定性门禁。
7. 只有全部独立门禁完成后，才讨论生产候选；当前没有生产批准。

---

## 阶段 1：证据与运行配置审计

### Task 1.1：统一 handoff 与最新证据索引

**Files:**
- Modify: `evidence/PROJECT-LATTICE-HANDOFF-2026-09-13.json`
- Create/modify: `evidence/README.md`（如项目采用索引文件）

**要求：**
- 记录 L48–最新门禁，保留 BLOCKED/PARTIAL/incident。
- 单独记录“当前 runner stopped”和“历史上 order-enabled experiments occurred”。
- 记录最新 native artifact、NT commit、Python/Rust 测试基线。
- 不回显凭证。

**验证：**
- JSON parse。
- 用脚本检查每个列出的 evidence 文件存在。
- 检查 latest evidence 与最新实验一致。

### Task 1.2：补充正式 runner 的 resolved configuration receipt

**Files:**
- Modify: `scripts/nt_rc4_formal_testnet_multisymbol.py`
- Test: `tests/test_nt_rc4_formal_testnet_multisymbol.py`

**要求：**
- 启动前输出不含秘密的 resolved symbols、quantities、timeouts、reconnect mode/count、inside-spread flag。
- 明确区分 fixture 与运行时环境变量。
- 对重复 symbol、空 symbol、数量精度和非法 timeout 保持 fail-closed。

**验证：**
- 先写 parser/config RED tests。
- `./.venv-nt-rc4/bin/python -m pytest tests/test_nt_rc4_formal_testnet_multisymbol.py -q`
- `py_compile`、JSON receipt 校验。

---

## 阶段 2：生命周期与故障注入

### Task 2.1：完成 entry CANCELED/EXPIRED/REJECTED 的统一终态测试

**Files:**
- Modify: `scripts/nt_rc4_formal_testnet_multisymbol.py`
- Test: `tests/test_nt_rc4_formal_testnet_multisymbol.py`
- Native lifecycle tests: `crates/lattice-lifecycle/tests/flatten.rs`

**要求：**
- 覆盖零成交 reject/cancel/expire。
- 覆盖部分成交后 CANCELED/EXPIRED，再 flatten 实际成交量。
- 覆盖 late event 到达其他标的已 terminal 之后的 global terminal predicate。
- 证明 `finalize_entry()` 不允许无 entry fill 的非法调用，且不会放大 flatten 数量。

**验证：**
- TDD RED → GREEN。
- `cargo test -p lattice-lifecycle`。
- 重建 `cargo build -p lattice-py --release`，复制实际加载的 `target/release/lattice_py.so`。
- Python native boundary test 和全量回归。

### Task 2.2：补充 cancel/expire 后的真实 TESTNET 小样本

**前置：** 每次运行前重新执行签名只读 preflight；订单数量和 symbol 显式配置；外部 hard timeout 必须大于 runner 正常完成窗口。

**实验：**
- 一次零成交 timeout/cancel cohort。
- 一次 partial fill 后 entry expired/canceled cohort（若市场条件自然产生）。
- 不使用 supervisor SIGTERM 作为正常终态。

**证据要求：**
- entry/flatten/fill/fees 分开。
- 每个 symbol 的 terminal status 单独记录。
- 远端 open orders、positions 必须独立 read-back 为零。
- 如果没有自然 partial fill，记录为未证明，不人为制造盈利结论。

---

## 阶段 3：Reconnect 与运行时数据连续性

### Task 3.1：重复 market/trading reconnect cohort

**Files:**
- Modify only if needed: `scripts/nt_rc4_formal_testnet_multisymbol.py`
- Test: `tests/test_nt_rc4_formal_testnet_multisymbol.py`

**要求：**
- 分别测试 market-stream 与 trading-stream，不能混合解释。
- 覆盖 flat、resting no-fill、active position 三种状态。
- 预先计算触发阈值，确保 timeout/flatten delay 足以跨越目标阈值。
- 至少记录 requested/succeeded、subscription restore、book rebuild、WS trading API restore、order state 和 position state。

**验证：**
- 每个 stream 至少 2 次 reconnect 的完整 cohort。
- active position 期间至少一次 repeated reconnect。
- 任何只发生一次的结果保持 PARTIAL。
- 每次运行结束后独立签名 preflight。

### Task 3.2：L2 sequence/reconnect hard gate

**Files:**
- Inspect/modify: `scripts/nt_rc4_testnet_native_l2_receipt.py`、`scripts/nt_rc4_testnet_native_l2_receipt.py`
- Tests: `tests/test_lattice_signals_binding.py` 或新增 `tests/test_l2_receipt_contract.py`

**要求：**
- 记录每标的 first/last sequence、callback errors、crossed book、book rebuild 次数。
- 如果出现 unsynchronized book、sequence gap、1008 rate-limit、missing symbol，则 receipt 必须为 PARTIAL/BLOCKED。
- L1 QuoteTick receipt 不得被当作 L2 证据。

**验证：**
- 先跑 credential-free native L2 receipt，再跑有 reconnect 的 L2 receipt。
- 检查每标的状态，不以整体进程 exit code 替代数据完整性。

---

## 阶段 3.5：微阿尔法信号研究与晋级门禁

这一阶段是独立研究轨道，不等同于生命周期工程，也不默认改变 A&S。这里的“微阿尔法”只指利用当前可观测市场状态改善被动成交后的费用后期望：

`captured spread - maker fee - adverse selection - inventory/flatten cost`

不做未来涨跌预测；microprice、OBI、OFI、trade flow、queue context 和 volatility 只能作为当前 fair-value、reservation、spread、size 或 permission 的候选输入，并必须说明其改变了哪个字段。

### Task 3.5.1：信号状态与标签定义

**Files:**
- Inspect/modify: `scripts/signal_state_store.py`
- Inspect/modify: `scripts/queue_context.py`
- Create/modify: `scripts/micro_alpha_signals.py`
- Test: `tests/test_lattice_signals_binding.py`
- Create: `tests/test_micro_alpha_signals.py`

**要求：**
- 明确定义每个信号的输入、单位、时间窗口、更新频率、序列和 freshness 条件。
- 至少单独审计：microprice、multi-level OBI、OFI、signed trade flow、queue proxy、realized volatility、inventory state。
- 每个信号标注：`IMPLEMENTED`、`WIRED`、`SHADOW_ONLY` 或 `UNIMPLEMENTED`。
- 任何非有限、过期、乱序、缺档输入 fail-closed。
- 明确区分当前状态估计与未来收益预测；默认不允许方向性预测模块改变订单。

**验证：**
- 每个信号先写 deterministic RED test，再实现最小函数。
- 覆盖方向性、边界、零深度、非有限值、时间戳/序列错误。
- 与 Rust/PyO3 参考实现做数值 parity。

### Task 3.5.2：信号到报价字段的可解释映射

**Files:**
- Inspect/modify: `crates/lattice-core/src/*`
- Inspect/modify: `crates/lattice-py/src/lib.rs`
- Test: `crates/lattice-core/tests/signals.rs`
- Test: `crates/lattice-core/tests/quote_signals.rs`

**要求：**
- 建立 contribution ledger：
  - A&S inventory contribution
  - microprice contribution
  - OBI contribution
  - OFI/trade-flow contribution（若启用）
  - queue contribution（研究态）
  - final reservation/center
- 保持符号约定：microprice/买方不平衡上移 center，卖方不平衡下移 center，long inventory 下移 reservation。
- volatility 主要改变 spread，不能被伪装成方向信号。
- 每个 overlay 必须明确作用于 center、spread、size、permission 或 admission。
- 默认路径仍使用 baseline；研究信号通过显式 variant/shadow 开关隔离。

**验证：**
- 对每个 overlay 做 zero-weight、positive-weight、negative-direction 和 non-finite tests。
- 确认关闭 overlay 时 baseline 完全不变。
- 确认只改变 intended field，不意外改变 maker semantics、reduce-only 或风险上限。

### Task 3.5.3：离线/在线 shadow 标注与未来 mid 标签

**Files:**
- Create/modify: `scripts/micro_alpha_shadow_receipt.py`
- Create/modify: `scripts/attribution_schema.py`
- Test: `tests/test_micro_alpha_shadow_receipt.py`

**要求：**
- 对每个信号保存当时的 signal value、entry reference mid、1s/5s/15s future horizon mid（或明确窗口）。
- 计算 direction-aware future mid markout，但标签只用于研究，不代表成交。
- 同时记录 maker execution deviation、flatten deviation、fees 和 realized net，禁止混成单一 PnL。
- L1、L2、Trade 数据来源分别标注；QuoteTick 不得冒充 L2/queue 数据。
- 运行时只输出有界聚合统计，不要求落盘全部原始行情。

**验证：**
- deterministic synthetic vectors 验证 label 符号和 horizon 对齐。
- 实时 TESTNET shadow 运行验证每标的 signal count、label count、missing label、stale event、sequence gap。
- label 不完整时标记 `PARTIAL_COHORT_OBSERVATION_ONLY`。

### Task 3.5.4：冻结 baseline 的分层 A/B 与识别性检查

**要求：**
- baseline、candidate、zero-weight variant 使用完全相同的输入、费用、精度、风险限制和事件流。
- 按 symbol、horizon、spread regime、volatility regime、inventory regime、trade direction、reconnect mode 分层。
- zero-inventory 且相同参数的 baseline/candidate 结果若数学上重合，标记 `NOT_IDENTIFIABLE_ZERO_INVENTORY`，不得通过改 gamma 制造差异。
- 研究信号只有在同时改善 adverse selection/markout、execution quality 或 risk cost 时才进入候选晋级。
- 仅“quote 合法”“spread 更宽”“单次 PnL 更高”不构成改善。

**最小晋级条件：**
- 足够的、独立的、多 horizon、分层样本；
- baseline/candidate 的信号覆盖率和有效样本数可比；
- 明确报告均值、分位数、尾部风险、费用和 flatten cost；
- 没有 sequence、freshness、生命周期或 reconciliation 回归；
- 至少一次 Paper/Sandbox 和一次 TESTNET shadow/controlled execution 复核；
- 通过后仍需人工确认，默认 A&S 不自动切换。

**失败条件：**
- 小样本、单标的、单 horizon、零 inventory 不可识别、信号覆盖率不一致、样本选择偏差、或者候选只改善 gross spread 而恶化 adverse selection。
- 失败或不足时保持 `RESEARCH`/`OBSERVATION_ONLY`，不改变默认报价。

---

## 阶段 4：归因与样本体系

### Task 4.1：固定 entry/horizon reference 与分层 schema

**Files:**
- Modify: `scripts/nt_rc4_formal_testnet_multisymbol.py`
- Create/modify: `scripts/attribution_schema.py`
- Tests: `tests/test_nt_rc4_formal_testnet_multisymbol.py`

**字段：**
- instrument、side、entry reference mid、horizon reference mid
- entry execution price/deviation
- flatten execution price/deviation
- entry/flatten fees
- quantity、horizon、reconnect mode、lifecycle status
- direction-aware markout、realized net

**要求：**
- 费用、entry deviation、flatten deviation、adverse selection、realized net 不合并。
- 不完整 cohort 不得进入完整 cohort 聚合。
- Decimal/finiteness/positive reference fail-closed。

**验证：**
- RED → GREEN 单测。
- 固定 1s/5s/15s 或明确其他 horizon，禁止混合聚合。
- 运行 deterministic vectors，验证符号和费用计算。

### Task 4.2：TESTNET 分层 observation cohort

**要求：**
- 先完成 minimum complete signal stack，再采集参数观察。
- 同一实时流中保留 baseline 与研究 variant，但 queue proxy、GLFT、OFI、Queue Dynamics 仍 shadow/research-only。
- 目标是样本完整性和风险归因，不是追求短期正收益。
- 每个 horizon、symbol、reconnect mode、entry mode 单独统计。

**禁止：**
- 不根据单次或小样本改变 A&S/default quote。
- 不把 TESTNET fill 直接外推生产性能。
- 不把高胜率或单次正 realized net 写成 profitability PASS。

---

## 阶段 5：动态 universe 与组合风控

### Task 5.1：运行时 universe 热增删边界

**Files:**
- Inspect/modify: `crates/lattice-core/src/universe/*`
- Inspect/modify: `crates/lattice-lifecycle/src/*`
- Tests: `crates/lattice-core/tests/universe.rs`、`tests/universe_reconciliation.rs`
- Runtime receipt: `scripts/nt_rc4_multisymbol_signal_state_receipt.py`

**能力分级：**
1. 代码支持动态 universe。
2. 启动时从实时 metadata 重载。
3. 运行中热增删，且新增标的完成 data/metadata/state 初始化，删除标的先 draining、撤单、flat、reconcile。

**要求：**
- 逐级验证，不能把静态 symbols 列表当动态 universe。
- 新增/删除失败必须 atomic、不改变旧 universe。
- 每个 instrument 状态隔离，组合级 gross/net risk 重新计算。

### Task 5.2：组合 risk admission 与 pending exposure

**要求：**
- risk 使用 quantized quantity 和 pending orders。
- symbol、gross、net、inventory hard limit 优先级明确。
- 一标的 active reconnect/flatten 时，其他标的不得绕过组合限制。
- normal quote 与 emergency risk reduction 的权限分离。

**验证：**
- Rust unit/integration tests。
- 多标的 deterministic fixture。
- 不连接真实订单路径，直到所有风险门禁通过。

---

## 阶段 6：长时 Paper/Replay/Shadow

### Task 6.1：长时 receipt-only shadow

**要求：**
- 使用真实 TESTNET L1/L2 数据、内存聚合，不必落盘原始行情。
- 记录事件率、callback latency、reconnect、sequence integrity、quote validity、backpressure。
- 运行期间不得有 ExecutionClient 或订单副作用。

### Task 6.2：Paper/Sandbox 长时生命周期

**要求：**
- 多标的、部分成交、取消/拒绝、reconnect、cleanup。
- 统计每类终态，不能只看最终 PnL。
- 任何残留订单/仓位都阻断后续阶段。

**退出标准：**
- 长时窗口完成。
- 无未解释错误、sequence gap、状态泄漏、订单归属错误。
- 完整 evidence JSON 和 raw log path。

---

## 阶段 7：生产候选门禁（当前不得执行）

只有以下全部独立通过后才可提出 production review：

- native boundary parity
- L1/L2 freshness/sequence/reconnect
- dynamic universe and metadata
- per-symbol and portfolio risk
- order lifecycle/reconciliation/adoption
- partial-fill and emergency flatten
- long-duration Paper/Shadow
- 分 horizon、分层、足够样本的费用后归因
- 明确的生产 universe、limits、rate limits、credential/account isolation
- 独立 fail-closed cleanup 和远端复核

当前结论：不满足生产候选条件，继续保持 `NOT_READY`。

## 每个开发切片的固定执行模板

1. 读取当前代码和最新 handoff。
2. 写一个最小、精确的 failing test。
3. 运行并确认 RED 原因正确。
4. 实现最小修改，不顺带重构。
5. 运行 targeted test。
6. 运行 Python full suite。
7. 运行 `cargo test --workspace`、`cargo fmt --all -- --check`、`cargo clippy --workspace --all-targets -- -D warnings`。
8. 如涉及 PyO3，重建并验证实际 release `.so`。
9. 如涉及 TESTNET，先 signed read-only preflight，结束后独立 remote read-back。
10. 写结构化 evidence JSON，明确 PASS/PARTIAL/BLOCKED/RESEARCH 和证据边界。
11. 更新 handoff，保留历史 incident。

## 风险与取舍

- 更激进的 inside-spread 入口提高成交概率，但会引入明显的 taker flatten cost；只能作为执行语义实验，不得作为默认报价。
- 短样本能验证生命周期，不能识别 A&S/queue weight 的长期收益；默认逻辑保持不变。
- 反复 reconnect 会增加 TESTNET 事件和限频风险；必须控制次数、间隔、hard timeout，并在 1008 或 sequence 异常时停止解释。
- 动态 universe 的热增删比启动时重载复杂很多；应先完成静态代码能力与启动重载，再进入热增删。
- Rust 性能优势只有在真实 Python boundary、事件路径和生命周期 parity 后才有晋级依据。

## 预期下一项

优先执行 Task 3.1：重新设计一个可确保达到阈值的 trading-stream repeated reconnect cohort，或先完成 Task 4.1 的归因 schema 固化；两者都不得改变默认 A&S/queue weight。每次 TESTNET 执行前仍必须重新 preflight，执行后必须独立确认远端订单和仓位为零。
