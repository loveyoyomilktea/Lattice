# Project Lattice Post-Testnet Development Plan

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** 将本次 Testnet `PARTIAL_COHORT_OBSERVATION_ONLY` 转化为可重复、低请求、证据完整的生命周期门禁，同时继续保持默认 A&S/报价不变、生产 fail-closed。

**Architecture:** NT rc4 继续负责 Data/Execution/LiveNode、连接与 reconciliation；`lattice-core`/PyO3 继续负责 A&S、fair-value、spread、库存、费用、组合风险和订单语义。所有 Binance REST 请求经过共享 safety guard；每个 Testnet phase 只有一个 preflight owner、显式 request budget 和独立终态 readback。

**Tech Stack:** Python 3.12、NautilusTrader 2.0.0rc4、Rust/PyO3、pytest、cargo test/fmt/clippy、Binance Futures TESTNET。

---

## 当前已验证状态

- 本地 Python：125 passed；Rust workspace、fmt、clippy 均 PASS。
- REST safety：single preflight、request budget、418/429 circuit breaker、operator-clearance startup gate 已有本地覆盖。
- Testnet read-only preflight：PASS。
- 最近一轮综合 Testnet：
  - BTCUSDT：maker entry -> reduce-only taker flatten -> flat。
  - ETHUSDT：maker entry -> reduce-only taker flatten -> flat。
  - SOLUSDT：no-fill -> timeout/cancel。
  - trading reconnect：1/1 成功，且发生在 active BTC position 存在期间。
  - runner exit code=0，自然 shutdown。
  - runner cleanup 和独立 remote readback：orders=0、positions=0。
  - 分类：`PARTIAL_COHORT_OBSERVATION_ONLY`，不是完整 PASS。
- 当前 quarantine：恢复为 `manual_blocked=true`。
- 生产：`NOT_READY`。

关键证据：
- `evidence/TESTNET-COMPREHENSIVE-BOUNDED-2026-09-16.json`
- `evidence/TESTNET-COMPREHENSIVE-BOUNDED-2026-09-16.log`
- `evidence/TESTNET-COMPREHENSIVE-INDEPENDENT-READBACK-2026-09-16.json`
- `evidence/binance-rest-cooldown.json`

---

## 阶段 1：修复 Testnet runner 的 REST callback 设计

### Task 1.1：为 callback REST readback 建立 RED 回归

**Objective:** 证明 `on_order_accepted()` 不应在订单 callback 内同步执行 signed REST readback。

**Files:**
- Test: `tests/test_nt_rc4_formal_testnet_multisymbol.py`
- Modify: `scripts/nt_rc4_formal_testnet_multisymbol.py`

**步骤：**
1. 写测试：模拟 order accepted，断言 callback 不直接调用 `remote_state_readback()`。
2. 运行：
   `.venv-nt-rc4/bin/python -m pytest -q tests/test_nt_rc4_formal_testnet_multisymbol.py`
3. 预期 RED：当前 callback 会执行 remote readback。
4. 不改变默认报价或订单语义。

### Task 1.2：将 callback readback 移出高频/订单事件路径

**Objective:** 删除 callback 内的同步 REST readback；保留 phase 级 bounded readback 和独立终态 readback。

**建议实现：**
- `on_order_accepted()` 只记录本地事件和订单状态。
- 不在 callback 调用 `load_credentials()`、`remote_state_readback()` 或其他 REST 函数。
- phase 结束后由 orchestrator/receipt wrapper 执行一次独立 readback。
- 将 `remote_readbacks` 字段改为本地事件计数或明确标记为 deprecated，避免误把 callback snapshot 当成终态证据。

**验证：**
- 定向测试 GREEN。
- 新增断言：整个 runner phase 的独立 REST readback 次数符合预算，不随订单 callback 数量线性增长。
- Python 全量、compileall、Rust quality gates 全部通过。

### Task 1.3：审计 request budget 的实际消费

**Objective:** Receipt 中记录 configured budget、实际使用请求数、预算剩余和请求类别。

**Files:**
- Modify: `scripts/binance_rest_safety.py`
- Modify: `scripts/nt_rc4_formal_testnet_multisymbol.py`
- Test: `tests/test_binance_rest_safety.py`

**Acceptance criteria:**
- 每个 request 在触网前计数。
- 预算耗尽前不产生网络调用。
- 418/429 后任何类别请求都在 HTTP client 前被阻断。
- receipt 不包含密钥或签名。

---

## 阶段 2：完善 mixed-cohort 证据与生命周期分类

### Task 2.1：为每个 symbol 固化 observed state contract

**Objective:** 明确区分 configured controls 与 venue observed states。

**Files:**
- Modify: `scripts/nt_rc4_formal_testnet_multisymbol.py`
- Test: `tests/test_nt_rc4_formal_testnet_multisymbol.py`

**必须记录：**
- entry：filled maker / no-fill / rejected / timeout-canceled。
- actual filled quantity。
- flatten：reduce-only、成交数量、liquidity side。
- terminal：flat / canceled / residual。
- reconnect mode 和 active position presence。
- `fixture_conformance`。

**规则：**
- SOL no-fill 只能作为 no-fill observation，不能补成 attribution sample。
- 2 个 round trips / 3 个 configured symbols 必须保持 `PARTIAL_COHORT_OBSERVATION_ONLY`。
- clean cleanup 不得升级失败或不完整 cohort 为 PASS。

### Task 2.2：增加 partial-fill/terminal finalization 的 Testnet-compatible local regression

