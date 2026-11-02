# LATTICE 完整改整改收敛方案

> **For Hermes:** 按本方案使用 TDD、canonical-trading-system-audit 和 evidence-driven-trading-validation 逐阶段执行；每个阶段都必须产生当前 HEAD 绑定的证据后才能进入下一阶段。

**Goal:** 将 Lattice 从当前“NT 只读路径可运行、MMRS/SIM 多数仅 research wiring、订单风险绕过、归因和交易所规则门禁缺失”的状态，收敛为单一 Rust/PyO3/NT canonical 链路，并满足 32 项接线、6 项功能、3 项技术栈、3 条链路和 Testnet 真实生命周期的交付门禁。

**Architecture:** 保留 `RuntimeUniverse -> admission -> NT LiveNode/Data/Execution -> NT callbacks -> reconciliation/readback` 唯一主链路。NT 是行情、订单、成交、Portfolio、Cache 和生命周期事实的权威来源；MMRS 是报价/风险原生 owner；SIM 是归因 owner；Rust/PyO3 负责 typed adapter、permission 和 wire；Python 只做配置、编排、callback wire 和 receipt 序列化。

**Tech Stack:** Rust 2021、PyO3、NautilusTrader 2.0.0rc4 wheel、pinned market-maker-rs、scoped microstructure-sim `orderbook-core` + `metrics-engine`。

**Baseline:** 当前 HEAD `51595a9a9f1b4fd1770f03583553fed062c5886e`。当前结论为 `24 WIRED / 0 SELF_IMPLEMENTED / 7 MISSING / 1 VIOLATION`；功能 `3/6`，技术栈 `0/3`，能力链路 `0/3`，Testnet 仅有真实 no-fill observation，没有真实成交/平仓归因。历史 receipt、handoff 和 task matrix 不得直接升级当前结论。

---

## 一、不可改变的收敛约束

1. 不创建第二个 runner、临时 runner、REST order owner 或旁路 cleanup。
2. 所有新能力必须挂入现有 `app/lattice_live.py` canonical entrypoint，必要时只增加 CLI mode/receipt，不增加平行入口。
3. 正常 entry 永远是 `LIMIT + post_only/maker-only + reduce_only=false`。
4. flatten 只允许明确的 `reduce_only=true` 例外，且数量必须等于实际已成交数量。
5. 所有正常订单必须经过 native RiskEngine、native risk permission 和唯一 Admission 入口；禁止 `LiveRiskEngineConfig(bypass=True)` 出现在 canonical order path。
6. NT Cache/OMS/Portfolio 是订单、成交、仓位、账户事实的唯一来源。Python 不得保留第二份权威 lifecycle/position 状态机。
7. Rust/PyO3 只暴露 native owner 的 typed API；Python 不得重新计算 fee、markout、execution deviation、realized net 或风险状态机。
8. pinned native source/API 缺失时保持 `MISSING_SOURCE/BLOCKED`，不以 midpoint、Python 公式或 Lattice 自研实现冒充 native capability。
9. Local receipt、Paper/Shadow、Testnet、Production 证据严格分层；任一层不升级另一层。
10. Testnet 的 full-fill/no-fill/partial-fill 不作为预期结果。确定性 full/no/partial 只在 canonical local mock venue 验证；Testnet 只记录实际观察。
11. 每个阶段必须遵循：`RED regression -> minimal canonical change -> GREEN -> full local gates -> fresh current-head receipt -> metadata update -> clean commit`。
12. 每个 receipt 必须包含 `code_revision`、owner、caller、runner exit code、orders_submitted、execution_client、credentials_used、evidence_boundary 和独立终态。

---

## 二、目标架构和唯一状态边界

```text
config/testnet.json or config/production.json
  -> Rust RuntimeUniverse
  -> fresh signed VenueSnapshot + exchange-rule Admission
  -> native RiskPermission chain
       RiskLimits
       -> CircuitBreaker
       -> DrawdownTracker
       -> PortfolioRiskCalculator
       -> CorrelationMatrix
       -> MultiUnderlyingManager
       -> VPIN
       -> Admission
  -> NT LiveNode
       Binance DataClient
       Binance ExecutionClient
       NT MessageBus
       NT RiskEngine
       NT Cache/OMS
       NT Portfolio
  -> NT QuoteTick/TradeTick/OrderBook/order/fill/position callbacks
  -> Rust/PyO3 typed callback wire
       MMRS quote owner
       SIM metrics-engine attribution owner
  -> native reconciliation/readback
  -> current-head receipt
```

