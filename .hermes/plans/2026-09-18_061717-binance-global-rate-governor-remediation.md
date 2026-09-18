# Binance REST 全局限频与 Readback 安全整改计划

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** 消除 Project Lattice 因重复 readback、并发 runner 或进程级预算失控而触发 Binance 418/429 的结构性风险，在恢复 Testnet 前建立可验证的主机级请求治理和单一生命周期清理责任。

**Architecture:** 将 Binance REST 请求治理提升为主机/IP 级共享组件：所有进程通过同一持久化 ledger 和文件锁申请按 endpoint weight 计费的请求令牌。readback 使用短窗口 single-flight/coalescing，生命周期只允许一个 cleanup owner；任何 418/429 立即持久化全局 quarantine，所有进程在网络调用前 fail-closed。恢复流程与订单流程分离，必须经过新的本地并发门禁和一次受控 Testnet receipt。

**Tech Stack:** Python 3.12、`fcntl`、原子 JSON/lock 文件、pytest、NautilusTrader rc4、Binance Futures TESTNET。

---

## 不可妥协的验收规则

1. 在整改完成前，`evidence/binance-rest-cooldown.json` 保持 `manual_blocked=true`，禁止新的订单阶段和重复 recovery probe。
2. 生产级不是“418 后能清理”，而是：正常请求路径不会因 Lattice 自身重复/并发 readback 形成请求风暴；外部 418/429 仍必须全局 fail-closed。
3. 任何测试不得使用生产 endpoint、生产账户或真实生产凭证。
4. 本轮测试 universe 只使用显式 fixture；不得把 BTC/ETH/SOL 解释为最终 universe。
5. 未完成真实 Testnet 的全局限频/并发验证前，生产状态固定为 `NOT_READY`。
6. 所有失败、partial、timeout、未知远端状态都不得升级为 PASS。

## 根因基线（已确认）

- `scripts/nt_rc4_formal_testnet_multisymbol.py:502-543` 的 preflight 固定执行 account、openOrders、positionRisk、position mode、exchangeInfo。
- `scripts/nt_rc4_formal_testnet_multisymbol.py:546-553` 的 cleanup 固定执行 openOrders、可能的 DELETE、再次 openOrders、positionRisk。
- 当前 runner 结束后还可能由外部 supervisor/独立脚本再次 cleanup，造成职责重复。
- `scripts/binance_rest_safety.py` 的 `RequestBudget` 是 Python 进程内对象；多个进程各自拥有预算，但共享 Binance IP。
- 当前 0.5 秒间隔只提供简单串行节流，不是按 Binance endpoint weight 的主机级预算。
- 已有 `L125` 证据显示 418 在内部 preflight 的 `openOrders` 触发，且当时没有启动 LiveNode、没有下单。

---

## Task 1：建立失败可复现的并发请求治理测试（TDD RED）

**Objective:** 用确定性 fake transport 证明多个进程/runner 各自拥有本地预算会突破共享 IP 预算，并证明重复 readback 会产生多余调用。

**Files:**
- Create: `tests/test_binance_global_governor.py`
- Modify only if needed: `scripts/binance_rest_safety.py`

**Steps:**
1. 使用临时 state/ledger 文件和 fake `urlopen`，构造两个独立 governor 实例，模拟两个进程各申请请求。
2. 写失败测试：共享窗口的累计 weight 超限时，第二个实例必须在网络调用前被拒绝。
3. 写失败测试：同一 resource/key 的并发 `openOrders` readback 必须合并为一次实际 transport 调用。
4. 写失败测试：任一实例收到 418/429 后，另一个实例的下一次请求必须在网络调用前被拒绝。
5. 运行：`./.venv-nt-rc4/bin/python -m pytest -q tests/test_binance_global_governor.py`。
6. 预期：新测试在实现前失败；不得用修改断言或放宽预算使其假绿。

---

## Task 2：实现主机级持久化请求 ledger

**Objective:** 将预算从进程级计数改为跨进程共享、原子更新、按 endpoint weight 计费的 governor。

**Files:**
- Modify: `scripts/binance_rest_safety.py`
- Test: `tests/test_binance_global_governor.py`
- Modify: `tests/test_binance_rest_safety.py`

**Design requirements:**
- 使用独立持久化 ledger，例如 `evidence/binance-rest-governor.json`，并配套 `.lock`。
- ledger 至少记录：window 起止、累计 weight、每 endpoint/category 计数、最后请求时间、quarantine 状态、版本号。
- 所有读改写在同一 `fcntl.flock(LOCK_EX)` 临界区完成，并采用临时文件 + `replace()` 原子提交。
- 预算必须由统一配置显式传入；不得让每个进程自行恢复一份独立预算。
- 保留 `RequestBudget` API 兼容层时，兼容层必须委托共享 governor，不能本地绕过。
- 418/429 仍然不重试；读取 `Retry-After/retryAfter`，并持久化 quarantine。
- ledger 损坏、权限错误、时钟异常时 fail-closed，不得默认为可请求。

