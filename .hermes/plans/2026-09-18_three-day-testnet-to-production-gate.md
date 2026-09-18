# 三日 Testnet 验收与周一生产门禁计划

> **For Hermes:** Execute this plan with evidence-first gates. Do not promote partial/observation receipts to PASS.

**目标：** 在 2026-09-18（周五）至 2026-09-20（周日）完成 30 标的 Testnet 组合的三日受控验收，并在 2026-09-21（周一）仅当全部硬门禁通过时进入极小风险 production maker-only canary；任一硬门禁失败则自动保持不下单。

**当前事实：** 当前服务器 UTC 日期为 2026-09-18 周五；quarantine 为 ACTIVE；旧七日计划只完成 1 轮，且不是最终 30 标的周期；30 标的 candidate 仍需按实际 Testnet metadata 重建。

---

## 绝对门禁

1. 生产 API 不参与三日 Testnet 验收。
2. 正常 entry 只能 `post_only=true`、`reduce_only=false`。
3. flatten 只能使用明确 reduce-only 例外。
4. 每轮必须 fresh signed preflight：`can_trade=true`、HEDGE、0 open orders、0 nonzero positions、全部 symbol metadata/precision 有效。
5. 每轮只允许一个 lifecycle owner；cleanup 只能操作当前 owner/lifecycle 的订单。
6. 每轮结束必须 independent readback：0 open orders、0 nonzero positions；随后自动 re-quarantine。
7. 418/429、preflight failure、order rejection、client ID/precision failure、cleanup/readback failure、请求预算不一致：立即停止，不重试。
8. 任何 profitability 或 GLFT promotion 结论必须基于足够分层样本；三日小样本不得改变默认 A&S/GLFT/queue 参数。
9. 周一实盘不是日历承诺，而是条件门禁：任一硬门禁未通过，production order phase 保持关闭。

---

## D0：周五，立即完成 universe 修正与基础验收

### D0.1 修正最终 30 标的

固定为：

- 10 crypto：BTCUSDT、ETHUSDT、BNBUSDT、XRPUSDT、SOLUSDT、DOGEUSDT、ADAUSDT、TRXUSDT、LINKUSDT、AVAXUSDT。
- 20 实际 Testnet `TRADIFI_PERPETUAL + TRADING` 标的，从公开 metadata 的 25 个 TradFi 中显式选择并记录：
  - TSLAUSDT
  - HOODUSDT
  - INTCUSDT
  - CRCLUSDT
  - AMZNUSDT
  - MSTRUSDT
  - COINUSDT
  - PLTRUSDT
  - EWJUSDT
  - PAYPUSDT
  - METAUSDT
  - NVDAUSDT
  - GOOGLUSDT
  - SPYUSDT
  - QQQUSDT
  - MVLLUSDT
  - KORUUSDT
  - SKHYNIXUSDT
  - SAMSUNGUSDT
  - SOXLUSDT

`SOXSUSDT`、XAU/XAG/XPD/XPT 保留为候选池，不纳入本轮 30 标的。

### D0.2 Read-only metadata gate

一次 public exchangeInfo + signed account preflight，验证：

- 30/30 symbol 存在；
- status=TRADING；
- contractType=PERPETUAL 或 TRADIFI_PERPETUAL；
- quoteAsset=USDT；
- quantity/price precision 与显式 quantity 合法；
- HEDGE mode；
- 初始远端 clean。

失败：不进入 order phase，保持 quarantine。

### D0.3 单轮 bounded lifecycle

- 30 标的显式数量；
- 每标的最多一个 entry；
- maker-only entry；
- bounded entry timeout；
- 允许一次受控 trading-stream reconnect；
- reduce-only flatten；
- owner-scoped cleanup；
- independent readback。

验收结果分为：

- `PASS_TESTNET_RECEIPT_ONLY`：所有配置标的终态正确、无错误、远端 clean；
- `PARTIAL_COHORT_OBSERVATION_ONLY`：有超时/未成交/缺样本；
- `FAIL_CLOSED_INCIDENT`：残余状态、拒单、未知状态、预算/限频异常。

---

## D1：周六，重复生命周期与组合风险验证