事实来源划分：

| 事实 | 唯一权威来源 |
|---|---|
| QuoteTick/TradeTick/OrderBook | NT DataClient/DataEngine/Strategy callback |
| Order state/fill/cancel/reject | NT Order/OMS/Cache |
| Position/account/PnL state | NT Portfolio/Cache |
| Exchange filters/brackets/mode | fresh signed Binance/NT venue snapshot |
| Runtime symbols/permit/draining | Rust `RuntimeUniverse` |
| Native quote math | MMRS |
| Native permission/risk math | MMRS + Rust permission adapter |
| Markout/fee/deviation/realized-net semantics | SIM `metrics-engine` if native fields exist |
| Python receipt | serialization only，不是事实 owner |

---

## 三、阶段总览和依赖顺序

| 阶段 | 名称 | 主要目标 | 前置 | 通过后才能进入 |
|---|---|---|---|---|
| P0 | Current-head baseline rebinding | 冻结当前 HEAD、修正 stale metadata 边界 | 无 | P1 |
| P1 | Safety/owner boundary repair | 消除 RiskEngine bypass、重复状态、Admission bypass | P0 | P2 |
| P2 | NT data/cache completeness | 补齐 Quote/Trade/Book callback、Cache load/save | P1 | P3 |
| P3 | Venue-rule Admission + RuntimeUniverse control plane | 交易所规则门禁、热增删、活动/暂停 | P1 | P4 |
| P4 | Native capability recovery | GLFT、RiskLimits、microprice source/API 审计 | P0 | P5/P6/P7 |
| P5 | Canonical quote path | A&S/GLFT + OBI/OFI + Adaptive Spread 的 native 组合路径 | P2/P3/P4 | P8 |
| P6 | Canonical risk/permission path | 风控链路、阈值、异常监测、应急暂停 | P1/P3/P4 | P8 |
| P7 | Native attribution convergence | NT event -> PyO3 -> adapter -> SIM，补齐字段或保持 BLOCKED | P2/P4 | P8 |
| P8 | Local/Paper gates | deterministic lifecycle、Paper/Shadow zero-order soak | P5/P6/P7 | P9 |
| P9 | Fresh bounded Testnet | 实际 entry/fill/flatten/reconciliation/readback/attribution | P8 | P10 |
| P10 | Release/Production gates | release baseline、Production 独立门禁 | P9 | 交付/生产评审 |

---

## P0：Current-head baseline rebinding

### 目标

建立唯一当前基线，清理旧 handoff/task matrix 对当前 HEAD 的误导，禁止旧 revision receipt 被重新标注为当前证据。

### 文件和边界

- Read-only inspect：`git rev-parse HEAD`、`git status --short --branch`、submodule revisions。
- 维护：`evidence/TASK-MATRIX.json`、`evidence/CHECKPOINT.json`、`docs/OWNER-CALLER-MATRIX.md`、`docs/CLEAN-ROOM-HANDOFF.md`。
- 保留全部旧 receipt，不覆盖、不重命名、不改写历史结论。
- 当前正式代码 revision 固定为 `51595a9a9f1b4fd1770f03583553fed062c5886e`，后续代码 commit 移动后必须重新绑定。

### 步骤

1. 计算历史 formal receipt 的总数、匹配当前 HEAD 数、stale 数。
2. 建立当前 32 项接线矩阵，每行至少包含 capability、native framework、owner path/line、caller path/line、state、evidence class、next action。
3. 将旧 handoff 中与当前 HEAD 不一致的结论标为 historical/stale，不进行文字覆盖式“修复”。
4. 定义新的 receipt 命名规则：`evidence/current/<gate>-<UTC timestamp>.json` 或等价 additive path；禁止覆盖历史 receipt。
5. 以后每次 code commit 后先捕获 `exercised_code_revision`，代码和证据 metadata commit 分开记录。

### 验证

```bash
git rev-parse HEAD
git status --short --branch
git submodule status
.venv-nt-wheel/bin/python -m pytest -q
cargo test --workspace --all-targets
python3 tools/self_containment_guard.py
python3 -m compileall -q app tests tools
```

### P0 通过条件

- 当前 revision 唯一且所有新 receipt 绑定该 revision。
- stale receipt 数量可计算，旧证据保持 byte-for-byte 不变。
- worktree clean。
- 仍保持 `order_gate=CLOSED`，不触发 Testnet order phase。

---

## P1：Safety、唯一 owner 和唯一 Admission 修复