**Verification:**
- 定向 governor/safety 测试全部通过。
- 多进程 stress：至少 8 个 worker、每个 worker 尝试 20 次，fake transport 统计实际调用；总 weight 不得超过共享上限。
- 每个被拒绝请求必须证明 transport 未被调用。

---

## Task 3：实现 readback single-flight 与短窗口缓存

**Objective:** 防止相同生命周期内重复读取相同远端状态。

**Files:**
- Modify: `scripts/binance_rest_safety.py` 或新增 `scripts/binance_readback_coordinator.py`
- Modify: `scripts/nt_rc4_formal_testnet_multisymbol.py`
- Create/modify: `tests/test_binance_readback_coordinator.py`

**Design requirements:**
- `openOrders`、`positionRisk`、position mode、account snapshot 使用明确 resource key。
- 相同 key 在短 TTL 内复用成功结果；并发请求只允许一个 owner 发起实际 REST 调用，其余调用等待同一 future/result。
- 418/429、超时、解析失败不得缓存为成功结果；失败结果必须唤醒等待者并维持 fail-closed。
- TTL 必须短且显式，不得用陈旧状态作为订单授权依据；订单阶段 preflight 仍需新鲜快照。
- 删除/取消订单后必须强制 invalidate 相关 readback cache，再由唯一 cleanup owner 做一次验证。

**Verification:**
- fake transport 证明 10 个并发 `openOrders` 请求只产生 1 次实际请求。
- 证明成功 cleanup 后不会再由外部层重复执行同一 cleanup。
- 证明 418 期间所有等待者都收到 blocked，而不是继续访问网络。

---

## Task 4：收敛生命周期 cleanup ownership

**Objective:** 明确 runner、supervisor、独立 readback 之间只有一个 cleanup owner。

**Files:**
- Modify: `scripts/nt_rc4_formal_testnet_multisymbol.py`
- Modify: `scripts/local_paper_supervisor.py`（如其接口涉及同一 runner）
- Modify: `scripts/overnight_lattice_progress.py`
- Test: `tests/test_nt_rc4_formal_testnet_multisymbol.py`
- Test: `tests/test_overnight_lattice_progress.py`

**Design requirements:**
- 为每个 lifecycle 分配唯一 `lifecycle_id` 和 cleanup lease。
- runner 正常结束时由 runner 持有 cleanup lease；supervisor 只在 runner 无法报告终态且 lease 超时后接管。
- 外部独立 readback 不得无条件重复执行；必须读取 runner receipt，只有 receipt 缺失/不可信/lease 超时才可接管。
- cleanup receipt 必须明确：owner、attempt、请求数/weight、取消数量、剩余挂单、非零仓位、终态。
- cleanup 未确认远端 clean 时，状态必须是 `FAIL_CLOSED_REMOTE_STATE_UNKNOWN`，不能写 PASS。

**Verification:**
- 正常路径只出现一个 cleanup owner。
- runner crash、SIGTERM、超时、重复 supervisor 各做一个 fixture 测试。
- 断言重复 cleanup 不会发起重复 readback，除非明确发生 lease takeover。

---

## Task 5：统一 preflight、生命周期和 recovery 的请求预算

**Objective:** 让一次 Testnet phase 的所有请求都受同一 global governor 约束，并在启动前计算预算上界。

**Files:**
- Modify: `scripts/nt_rc4_formal_testnet_multisymbol.py`
- Modify: `scripts/binance_testnet_public_l2_preflight.py`
- Modify: `scripts/overnight_lattice_progress.py`
- Test: `tests/test_nt_rc4_formal_testnet_multisymbol.py`
- Test: `tests/test_binance_global_governor.py`

**Design requirements:**
- preflight、LiveNode、cleanup 不得各自创建独立 budget。
- 启动前生成 request plan：endpoint、weight、最大次数、phase owner。
- 预算不足时在网络调用前拒绝启动。
- public L2 preflight、signed account preflight、order lifecycle、cleanup 分成不同 phase；phase 之间必须显式结束并写 receipt。
- 不得用“多加预算”掩盖重复请求；先消除重复，再确定合理上限。

**Verification:**
- 本地 fake transport 验证计划上界与实际调用一致。
- 8 进程并发 supervisor fixture 下，所有请求仍走同一 ledger。
- 运行全量 Python 测试。