执行 1–2 轮独立授权的 30 标的 bounded lifecycle，每轮使用新的 lifecycle/owner：

- fresh preflight；
- maker/taker ratio receipt；
- gross/net/pending exposure receipt；
- inventory turnover/holding duration；
- quote refresh/cancel/request weight；
- reconnect/reconciliation；
- cleanup/readback/re-quarantine。

不得把同一轮重复读取或旧 receipt 当作新轮。每轮必须有独立结构化 receipt。

D1 重点门禁：

- 不允许任何 foreign order 被取消；
- gross 超限即拒绝增加风险，即使 net≈0；
- reduce-only 减仓方向可继续；
- request weight 不超计划；
- 任何一个 symbol 拒单不得被 cohort 分类为完整 PASS。

---

## D2：周日，费用后归因与最终 Testnet release gate

完成最后一轮 bounded lifecycle，并汇总三日样本：

按以下维度分层：

- instrument；
- horizon；
- volatility regime；
- inventory regime；
- direction；
- reconnect mode。

独立统计：

- maker entry；
- entry execution deviation；
- adverse selection markout；
- flatten execution deviation；
- maker fee；
- flatten fee；
- funding；
- flatten cost；
- realized net；
- maker/taker ratio；
- inventory duration；
- gross/net exposure。

GLFT：

- A&S-only 为默认 baseline；
- stationary GLFT 只作为 shadow candidate；
- candidate 不得影响默认 quote；
- 三日样本不得 promotion；
- 只有可识别、足够样本、费用后且分层稳定改善才进入后续研究评审。

D2 release gate 必须满足：

- 三日所有轮次无 418/429；
- 无未清订单/仓位；
- 无 owner/cleanup 冲突；
- 无 client ID/precision/metadata 错误；
- request governor 记录完整；
- Python/Rust/fmt/clippy/compileall/evidence integrity 全部通过；
- 30 标的最终 metadata receipt 完整。

---

## 周一生产条件门禁

周一只允许进入下列步骤，不允许直接全量实盘：

### P0：同机生产隔离

必须真实存在并验证：

- 独立 production account namespace；
- 独立 production credentials 文件，权限最小；
- production endpoint 与 Testnet endpoint 分离；
- production service 只加载 committed release；
- service 不读取 ACCOUNT-A Testnet credentials；
- withdraw/transfer 禁止的 provider-side 权限证据。

### P1：production read-only canary

- 只读 data/account/readback；
- 不提交订单；
- restricted universe；
- watchdog/heartbeat/metrics/alerting 在线；
- kill-switch 触发和状态 readback；
- rollback receipt；
- 任一异常立即停止。

### P2：极小风险 maker-only canary

仅在 P0/P1 全部通过后：

- 最小风险预算；
- 受限 universe；
- 正常 entry 只允许 post-only maker；
- flatten 只允许 reduce-only；
- 人工批准；
- 单轮/短窗口；
- cleanup/readback；
- 不能因为成功一轮就扩大 universe 或参数。

### 周一最终决策

只有以下条件全部为真，才允许 production order phase：

```text
three_day_testnet_release_gate = PASS
production_account_isolation = PASS
provider_least_privilege = PASS
production_read_only_canary = PASS
watchdog_metrics_alerting = PASS
kill_switch_and_rollback = PASS
production_maker_canary_approval = PASS
```

否则：

```text
production_order_phase = BLOCKED
production_readiness = NOT_READY
```

---

## 不允许的行为

- 不把旧 5 标的 round 计入新 30 标的三日周期；
- 不把 metadata 不可用的标的硬塞入测试；
- 不把 `PARTIAL_COHORT_OBSERVATION_ONLY` 升级为 PASS；
- 不把 Testnet PnL 直接当作 production profitability；
- 不把一周计划压缩成几分钟并声称七日完成；
- 不自动把 Testnet API 替换成 production API；
- 不在 production deployment/account/watchdog 不存在时执行实盘；
- 不为追求周一上线而跳过任何 gate。

**最终状态要求：** 生产实盘必须由工具证据和远端终态共同确认；若时间门禁与安全门禁冲突，安全门禁优先，周一不上线。