这是最高优先级整改。P1 未通过前不得重新运行 Testnet order-enabled。

### P1.1 消除 RiskEngine bypass

**当前缺口：** `app/lattice_live.py:806,834,1697,1802` 使用 `LiveRiskEngineConfig(bypass=True)`。

**目标：** 所有 canonical LiveNode，包括 data-only、reconnect、order lifecycle，都使用 native RiskEngine；data-only 仍然 `trading_enabled=false`，但不绕过 RiskEngine。

**文件：**

- Modify：`app/lattice_live.py:798-857,1682-1717,1787-1835`。
- Test：`tests/test_canonical_entrypoint.py`。
- Native owner：`vendor/nautilus-trader/crates/risk/src/engine/config.rs:47-55`、`engine/mod.rs:595-668`。

**RED：**

- 增加 subprocess regression：扫描实际 order-enabled canonical path 的 receipt/config，要求 `risk_engine_bypass=false`。
- 用 native risk config 设置极低 `max_order_submit`，第二个 submit 必须得到 `OrderDeniedReason::RateLimitExceeded`。
- 用非零 `max_notional_per_order` 验证超限 order 被 deny，不能到 Binance。

**GREEN：**

- 使用 `LiveRiskEngineConfig` 默认 native path，明确设置 `max_order_submit_rate`、`max_order_modify_rate`、`max_notional_per_order`。
- receipt 暴露：`risk_engine_bypass=false`、`rate_limit_config`、`risk_denied_count`、`risk_denial_reasons`。
- reduce-only flatten 只走 native full-position/reduce-only permission，不绕过所有风险检查。

**验收：**

- Rust/Python targeted tests。
- canonical local order mode。
- data-only current-head receipt。
- 不触发 Testnet order。

### P1.2 消除 Python lifecycle duplicate owner

**当前缺口：** `app/lattice_live.py:1224-1237,1432-1666` 在 Python 维护 entry/flatten quantity、terminal、cycle 和 failure state。

**目标边界：**

- NT Cache/OMS/Portfolio 是订单、成交、仓位事实 owner。
- Rust adapter/PyO3 是 derived lifecycle classification/permission owner。
- Python 只把 NT typed event 转成 typed wire，并序列化 receipt。

**文件：**

- Modify：`app/lattice_live.py:1216-1666`。
- Modify：`crates/lattice-adapter/src/lib.rs`，增加 typed lifecycle observation/classification wire；不得复制 NT 事实。
- Modify：`crates/lattice-py/src/lib.rs`，暴露 typed batch/event interface。
- Test：`tests/test_canonical_entrypoint.py`、新增项目 Rust integration tests。

**RED：**

- 断言 Python 不再通过独立 `entry_filled_qty` 作为唯一 flat 判据。
- 注入 partial entry 的 Canceled/Expired 两种 native event，验证 classifier 使用实际 NT filled quantity。
- 注入 late fill/late cancel，验证顺序和终态 fail-closed。

**GREEN：**

- 每个事实只从 NT Cache/Portfolio readback 获取。
- Rust classifier 接收 typed observed fields，输出 `FILLED_AND_FLAT`、`NO_FILL_TERMINAL`、`PARTIAL_FILL_FLAT`、`FAIL_CLOSED_UNFLAT`。
- receipt 同时保留 raw NT events 和 classifier result，但不生成第二份事实状态。

### P1.3 唯一 Admission 入口

**当前缺口：** `app/lattice_live.py:623-630` 的 minimal callback 直接构造 admission dict，没有经过 RuntimeUniverse。

**目标：** 全部模式统一调用 `lattice_py.runtime_universe_admission`；research mode 也不能伪造 admission。

**文件：**

- Modify：`app/lattice_live.py:623-635`。
- Modify：`crates/lattice-runtime/src/lib.rs:83-98`，扩展为唯一 admission function。
- Modify：`crates/lattice-py/src/lib.rs:23-35`。
- Test：`crates/lattice-runtime/tests/runtime_universe_admission.rs`、`tests/test_canonical_entrypoint.py`。

**RED：**

- minimal callback 使用空/duplicate/unknown/foreign state，必须得到 Rust admission error，不能继续 LiveNode。
- 静态 guard 禁止 `admission = {"admitted": True...}` 形式的旁路。

**GREEN：**

- 所有 canonical/research/local modes 都有相同 admission call。
- receipt 暴露 `admission_owner=lattice-runtime::RuntimeUniverse` 和 `admission_caller`。

### P1 通过条件