**Objective:** 确保部分 entry 在 canceled/expired 后按 actual filled quantity finalize，再等待 tracker flat。

**Files:**
- Test: `tests/test_nt_rc4_formal_testnet_multisymbol.py`
- Native tests: `crates/lattice-lifecycle/tests/`
- PyO3 binding: `crates/lattice-py/`（仅在测试要求时修改）

**验证：**
- target quantity > actual fill quantity。
- entry terminal event 后 tracker 先 finalize actual quantity，再确认 flatten terminal。
- 不允许 overflatten。

---

## 阶段 3：本地稳定性与恢复门禁

### Task 3.1：延长 deterministic Paper/Shadow soak

**Objective:** 在不触碰 Binance 的情况下验证长时间 quote、生命周期、restart、reconciliation 和内存/延迟。

**Files / scripts:**
- `scripts/local_paper_soak.py`
- `scripts/local_paper_supervisor.py`
- `scripts/local_restart_reconciliation_gate.py`
- `tests/`

**Acceptance criteria：**
- 明确 iterations、cases、RSS、吞吐、quote latency、reconnect/restart 次数。
- `orders_submitted=0`、`venue_connected=false`。
- 只生成 `PASS_LOCAL_*_RECEIPT_ONLY`，不得升级为 Testnet 或生产证据。

### Task 3.2：动态 universe 与组合风险 receipt

**Objective:** 区分代码支持 dynamic universe、启动时重载、运行中 hot add/remove 三种能力。

**验证顺序：**
1. runtime add/remove 与每标的独立状态。
2. active order/position 时禁止直接 removal。
3. drain -> terminal reconciliation -> remove。
4. projected gross/net/pending risk 在 universe 变化时 fail-closed。
5. native NT receipt-only callback path；无 ExecutionClient、零订单。

**不得声称：** venue-side hot update 或生产 universe 已完成。

---

## 阶段 4：下一轮 Testnet 综合验证（需新的明确授权）

只有阶段 1-3 的本地门禁通过后，才允许重新清除 quarantine。

### Task 4.1：执行一次综合 phase，不拆分微型实验

**固定要求：**
- 新鲜 signed read-only preflight。
- 单一 preflight owner。
- 显式 request budget。
- mutable fixture symbols；不将 fixture 数量当作最终 universe。
- 正常 entry 仍为 post-only maker-only、non-reduce-only。
- flatten 仍为明确 reduce-only taker exception。
- bounded entry timeout、actual-quantity flatten、trading reconnect。
- runner natural shutdown。
- 独立 remote readback：open orders=0、nonzero positions=0。
- 任意 418/429、预算耗尽、残留订单/仓位、异常退出：立即 quarantine，禁止重试。

### Task 4.2：重复性与 cohort 规则

- 不为了“强行填满”3/3 cohort 而重复 order-enabled 请求。
- 若出现 no-fill、partial、rejection 或 venue divergence，保留原始 receipt 并按 observed state 分类。
- 只有有效样本数、horizon、instrument、reconnect mode 完整且独立统计时，才可进入 attribution observation cohort。
- 所有小样本保持 observation/research；不得修改 A&S、GLFT、OBI、OFI、queue 或 spread 默认参数。

---

## 阶段 5：策略与归因研究（与生命周期门禁分离）

### Task 5.1：冻结 baseline/candidate 输入

**Objective:** 仅在系统完整且生命周期稳定后，建立 fee-adjusted attribution。

**必须独立保存：**
- entry reference mid
- horizon reference mid
- maker execution deviation
- flatten execution deviation
- maker fee / flatten fee
- adverse-selection markout
- flatten cost
- realized net

**分层：** instrument、horizon、volatility/spread regime、inventory regime、direction、reconnect mode。

### Task 5.2：保持默认行为不变

- candidate 默认关闭。
- 仅当有足够分层样本、同一 event stream、无 pending 配对、明确 execution-quality 改善时才讨论 promotion。
- 零库存下不可识别的 baseline/candidate 必须标记 `NOT_IDENTIFIABLE_ZERO_INVENTORY`。
- 本轮 Testnet 的 fee-negative 两笔 observation 不作为参数调优依据。

---

## 阶段 6：生产前运营与发布门禁

按顺序补齐：

1. Testnet provider/IP safety recovery receipt。
2. 长时间 Paper/Shadow soak、supervisor/restart、内存和延迟。
3. runtime universe 与组合风险。
4. stratified economics cohort。
5. account/API key/IP/network isolation。
6. kill switch、watchdog、monitoring、rollback、release artifact。
7. restricted production canary（另行明确授权）。

任何阶段失败都保持 fail-closed，不以 cleanup success 替代正常生命周期 PASS。

---

## 总体验收标准

只有同时满足以下条件，才可离开 `NOT_READY`：

- 本地 native/strategy/lifecycle/reconciliation 全部 PASS。
- Testnet order lifecycle 在明确 cohort 规则下重复验证。
- dynamic universe 与组合风险有实际对应证据。
- 长时间稳定性、restart、backpressure、latency 有 receipt。
- attribution 样本足够且费用、执行偏离、A&S、flatten cost 分开。
- account isolation、kill switch、rollback、canary 全部有证据。
- 没有任何 partial 或小样本结果被升级为 production PASS。

**当前下一步：** 先执行阶段 1.1-1.3 的本地 TDD 修复和 request-budget 审计；在这些完成前不再发起新的 order-enabled Testnet 请求。