---

## Task 6：加入 418/429 故障注入与恢复门禁

**Objective:** 证明 418/429 在任意请求位置出现时都能全局熔断、无重试、无新请求。

**Files:**
- Modify: `scripts/binance_rest_safety.py`
- Create: `tests/test_binance_rate_limit_incident_contract.py`
- Modify: `docs/PRODUCTION-READINESS-CHECKLIST.md`

**Required cases:**
- preflight 第一请求、第二请求、最后请求返回 418；
- cleanup 前、中、后返回 418；
- 一个 worker 收到 418 后，其他 worker 正在申请请求；
- ledger 在 418 后重启读取；
- 缺失 Retry-After 时使用保守 cooldown；
- 429 与 418 都不得自动 retry；
- cooldown/quarantine 状态期间任何 runner 都必须在 transport 前失败。

**Verification:**
- 所有故障注入测试通过。
- 证明网络调用总数在首次 418 后不再增长。
- 证明人工 recovery 只能执行一次 bounded read-only preflight，不能直接进入订单阶段。

---

## Task 7：本地压力与静态质量门禁

**Objective:** 在触网前证明请求治理、生命周期和证据链没有回归。

**Commands:**

```bash
cd /root/nt-v2-market-maker
./.venv-nt-rc4/bin/python -m pytest -q
cargo test --workspace --quiet
cargo fmt --all -- --check
cargo clippy --workspace --all-targets -- -D warnings
./.venv-nt-rc4/bin/python -m compileall -q scripts tests
```

**Additional local stress:**
- 8/16/32 个并发 fake runner；
- 重复 preflight/readback/cleanup 混合调用；
- kill/restart governor worker；
- ledger 损坏、锁竞争、进程中断；
- 统计实际 transport 调用、拒绝数、累计 weight、重复 readback 数。

**Release condition:**
- 所有测试通过；
- 无重复 cleanup owner；
- 单一 ledger 可读且权限为最小必要；
- 任一安全不确定性都为 FAIL_CLOSED；
- 未通过不得清除 Testnet quarantine。

---

## Task 8：一次性受控 Testnet 验收（仅在 Task 1-7 全部通过后）

**Objective:** 用最小、可回滚的真实 Testnet receipt 验证全局请求治理。

**Scope:**
- 只使用 Binance Futures TESTNET；
- 使用显式测试 fixture，不代表最终 universe；
- 先签名只读 preflight；
- 一次 bounded lifecycle；
- 正常 entry 只能 post-only maker；
- flatten 只能显式 reduce-only 例外；
- 所有请求经过同一 global governor；
- 一个 cleanup owner；
- 结束后独立远端复核，但不得无条件重复 readback；
- 最终必须回到 quarantine，除非另有新的明确授权。

**Receipt 必须包含:**
- phase/lifecycle/cleanup owner；
- 每个 endpoint 的实际请求次数和 weight；
- 全局 ledger 快照；
- 是否触发 418/429；
- maker entry、adverse selection、execution deviation、flatten cost、fees、realized net 分层记录；
- remote open orders、positions 和最终终态；
- 明确证据等级：Testnet bounded receipt，不是生产 PASS。

**失败处理:**
- 任一 418/429、请求预算不一致、cleanup owner 冲突、远端状态未知、receipt 缺失：立即 quarantine，禁止重试。

---

## Task 9：生产资格重新判定

**Objective:** 防止把“限频保护存在”误写成“生产级已完成”。

必须额外证明：

- 长时 Paper/Shadow soak；
- restart/reconciliation；
- callback latency 和 RSS；
- 多标的容量；
- runtime universe 变更下组合风控；
- API least privilege；
- 远端 watchdog、metrics、alerting；
- deployment/rollback；
- production read-only canary；
- 生产/Testnet/account 完全隔离。

在以上项目和本整改方案均有可复核 receipt 前：

```text
production_readiness = NOT_READY
```

不得因一次 Testnet 成功、一次 clean readback 或本地测试全绿而升级。

---

## 预期最终输出

整改完成时必须能回答：

1. 任意数量的 Lattice 进程是否共享同一个 IP 级预算？
2. 相同 readback 是否 single-flight？
3. 一个 lifecycle 是否只有一个 cleanup owner？
4. 418 后是否所有进程在网络调用前停止？
5. 重启后是否仍保持 quarantine 和预算状态？
6. 真实 Testnet 是否证明了请求计划、实际请求和远端清理一致？
7. 是否仍有任何生产门禁未证明？

只有全部回答有工具证据支持，才允许从“整改完成”进入下一阶段；否则结论只能是 `REMEDIATION_PARTIAL` 或 `NOT_READY`。