- `rg 'LiveRiskEngineConfig\(bypass=True\)' app crates` 在 canonical path 无结果。
- 不存在 Python lifecycle 事实的第二权威来源。
- 所有模式都经过唯一 Rust Admission。
- 完整 local suite、Rust tests、compileall、项目 crate fmt/clippy 通过。
- 生成 `P1-current-head-safety-owner-boundary` receipt，`testnet=NOT_RUN`。

---

## P2：NT market-data 和 Cache 完整性

### P2.1 QuoteTick/TradeTick/OrderBook callback evidence

**当前缺口：** 当前 full path 证明 QuoteTick，但没有 TradeTick/OrderBook callback counters。

**文件：**

- Modify：`app/lattice_live.py:637-775`，扩展同一个 `CallbackObservationStrategy`。
- Test：`tests/test_canonical_entrypoint.py`。
- Native reference：`vendor/nautilus-trader/crates/model/src/data/quote.rs:51`、`trade.rs:44`、`orderbook/book.rs:59`。

**RED：**

- receipt acceptance 要求每个配置 instrument 都有 `quote_updates>0`、`trade_updates>0`、`orderbook_updates>0`，初始必失败。
- 加入时间戳/序列单调性和 callback error count。

**GREEN：**

- Strategy callback 分别记录 QuoteTick、TradeTick、OrderBook/OrderBookDeltas。
- 不将 subscription ack 计为 callback。
- receipt 字段：`quote_updates_by_instrument`、`trade_updates_by_instrument`、`orderbook_updates_by_instrument`、`source_seq_monotonic`、`callback_error_count`。

**验证：**

```bash
.venv-nt-wheel/bin/python app/lattice_live.py --run-data-only --config config/testnet.json
```

保持 `trading_enabled=false`，只读 Testnet receipt；local mock callback 先通过，再运行一次 bounded Testnet read-only。

### P2.2 CacheDatabase load/save runtime

**当前缺口：** `app/lattice_live.py:790-857` 只证明 factory wiring。

**文件：**

- Modify：现有 `run_cache_database_research` 和 `run_data_only` 的 builder path。
- Native owner：`vendor/nautilus-trader/crates/common/src/cache/database.rs:62-104`。
- Test：新增项目级 cache adapter integration test，放在 `tests/` 或现有 Rust adapter tests，不修改 vendor。

**RED：**

- 用 isolated cache database adapter 预写一个 typed state，启动 canonical node，要求 receipt 读回该 state；当前应失败或标记 `runtime_exercised=false`。
- 验证 flush/save failure 会 fail-closed，不吞错误。

**GREEN：**

- 现有 `with_cache_database_factory` path 真实创建 adapter。
- 运行 load -> native cache -> state mutation -> flush/save -> fresh second node load。
- receipt 字段：`cache_factory_created`、`cache_loaded`、`cache_saved`、`cache_roundtrip_equal`、`cache_error`。

### P2 通过条件

- Quote/Trade/Book callback 计数均为真实 callback。
- Cache roundtrip receipt 为 `PASS_LOCAL_CURRENT_REVISION`，data-only Testnet 保持 zero orders。
- 不将任何 local cache receipt 升级为 order/Testnet lifecycle evidence。

---

## P3：Exchange-rule Admission 和 RuntimeUniverse control plane

### P3.1 Fresh Binance venue rule snapshot

**当前缺口：** 当前 admission 只校验 JSON shape；没有 `exchangeInfo`、LOT_SIZE、MIN_NOTIONAL、step、precision、leverage/max-notional。

**Owner：** Rust `lattice-runtime` admission；NT Binance adapter/ExecutionClient 提供 fresh venue data；Python 不计算规则。

**文件：**

- Modify：`crates/lattice-runtime/src/lib.rs`，增加 `VenueRuleSnapshot`、`AdmissionRequest`、`AdmissionDecision`。
- Modify：`crates/lattice-adapter/src/lib.rs`，只做 NT/Binance typed metadata conversion。
- Modify：`crates/lattice-py/src/lib.rs`，暴露 typed admission result。
- Modify：`app/lattice_live.py:426-486,1207-1210`，在 LiveNode 构建和 submit 前调用。
- Test：`crates/lattice-runtime/tests/runtime_universe_admission.rs`、`tests/test_canonical_entrypoint.py`。

**RED：**

覆盖：

- 缺失 symbol metadata。
- 非 TRADING 状态。
- `stepSize`/`minQty` 无效。
- MIN_NOTIONAL 不足。
- project floor 10 USDT 不足。
- quantity off-step。
- maxNotional/leverage bracket 缺失或矛盾。
- pre-submit price drift 导致 notional/cap 不满足。

所有 case 必须 `ADMISSION_DENIED`、`orders_submitted=0`、不可静默缩小 universe。

**GREEN：**

- 使用 fresh snapshot，不以旧 cache/public historical receipt 授权。
- Decimal quantity canonicalization；禁止 `str(float)`。
- admission receipt 保存 venue min/max notional、step、quantity precision、price precision、leverage/max cap、project floor 和最终 quantity。
- startup admission + submit-before-check 双重门禁。

### P3.2 RuntimeUniverse hot add/remove

**当前缺口：** `crates/lattice-runtime/src/lib.rs:29-45` 只有 add/drain，没有完整 remove/reconcile/control plane。

**RED：**

- duplicate add 拒绝。
- unknown remove 拒绝。
- active instrument 有 owned order/nonzero position 时 remove 拒绝。
- multi-change transaction 任一失败时全部 rollback。

**GREEN：**

- Rust owner 实现 `add -> active -> begin_drain -> reconcile -> remove`。
- NT callback/Cache/Portfolio 提供 owned order/position 状态。
- receipt 记录 exact operations、per-symbol state、final active symbols、rollback、control errors。

### P3.3 活动/暂停/kill switch

- 在 RuntimeUniverse 增加 `Active/Paused/Draining` typed permission。
- normal maker 在 Paused/Draining 时禁止；reduce-only de-risking 继续按明确例外处理。
- 现有 canonical runner 增加 control mode/MessageBus command，不创建第二 runner。
- receipt 记录 pause command、ack、effective timestamp、open order action、final readback。

### P3 通过条件

- Admission 缺失规则时 fail-closed。
- 所有正常 entry 在 startup 和 submit 前均有 fresh rule proof。
- hot add/remove local receipt PASS。
- pause/active/draining local receipt PASS。
- Testnet order gate 仍关闭，直到 P8 完成。

---

## P4：Native capability recovery

### P4.1 GLFT

**当前：** MMRS source 有 `GLFTStrategy`，但 Lattice 无 adapter/PyO3/canonical caller。

**整改：**

- `crates/lattice-adapter/src/lib.rs` 增加 `vendor_glft`，只调用 MMRS `GLFTStrategy`。
- `crates/lattice-py/src/lib.rs` 暴露 typed GLFT fields。
- `app/lattice_live.py` 增加现有 entrypoint 的 `--run-glft-research` mode，或并入既有 quote research selector，不创建新 runner。
- default A&S 保持不变；GLFT 明确 `RESEARCH_ONLY/default-off`。
- 通过 native local quote receipt 后，才能用于 P5 named quote-chain mode；不能直接改变 Testnet default quote。

### P4.2 microprice

**当前：** pinned MMRS revision 没有 native microprice API。

**整改顺序：**

1. 重新审计 pinned source 和允许的 upstream revision/provenance。
2. 若存在 approved native source/API，更新 pinned vendor revision、SOURCE-MANIFEST、license/provenance，再由 Rust adapter/PyO3 接入。
3. 若不存在，正式 receipt 为 `BLOCKED_NATIVE_SOURCE_API`，不创建 midpoint alias、不写 Python/Rust 自研 microprice。
4. 在 microprice blocked 时，P5 报价链不能宣称完整通过。

### P4.3 RiskLimits

- Rust adapter 调用 `market_maker_rs::risk::RiskLimits::check_order`。
- PyO3 暴露 typed `allowed/reason/projected_position/projected_notional`。
- canonical local permission mode 经过 RuntimeUniverse/admission。
- 负/超限/无效输入必须 deny，不能 retry。

### P4.4 MMRS risk owners

将已有 CircuitBreaker、DrawdownTracker、PortfolioRiskCalculator、CorrelationMatrix、MultiUnderlyingManager、VPIN 包装成一个 Rust-owned `RiskPermissionSnapshot`，Python 不组合公式。

输出至少：

- `normal_maker_allowed`
- `reduce_only_derisk_allowed`
- `risk_limits_allowed`
- `circuit_breaker_state`
- `drawdown_state`
- `portfolio_variance/volatility/var`
- `correlation/concentration`
- `multi_underlying_budget`
- `vpin/toxicity`
- `deny_reason`
- `native_owner_revision`

P4 通过条件：native API exposure、typed wire、canonical local caller、default-off safety 四层均有单独证据。

---

## P5：Canonical quote path

### 目标链路

```text
NT QuoteTick/TradeTick/OrderBook
  -> native signal snapshot
  -> A&S default or explicit GLFT research mode
  -> OBI/OFI offsets
  -> AdaptiveSpread
  -> inventory/portfolio permission
  -> price/quantity precision admission
  -> post-only maker quote
```

### 实施

- Owner：MMRS native quote APIs；Rust adapter 只做 typed composition/wire。
- Caller：现有 `BoundedOrderLifecycleStrategy.on_quote` 或统一 canonical quote callback。
- 修改：`crates/lattice-adapter/src/lib.rs`、`crates/lattice-py/src/lib.rs`、`app/lattice_live.py:722-739,1379-1424`。
- Python 不计算 quote price，只传入 typed market snapshot 和 inventory/permission。
- A&S 保持 default；GLFT 仅 explicit named mode。
- OBI/OFI/AdaptiveSpread 首先保持 shadow fields；只有 local parity + deterministic vectors 通过后才可在 named quote-chain mode 产生 quote fields。

### RED

- 组合 caller 缺失时 receipt 应为 `BLOCKED_QUOTE_CHAIN_CALLER`。
- directional vectors：positive/negative OBI、positive/negative OFI、volatility、inventory long/short。
- 断言至少一个 executable field 改变：reservation center、spread、side、permission 或 admission；仅内部 signal value 改变而 quote 不变，标为 non-identifiable。
- maker semantics、tick quantization、bid<ask、price/quantity source 分离。

### GREEN

- batch/native API 返回 `QuotePlan`：bid/ask、size、center、spread、native owners、signal snapshot、permission、`default_quote_impact`。
- local deterministic quote chain receipt：`orders_submitted=0`、`execution_client=false`、`testnet=NOT_RUN`。
- real canonical read-only callback receipt 证明 QuoteTick/TradeTick/Book data reaches the same caller。

### P5 通过条件

- A&S/GLFT owner、OBI、OFI、AdaptiveSpread caller wiring 可追踪到同一个 native quote plan。
- no duplicate Python quote math。
- local vectors、precision、maker semantics 全部通过。
- microprice 若仍 blocked，quote chain 明确为 BLOCKED，不允许交付签字。

---

## P6：Canonical risk chain、阈值和功能整改

### 目标链路

```text
RiskLimits
 -> CircuitBreaker
 -> DrawdownTracker
 -> PortfolioRiskCalculator
 -> CorrelationMatrix
 -> MultiUnderlyingManager
 -> VPIN
 -> RuntimeUniverse/venue Admission
 -> normal maker permission
```

### 实施

- 统一 Rust owner：`crates/lattice-runtime/src/lib.rs` 或 `crates/lattice-adapter/src/lib.rs` 的 permission boundary；不在 Python 复制。
- `app/lattice_live.py` 只提交 typed request、接收 permission、序列化 receipt。
- NT RiskEngine 负责最后的 order submit rate/notional/position checks。
- 风控顺序固定，任何中间结果缺失 fail-closed。
- reduce-only flatten 作为独立 exception，不恢复 normal maker permission。

### 功能项对应

1. 异常监测：连接状态、order submit/accept/fill/cancel/reject/denied、TradeTick/Book callback、duplicate command、per-symbol counters。
2. 阈值管理：配置来源、阈值版本、trigger timestamp、warning/deny action、reset authorization。
3. 错误防范：NT `OrderRejected/OrderDenied` typed mapping，provider code/message，no blind retry。
4. 应急处置：现有 runner control plane + MessageBus pause，owner-scoped cancel/flatten，禁止泛化 account-wide cancel。
5. 日志：每次 permission decision、order request、native event、remote readback 有 lifecycle ID/owner token。

### RED/GREEN

- 本地 circuit breaker trigger 后 normal maker deny、reduce-only allow、reset restore。
- risk limit/portfolio budget/VPIN/Admission 任一 deny 时不提交 order。
- duplicate pause/flatten command 只执行一次；第二次 fail-closed。
- rate limit 超限产生 native denial。

### P6 通过条件

- 3 项技术栈全部通过：Rust core/Python wire、single state source、single Admission。
- 6 项功能全部通过 local/Paper boundary。
- 形成 `P6-risk-functional-current-head` receipt，Testnet order gate 仍关闭。

---

## P7：Native SIM attribution convergence

### 当前阻塞

当前 P8 只暴露 `markout_1s`、spread capture、adverse selection；缺少 fees、maker/flatten execution deviation、realized net、paired horizons 和 NT event source -> SIM caller。

### 处理顺序

1. 审计 pinned SIM `metrics-engine` source/API 和 provenance。
2. 若 native API 已存在：只补 Rust adapter/PyO3 typed wire；不在 Python 重算。
3. 若 API 不存在：寻找 approved pinned upstream revision；若仍不存在，保持 `BLOCKED_NATIVE_ATTRIBUTION_FIELDS`，不得用 Lattice 公式填充。
4. 实现同一 canonical callback 的 typed batch wire：
   - NT quote placement
   - NT order submitted/accepted
   - NT fill
   - NT cancel/reject
   - NT position opened/closed
   - entry reference mid
   - horizon mids
   - entry/flatten execution prices
   - fees from native execution/account event
5. Rust adapter 只转换/校验字段，SIM metrics-engine 负责 attribution semantics。
6. Python 只调用 batch API 和序列化 receipt。

### RED

- P8 receipt 必须首先明确缺失字段列表和 `nt_event_source_to_sim_caller_wired=false`。
- 用 synthetic typed NT event fixture 检验每个字段必须来自 event/native owner，缺字段不能默认为 0。
- 检验 horizons 1s/5s/30s/5m 不能由常数或单一 scalar 伪造。

### GREEN

- local synthetic NT event -> PyO3 -> Rust adapter -> SIM receipt。
- Paper/Shadow real-market-data zero-order run，`execution_client=false`、`orders_submitted=0`。
- 任何字段缺失仍为 partial/blocked，不得升级完整 P8。

### P7 通过条件

- 若 native SIM 没有 required fields，P7 只能成为明确 external/native blocker，不能进入 profitability calibration。
- 完整 attribution receipt 至少含：fees、maker deviation、flatten deviation、markout by horizon、adverse selection、spread capture、realized net、valid sample count、event source provenance。

---

## P8：Local deterministic + Paper/Shadow

### P8.1 Local deterministic lifecycle matrix

使用现有 `app/lattice_live.py::run_mock_lifecycle_observation` 和 classifier，不新建 runner。

必须通过：

- `FULL_FILL -> flatten actual qty -> flat`
- `NO_FILL -> cancel/expire -> no flatten -> flat`
- `PARTIAL_FILL -> terminalize actual qty -> reduce-only flatten actual qty -> flat`
- entry rejection -> no retry/no flatten
- flatten rejection -> fail-closed/no blind retry
- late fill after cancel -> fail-closed/reconcile
- duplicate flatten -> exactly one request

Receipt：`testnet=NOT_RUN`、`orders_submitted=0`、current `code_revision`。

### P8.2 Paper/Shadow soak

- 真实 Testnet market data 或 approved Paper feed。
- `trading_enabled=false`、`execution_client=false`、zero orders。
- restart、bounded shutdown、RSS、callback latency、per-symbol state、reconciliation、risk permission、SIM attribution。
- attribution 只有 native fields 才可记录；缺失字段保持 blocked。

P8 通过条件：local matrix、Paper/Shadow zero-order soak、risk/quote/attribution receipts 全部当前 HEAD 通过。

---

## P9：Fresh bounded Testnet lifecycle

只有 P1-P8 全部通过且订单授权明确后执行。

### 每轮固定流程

1. 捕获 `exercised_code_revision`。
2. 读取并验证项目 `config/testnet.json`，不读取外部 credential path。
3. fresh signed preflight：TESTNET identity、HEDGE/NETTING、open orders=0、positions=0、account permissions、exchange rules、RuntimeUniverse、risk permission。
4. 独立 owner/lifecycle ID/lease。
5. bounded entry：post-only maker-only，project floor 10 USDT，fresh quantity/price precision。
6. 观察实际 venue result，不设 full/no-fill 预期。
7. 若成交：等待 NT position/Cache/Portfolio 事实，reduce-only flatten 实际成交量，等待 terminal callback。
8. 独立 native readback：orders/positions/fills/external discrepancies/mode。
9. 自动恢复 `trading_enabled=false`，移除临时 lifecycle block，重新 quarantine。
10. 保存 raw log + structured receipt，退出码原样保留。

### Testnet receipt 必须包含

- lifecycle ID、owner token、symbols、quantities。
- admission snapshot/venue filters。
- order contract。
- per-symbol observed state。
- actual `orders_submitted`，只由 submit callbacks 计数。
- fills/cancels/rejects/denials 分开计数。
- entry/flatten prices、quantities、fees。
- markout by horizon、maker deviation、flatten deviation、realized net；若 native owner/API 缺失则明确 missing/block。
- autonomous shutdown、exit code、stderr errors。
- independent readback。
- current code revision and evidence boundary。

### Testnet 通过条件

- `orders_submitted > 0`。
- 至少一次真实成交。
- entry maker-only 语义真实成立。
- flatten 使用 explicit reduce-only exception，实际 quantity 正确。
- runner 自主 exit 0，无 lifecycle stderr error。
- independent remote readback orders=0、positions=0。
- native attribution required fields 可用并实际填充；否则 Testnet lifecycle 可以单独通过，但整体交付仍不通过。
- 失败/partial/no-fill 不升级 PASS。

---

## P10：Release 和 Production 分离门禁

### Release baseline

- 当前 source、Cargo.lock、pinned submodule revisions、source manifest、receipt manifest、hash manifest。
- 排除 credentials、target、runtime lock/cache、vendor build artifacts。
- 项目 crate fmt/clippy/pytest/compileall/receipt validation 全部通过。
- final code commit 后再生成最终 evidence metadata；receipt 同时保存 exercised revision 和 final metadata revision。
- clean worktree、local HEAD/remote HEAD 一致后才能称 release baseline。

### Production 单独门禁

即使 Testnet 通过，也必须单独验证：

- `config/production.json` 唯一来源，独立 endpoint/credentials/account namespace。
- production service unit、kill switch、watchdog、runtime state、rollback。
- IAM/egress/least privilege。
- read-only canary。
- alerting、metrics、incident/recovery。
- production order authorization 单独批准。

Production 在这些证据齐全前保持 `NOT_READY`。

---

## 四、整改后的交付签字矩阵

### 32 项接线

签字前必须由程序化矩阵计算：

- `WIRED=32`
- `SELF_IMPLEMENTED=0`
- `MISSING=0`
- `VIOLATION=0`

以下能力若 native source/API 最终不存在，不能把 `MISSING` 改成 PASS，必须保留 `BLOCKED_NATIVE_SOURCE/API` 并停止交付签字：

- microprice
- required SIM fees/deviation/realized-net fields
- 任何不存在的 book-snapshot OFI native owner

### 6 项功能

- 6/6 PASS。
- 每项有 current-head source lines、canonical caller lines、runner output、exit code。

### 3 项技术栈

- Rust/PyO3 owner，Python wire only。
- NT Cache/Portfolio/order events 是唯一事实来源。
- Admission 只有一个 Rust入口，所有 mode 均经过。

### 3 条链路

- Quote：native quote plan 真实被 canonical callback 调用。
- Risk：完整 permission chain 真实决定 maker permission/admission。
- Attribution：真实 NT event 到 SIM native metrics，字段完整或明确 native blocker。

### Testnet

- fresh signed preflight。
- `orders_submitted > 0`。
- real fill。
- actual-quantity reduce-only flatten。
- independent remote zero state。
- current-head receipt。
- markout/realized net 只填 native 实际字段。

---

## 五、推荐执行顺序

1. P0 当前 HEAD receipt/matrix rebinding。
2. P1 RiskEngine bypass、Python duplicate state、Admission bypass。
3. P2 Trade/Book callback 和 Cache roundtrip。
4. P3 exchange-rule admission、10 USDT floor、hot add/remove、pause。
5. P4 GLFT/RiskLimits native wire；microprice source audit保持硬门禁。
6. P5 quote chain local canonical mode。
7. P6 risk chain、功能监测、emergency control。
8. P7 SIM attribution native fields/caller。
9. P8 local deterministic matrix + Paper/Shadow soak。
10. P9 一轮 fresh bounded Testnet lifecycle。
11. P10 release baseline 和独立 Production review。

不得跳过 P1/P3/P7，不得用已有 Testnet receipt 替代当前 HEAD 重新运行，也不得在 microprice/SIM native fields 缺失时创建自研替代 owner。

## 六、每个阶段的固定完成模板

```text
phase:
capability:
native_framework:
source_revision:
canonical_owner:
canonical_caller:
red_test:
green_test:
full_gates:
receipt:
exercised_code_revision:
runner_exit_code:
orders_submitted:
execution_client:
evidence_boundary:
remaining_blockers:
next_phase:
worktree_clean:
```

阶段只有在上述字段全部有真实值、receipt 与当前 HEAD 匹配、工作区 clean 后才能标记完成。