# Lattice M1a–M8 施工与 Production 交付方案

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task. 若该 skill 不可用，使用现有 delegate_task 按精确文件独占派发；不得安装/虚构替代流程。父流程唯一负责共享 caller、构建安装、真实运行与验收。

**Goal:** 在既有 owner 边界内交付连续、多标的、Target-relative、可恢复的 maker 系统；每项能力最终有实际加载与相应 Production 证据，不以本地 PASS 替代交付。

**Architecture:** RuntimeUniverse → admission → NT LiveNode/Data/Execution → reconciliation。NT 持有簿/账户/订单/仓位/transport/终态事实；MMRS 持有既有算法；Lattice Rust 持有 Target 政策、报价适配与风险协调；SIM 持有 markout 等指标。Python 只做 callback/wire/调度，不另建事实账本、簿或限流器。

**Tech Stack:** Rust、PyO3、NT pinned vendor、MMRS、SIM、canonical Python venv、NT Redis CacheDatabase。

**性质:** 本文件仅为施工方案。本轮只写本计划，不改源码、不提交、不构建、不安装、不打开 quarantine、不访问 venue。下述命令、路径、合同与数值均为未来执行要求或明确标注的计划值，不是已实现能力或实测结果。

---

## 1. 施工总览

### 1.1 当前基线与不得扩张的结论

- 基准 HEAD：`b6bff3a5cf4ef2d9fcd692e421766195dd89bc8a`，规划开始时工作树干净。
- M1a 保持 `M1A_LOCAL_CURRENT_REVISION_PASS`。正式 receipt 的 exercised code revision 为 `3a4741d9cdb163584a38be89ff73728f446476c9`；`b6bff3a5` 是接纳提交，不静默改写二者。
- NT vendor revision：`6c913ef07430376acf2f78512e6ea95b22b4e525`。
- NT 已加载 `.so` SHA256：`1122b58739a9441372edf2471bf31d28e17dc398f3eda57776857d9456ab3f26`。
- M1a wheel SHA256：`7d2932bf73ad1b3a6d98e4327ab918595817b785fff2fbd09d5a2cd6cbd80129`。
- Lattice 已加载 alias SHA256：`8850298f2b86476255abc9078204461b30a3b21e98a948ff91872243c396af4e`。
- quarantine：`NOT_GRANTED`、`network_requests_permitted=false`；Production `trading_enabled=false`；历史远端终态 `UNKNOWN`。
- canonical 配置/凭证仅 `config/production.json`。不得复制凭证到 lease、证据、临时配置或日志。
- canonical venv `.venv-nt-wheel`；NT 唯一 target `runtime/nt-source-p9/target`；Lattice target `target`。`runtime/nt-source-p9` 不是第二份源码树。
- 规划时磁盘约剩 6.0GiB，使用率 91%；不是“足够完成两次 NT 构建”的证明。

### 1.2 施工阶段及依赖

施工编号 S 与原能力编号 M 分开，避免重编号原计划。

| 阶段 | 能力与目标 | 必须前置 | 真实环境及最终交付 |
|---|---|---|---|
| S0 | 冻结合同、证据 schema、开启/回收控制设计及离线控制测试 | 当前基线 | Q0；开启控制的真实生效在 S3/Q1 单独验收 |
| S1 | M1b + M8 最小恢复：账户事实、现金流、日界、保护完整恢复 | S0 | B1 装载后 Q1；交易事件相关保护在 S6/Q2 补齐，不提前宣称全部完成 |
| S2 | M1c + M7 最小闭环：close 动作合同、SIM 修复、有界证据与停止 | S0；共享合同服从 S1 | B1 装载后 Q1；close 成交/终态在 S6/Q2 验收 |
| S3 | M1d：共享调度、预算/发送结果分类、受控恢复与 Q1 | S1/S2 源码冻结 + B1 | Q1；真实新单/撤单预算在 S6/Q2，禁止故意打出 venue 429 |
| S4 | 独立拆除跨标的“一有单就拒绝”门禁 | S3 本地/加载及 Q1 恢复成功 | Python-only；Q1 接线，真实 A 挂单/B 提交在 S7/Q3 独立验收 |
| S5 | M2 + M4/M5 五切片：Target-relative、零目标、L2、降级、Hedge 动作协调 | S4 合同验收 | B2 后 Q1；信号质量在 Q1，报价/换向在 S6/S7 |
| S6 | M3 + M6-G2：单标的完整纵向真实生命周期 | S1–S5 相关 hard gates + B2；恢复/停止已加载 | Q2，完成单标的真实生命周期与必要风险收缩 |
| S7 | M4+M5 + M6-G3：多标的并行、故障隔离与换向 | S6 回收成功 | Q3；单独证明 A 挂单/B 提交及真实 close 调度 |
| S8 | M6-G4 + M7/M8 最终交付：24h 稳定、跨日、重启、归因 | S7 + 性能/恢复门禁 | Q4；最终回收、readback、证据索引 |

关键顺序：**M1a 冻结 → M1b/M1c/M1d 安全基础 → S4 门禁独立拆除 → M2/五切片 → M3 → 多标的 → 长运行。** M8 安全核心与 M7 有界观测前移，不等到带单运行以后。

### 1.3 如何兼顾“每阶段落到 Production”与少编译

每项任务有两个不同出口：

1. `SOURCE_LOCAL_ACCEPTED`：源码/本地测试已通过，允许依赖它的离线开发继续；不叫阶段交付完成。
2. `DELIVERED_AT_Qn`：对应批次已构建/安装/导入，真实环境 receipt 满足该项谓词，且回收确认成功。

阶段记录必须显式保留未完成的 runtime predicate。S1/S2/S3 可在同一次 Q1 会话分别取证；交易相关谓词挂到同一次 S6/Q2，不反复开关或构建。若真实事件未发生则保留 `WIRED_RUNTIME_UNEXERCISED/PARTIAL`，不能因别的子项 PASS 整体闭合。

低级真实证据取得后立即回收；不得把 Q1 常驻到 Q2。局部子项缺事件时可继续不依赖该谓词的工作；涉及安全前置的失败不能进入真实新增风险。不是“等授权”，而是记录具体失败谓词并执行修复或有界观察。

### 1.4 并行边界

- S1 MMRS breaker；S2 SIM metrics；S3 NT HTTP 调度可按文件独占并行做离线实现。
- NT `execution.rs`、Cache、Python binding 由一名 NT integrator 串行集成；禁止账户和 transport 子任务同时改该文件。
- 所有 `app/lattice_live.py` 改动由父流程单 writer 串行接入。子代只能提交明确接口/patch 建议，不自行改共享 caller。
- B1 构建期间可推进 S5 的纯 Lattice 算法/测试设计，但 S4 必须先完成，S5 共享 caller 不抢写、不依赖未装产物冒充加载 PASS。
- native 构建、安装、alias 替换和所有 Production 会话严格串行；不能两个 runner 分享账户或同一 target 编译。

## 2. 逐阶段明细

### 2.1 所有任务统一施工/验收步骤

每个任务进一步拆为：写一个失败谓词测试 → 执行并保存 RED 退出码 → owner 内最小实现 → GREEN → 异常路径回归 → 静态边界检查 → 源码 commit。每个小任务只处理一个行为，不预填将来的测试数量或 commit hash。

每个阶段建立 `evidence/construction/<stage>/<run_id>/`（计划新目录），至少包含：

- `source.json`：parent/vendor revision、dirty diff hash（如有）、合同版本、owner/caller 符号。
- `tests.json` 与原始日志：命令、开始/结束时间、退出码、真实通过/失败/skip 数；RED/GREEN 分开。
- `artifact.json`：build ID、输入 manifest hash、wheel/so 路径/hash、安装退出码、实际 import 路径/hash、符号/功能验证。
- `runtime.json`：Q 级别、逐谓词结果、原始 native event/request/readback ID、完整性/gap 计数。
- `activation.jsonl`：开启请求/控制落盘/实际生效/收权/停止/readback/恢复确认各自时间与快照。
- `acceptance.json`：`source_status`、`loaded_status`、`production_status`、`recovery_status` 分开；失败原因、orders/venue requests、actual process exit。
- `commit-map.json`：真实 `source_commit`、各 vendor commit、`artifact_input_commit`、`evidence_commit`。证据 commit 在验收后生成，不自引用自己的未来 hash；后续索引记录它。

文中新增合同名均为拟议名称，实施时先定 schema，再统一 producer/consumer；不是现有可调用 API。

### S0：合同与控制入口冻结（不动 M1a）

目标：先消除政策歧义、把开启/回收做成可审计控制流程，不修改历史 quarantine 字节来“解封”。

文件：
- 新增 `docs/M1A-M8-CONSTRUCTION-CONTRACTS.md`、`docs/PRODUCTION-ACTIVATION-CONTRACT.md`。
- 修改 `tools/verify_production_lifecycle.py`：将当前 `main` 中 config toggle/finally 恢复改为有界、可读回的 activation 管理与 robust process supervision；仍只启动 `app/lattice_live.py`，自身禁止 venue 操作。
- 修改 `tools/receipt_validator.py`：验证分层状态、时间顺序、收权快照、事件/批次计数。
- 新增 `tests/test_production_activation_contract.py`、`tests/test_construction_receipts.py`。
- `config/production.json` 不在 S0 写入任何临时交易开关；凭证不输出。

拟议合同：`PRODUCTION_ACTIVATION_V1`、`CONSTRUCTION_RECEIPT_V1`。lease 包含 expiry、scope、allowed actions、预算、run ID、account/environment identity、恢复策略；不存凭证，不拥有订单/账本/限流。

基于当前源码的具体控制缺陷：`tools/verify_production_lifecycle.py:37–53` 仅临时改 trading_enabled，进程崩溃/kill -9 不能靠 finally 保障；quarantine 文件目前还是 recovery session record。必须在 S3 把实际 native enforcement 与该控制合同接起来。

本地验收：Popen 失败、SIGTERM、二次超时、配置并发变化、证据写入失败均输出失败；不会错误标 `restored=true`；脱敏在写日志前完成；原始凭证不进入证据；活动 lease 到期不能续发新风险。上述是计划测试，不伪造已实现 kill-9 保护。

产物/commit：Python-only，无 native build；`docs/control-contract` 源码 commit，控制实际生效 receipt 延后 S3/Q1。M1a receipt 保持原样。

### S1：M1b / M8 账户与保护基础

文件/函数：
- `vendor/market-maker-rs/src/risk/circuit_breaker.rs`：`update_equity`、日界/peak/rolling history、halt/cooldown 的完整 state export/restore。
- `crates/lattice-adapter/src/protection_owner.rs`：`IncomeCheckpoint::observe`、身份/区间/容量、分日连续水位。
- `crates/lattice-py/src/protection_owner.rs`：`observe_reported_income_equity`、`restore_income_checkpoint`、`snapshot`；新增 full protection state wire（不是 Python 重建 breaker）。
- `vendor/nautilus-trader/crates/adapters/binance/src/futures/execution.rs`：income fetch/publication，拆出可独立调度的现金流完整区间，避免 income 单页失败直接伪造新融资事实。
- `vendor/nautilus-trader/crates/common/src/cache/mod.rs` 与 `src/python/cache.rs`：在原 owner 内提供版本化账户事实 publication/delta/current cut；不解除未覆盖 delta 的 NOT_READY。
- `app/lattice_live.py`：`_background_financing_refresh`、`_opening_financing_facts`、`protection_owner_from_account`、`_require_protection_account_current`，父流程接入紧凑结果。
- 测试：扩展 `tests/test_protection_account_update.py`、`test_persistent_protection_owner.py`、`test_m1a_frequency_contract.py`；新增 `tests/test_protection_restore_v2.py`、`tests/test_financing_continuity_v1.py`；Rust tests 加在原 owner crate 内。

合同：`PROTECTION_STATE_V2`、`INCOME_INTERVAL_V2`、`ACCOUNT_FACT_CUT_V1`（新名，不覆盖 M1a 原 receipt）。

决策与公式：
- 保护口径明确 reported equity 是否含 UPL；资金流中性序列以同一 numeraire 的完整净外部流调整，日损失、全期 peak、快速回撤不能分别使用不同口径。采用既有 MMRS owner 增量序列，入出金不制造策略收益/亏损；负/零调整基准和权益耗尽显式 fail-closed。
- Target/quote/sizing/financing 分别声明使用 total equity/free collateral/available margin，不互相替代；杠杆不扩大风险预算。
- income 从持久水位重叠回查，不每到 UTC 午夜丢弃前日区间；分页受页数/时长上限，达到上限返回 incomplete，不能推进水位。
- 采用异步低频 exchange time 校准、offset/uncertainty/max-age；同一 day ID。缓存校时过期则不自动重置保护，不在 quote path 查时间。
- 账户变化、orders/fills/positions/reservations 通过既有 NT ingress 形成持续 cut。已覆盖事件可投影，未覆盖/乱序/foreign/algo/断流保持 NOT_READY。不能把 freshness 从 5 秒随意放大到 60 秒以掩盖问题，也不能每 quote REST。

验收：
- 入金/出金、零流、同 timestamp 多条、分页 1000 边界、晚到/重复/冲突、午夜、时钟回退、资金耗尽，给出 exact decimal expected/actual。
- snapshot→restart 后 peak、rolling window、day ID、halt/cooldown、income IDs/watermark、policy version 相同；旧 schema 不可完整恢复则暂停，不能初始化为 Active。
- 本地 mutation 后：覆盖 delta 结果与完整原生 snapshot 重算一致；未覆盖事件仍 NOT_READY；重复 fill 不双计 pending/position。
- Q1：真实 native 原始账户/流水/时间及请求 span进入 publication；数量/账户/环境一致。真实零外部流只能证明零流路径；不主动转账制造证据。
- S6/Q2：实际挂单/部分或全成交/撤单引起的可观察 cut 变化、reservation 到实际仓位转换与连续准入被记录。若没有 fill，fill-delta 保留未实证。
- 真实非零入出金若未自然发生，标记 `NONZERO_FLOW_LOCAL_VALIDATED_PRODUCTION_UNOBSERVED`，不是非零 Production PASS。

构建：B1-NT + B1-Lattice。commit：MMRS cashflow/state、NT account facts/income、Lattice wire/caller 分开提交，聚合输入 manifest；Q1/Q2 证据分别提交。

### S2：M1c / M7 最小 close、观测与停止

文件/函数：
- `crates/lattice-adapter/src/maker_close.rs`：`plan_reduction`（以实际符号为准）、`admit`、`observe_fill`、`observe_terminal`，reduction reason/预算/unknown 合同。
- `app/maker_close_wire.py`：`prepare_passive_hedge_close`、`observe_passive_hedge_close`，保留 exact PositionId 与 loaded mapping probe。
- `vendor/microstructure-sim/metrics/src/microstructure.rs`：`resolve_markouts`、`on_fill`、`snapshot`，各 horizon 独立成熟、样本数、过期/gap、受控容量。
- `crates/lattice-adapter/src/lib.rs`：`SimAttributionBridge`；`crates/lattice-py/src/lib.rs` 对应桥；不再每 quote 复制/遍历全部历史。
- `crates/lattice-adapter/src/maker_economics.rs`、`app/maker_economics_wire.py`：成交事实幂等、币种/费用归属，不双计。
- `app/lattice_live.py`：`_record`、`_continuous_order_event`、quote/position attribution、native stop 流程；父流程顺序接入。
- `app/ops_control.py`：watchdog 的本地收权确认；不把写文件当远端已撤平。
- 扩展 close/economics/stop 现有测试；新增 `tests/test_continuous_attribution_v2.py`、`tests/test_bounded_event_sink.py`；SIM 原 crate 添加 horizon tests。

合同：`REDUCTION_ACTION_V1`（区分 normal inventory/profit/risk/stop）、`ATTRIBUTION_V2`、`OBSERVATION_QUEUE_V1`、`STOP_RECOVERY_V1`。

验收：
- 同一 fill 在 1s/5s/30s/300s 分别恰好一次成熟；缺行情输出 unavailable，不用 0 冒充样本；instrument 隔离。
- close quantity ≤ 确认仓位扣既有有效 close reservation；partial/cancel/reject/duplicate/late fill/unknown 均保持 exact cumulative quantities。
- internal reduce-only Hedge close 的 actual wire 使用正确 positionSide，不机械发送不支持的 reduceOnly 字段。
- maker/taker role、maker price deviation/adverse selection 分开；continuous callback 真正到达原 SIM owner，不借 bounded-lifecycle 分支冒充。
- 有界队列：普通行情诊断可合并并计数；原始成交/风险事件不可静默丢失，容量危急触发新增风险收权，回调不等待写库。持久 worker 不修改交易状态。
- MARKET 无法保证最大滑点。风险退出若 native 有实际可执行保护价 LIMIT IOC 路径则验证实际 wire，否则不声称硬滑点保证；走既有授权 stop reduce-only taker 合同时记录未封顶尾部风险。禁止在 emergency 时被正常 profit gate 卡住。
- Q1 证明 quote→metrics、stop/paused→fresh native local snapshot/remote readback；不强制平 foreign state。
- S6/Q2 才证明真实 close/fee/terminal 与 stop。无真实成交时这些谓词保持未实证。

构建：SIM/MMRS/Lattice 改动汇入 B1-Lattice；若发现 NT close wire 缺字段，必须在 B1-NT 冻结前合并，不零碎再构建。commit：SIM fix、close contract、观测 caller/stop 分开。

### S3：M1d 预算调度、受控恢复与首次 Q1

文件/函数：
- NT `futures/http/client.rs`：`request`、batch request、`request_class`、`admit_request`、`finish_request`、`request_owner`。
- NT `futures/http/request_budget.rs`、`shared_budget.rs`、`shared_transport.rs`：保留现有持久隔离，增补 bounded scheduling 与明确结果。
- NT `futures/execution.rs`：submit/cancel/list 的 confirmed-unsent/ambiguous/venue reject 分类传播；原 lifecycle event emitter 唯一负责更新。
- NT `crates/common/src/cache/mod.rs` / Python cache binding：需要的 native admission/activation 状态只读投影。
- `app/lattice_live.py` startup quarantine 检查、native config/control wire；`tools/verify_production_lifecycle.py` 只控制生命周期，不发送 venue 请求。
- 新增 `tests/test_request_outcome_contract.py`、`tests/test_activation_recovery.py`；扩展 `test_m1a_http_transport_contract.py`、`test_m1a_quarantine_startup.py`、`test_m1d_canonical_batch_gap.py`；真实 HTTP loopback tests 放 NT 原模块。

合同：`REQUEST_OUTCOME_V1`、`SCHEDULER_BUDGET_V1`、S0 的 activation schema 在 native enforcement 落地。与 M1a 兼容，不轮换 base/scope 逃逸。

政策：
- provider scope 限流优先于业务优先级。local ordinary 耗尽可以给恢复 reserve；429/418/manual 不允许所谓高优先级硬发。
- 正常 background 不得占满账户/terminal 恢复 reserve；把泛账户刷新与真正恢复查询分清，不把所有 GET account 自动当最高优先。
- 每条实际 endpoint 的 weight/order-count/window/batch cost 版本化；80% 仅能是已验证 quota 的可配置安全份额，不是交易所限制本身。本计划不擅自把所有 quota 改成 80%。
- native 调度有界；不持发送串行锁等待预算；持久 IO 若需要同步，移到同一 native owner 的受控 worker，在必要持久确认前不发送。不得为性能省掉 durable pending/response commit。
- 在途 HTTP 不安全抢占。终态/撤单不能保证即时越过已发请求；给出连接超时和队头阻塞上界，超限停新风险。
- historical manual/pending 恢复仅能走显式审计迁移协议。旧不可解释 pending 不删除；无法证明旧请求终态时不重新开放 orders。

验收：
- 保持 M1a 原全部 safety predicates；旧 receipt 原样。普通额度耗尽→零新单发送；同 scope cooldown/418→所有类别零发送。
- loopback 慢后台/预算耗尽/重启/持久化失败/partial batch 均有有界退出码。确认未发送通过 NT 明确 deny/cancel 事件解除本次 reservation；未知结果不释放。
- activation 到期/stop 撤销后，先前排队命令发送前再次核验，不能滞后发出；在途请求保留未知直到对账。
- B1 安装加载验证完成后执行 Q1：先按恢复协议开启有限读取，不开放 orders；实际 native preflight/readback/账户事实对应请求 ID。历史 UNKNOWN 仍保留，新 readback 单列 current observation。
- Q1 撤销/生效确认/停止/恢复状态全部成功，才算 S3 可进入 S4。venue 返回 429/418、manual 恢复失败等记录 exact status，按第 3 节有界失败路径处理，不写“等授权”。

构建：B1-NT（S1/S2 必需 native wire 同批）后 B1-Lattice；输入冻结、编译/装载/readback 各独立。commit：native scheduler/outcome、activation enforcement、canonical wire 分开；Q1 acceptance commit 单独。

### S4：跨标的硬门禁独立拆除（必须在 M1d 后、M3 前）

文件：
- `app/lattice_live.py` 的 `continuous_submit_admission`（当前 1648–1652），`dispatch_guard`、portfolio row/批量准入的调用范围。
- `tests/test_continuous_maker_caller.py`、`test_final_dispatch_revalidation.py`、`test_m1d_canonical_batch_gap.py`。
- 新增 `tests/test_multisymbol_admission_isolation.py`。

合同：`PORTFOLIO_ADMISSION_SCOPE_V2`。只移除“其他标的有任何单即拒绝”的错误 policy，改为原 Rust 组合准入的精确共享 pending-aware decision；不删除组合风险检查、不在 Python 重算风险。

验收：
- A 的 owned open/inflight 且已计 reservation，B 有额度时可提交；无额度拒绝。
- A foreign/unpriced/unknown 的账户风险上界不可证明，B 拒绝；不能简单忽略 A。
- A target expired 只阻止 A 新 intent；B 的 final group 校验只绑定 B 的候选 Target，但仍包含全账户风险。
- A partial/cancel pending 与 B reentrant callback 不漏记、不双计；同 slot 未终态不重用。
- Python-only 使用现有 B1 native APIs；若真缺 native 字段，作为 S5/B2 的明确先决接口，不在此硬造假字段，S4 保持 BLOCKED_INTERFACE。
- Q1：验证实际 native Cache/portfolio facts 构造接线，orders=0。**A 挂单/B 提交谓词只能在 S7/Q3 PASS**；S4 本地 PASS 不能升级 M5 已可用。

构建：预期无需 native rebuild。commit 独立 `fix: scope multisymbol admission to shared risk`（拟议 message），与 S3/S5 分开；绑定 S7 receipt 回填 delivery 状态，不重写原 source commit。

### S5：M2 + M4/M5 五切片（共同合同、顺序接线）

#### S5-A Target 与尺度合同

文件：`crates/lattice-adapter/src/target_inventory.rs` 的 `transition_validated`/`commit_transition_*`/adapter；`target_regime.rs`；`live_quote.rs` 的 `plan_inner`/inventory scale；`maker_inventory.rs`；相应 `crates/lattice-py/src/target_inventory.rs`、`target_regime.rs`、`lib.rs`。

合同：`TARGET_POLICY_V2`、`TARGET_RELATIVE_QUOTE_V2`、`EQUITY_CUT_V1`；V1 原合同和历史 evidence 不改。

规则：q_error=q_actual_net−q_target，q_model=q_error/q_scale。q_scale 使用显式版本口径，禁止 venue minima 或 leverage 污染；Target 使用 hard cap 时尺度如何截断必须显式记录，不默认同名 equity 自动等价。有效 Target=0 是中性带，不等于无效；Expired/Paused/Unknown intent 禁止增险。Hedge actual long/short 与 gross/pending 独立输入，不以 net 抵消 gross。Range/Up/Down producer 仍注明 V1 observed-bar 未校准，不能借报价 V2 宣称算法校准完成。

验收：q=target 零库存偏移，q>target 下移、q<target 上移，镜像/零目标/expiry/cap/epoch/restore；相同 cut 的 equity/mid/target/scale 都有 provenance。方向 commit API 必须有 canonical caller 或在 V2 中移除旧 flat-reversal 语义并给兼容拒绝，不能保留无调用的假完成接口。

#### S5-B Rust L2 计算及连续性

文件：NT `futures/data.rs` snapshot/replay/retry-exhaustion、native actor/data callback 边界 `crates/common/src/actor/data_actor.rs`、如需 Python 只读结果导出则 `src/python/actor.rs`；Lattice `live_signals.rs`、`lattice-py/src/lib.rs`。

拟议 `MICROSTRUCTURE_RESULT_V2`：book owner/connection/member epoch、raw sequence、logical update count、as_of、evaluated_at、quality、OBI 类型、trade-flow 类型、skew、missing reason。

NT 唯一维护簿；Lattice Rust 仅消费 NT 原生簿的有界 view/typed native callback。不得复制维护第二本增量簿。native owner 到 Lattice 的最小插件/trait 边界在 B2-NT 冻结前以真实可编译 spike 验证；Python 不遍历 delta、不搬整本簿。若无法在现有 NT owner 加合法 native hook，触发架构升级，不回退 Python delta 方案。

复用 MMRS OBI/成交流 API，明确 L1 OBI、多档 OBI、trade_flow_imbalance；book-event-flow 若需要新语义先定义并在既有 native owner 实现，MBP 负 delta 不能宣称全是撤单。当前 OFI 改用 evaluation time 判断窗口和 age；trade duplicate/out-of-order/future 值有策略。gap/retry exhausted 必须 invalid，不继续 READY。

验收：真实 NT snapshot/delta replay 的 insert/update/delete/clear/gap/epoch 覆盖；per-symbol delta 不进 Python；raw sequence≠logical count；无交易流后 stale 不继续旧偏移；Q1 native 真实 book/quote/trade 到最终 result，orders=0。

#### S5-C L2→L1 降级与最终价格安全

文件：`live_signals.rs` quality/apply；`live_quote.rs` 最终 native quote clamp；NT data quality export；`app/lattice_live.py` 仅消费 quality/注册 callback。

合同：`MARKET_QUALITY_V1`：L2_READY/L1_ONLY/RESYNCING/NO_FRESH_DATA。

fresh quote ticks 与 L2 可并存，不能同时订阅 NT 互斥的同标的 L1-book/L2-book。L1-only 的偏移可回到已有 GLFT/一档 OBI 版本，但不能保留 stale L2 alpha；无 fresh L1 停新风险并异步处理旧单。定时 freshness 不依赖下一笔 tick。最后一次价格处理使用同 cut 的 fresh BBO，量化后仍 post-only-safe，不以 venue reject 代替本地安全。

验收：gap 当次决策清掉 L2 impact；有 fresh L1 的下一有效决策降级，L1 也 stale 零新风险；snapshot+连续 delta+warmup 后才恢复。loop stall/queue full 计入质量，不无限重试 resync。

#### S5-D 自动 close 调度与 Hedge 自然换向

文件：`maker_close.rs`、`maker_inventory.rs`、`target_inventory.rs`；`app/lattice_live.py` 的 `_continuous_reconcile_quote`、timer、`_continuous_order_event`；`app/maker_close_wire.py`。

新增 canonical 调度实际调用 `prepare_passive_hedge_close`，原 close owner 唯一管理 pending。报价/数量/close decision 由 Rust 输出：旧 PositionId 的 passive close 与新腿 opening 是不同 action，opening-only batch 不承载 close。

选择：允许风险可证明的新旧腿重叠，不要求整个旧仓三零；gross/单边/pending/融资硬限独立成立。冲突 slot、未知旧单仍等权威终态，不是全局先平后反。普通库存修复不强制 Taker；失效/stop 使用独立 risk reason，不能卡在收益门槛。

验收：准备 API 有真实 canonical 调用；old-leg close 不开错腿、不超平；new-leg opening 受 gross 约束；partial/late fill 重新决策；有效零目标可双边/单边/零报价，随风险许可变化；换向完成时间不保证，未成交不伪造成功。

#### S5-E 多标的公平调度和故障域

文件：`crates/lattice-adapter/src/live_portfolio.rs`、`maker_batch_risk.rs`、slot coordination；`app/lattice_live.py` 的 `_continuous_reconcile_quote`、`dispatch_guard`、`portfolio_ready_universe`（父流程串行）。

保留账户级 UNKNOWN hard stop 直到 native owner 可保守给出风险上界；局部 flat 数据 stale 不拖住其他标的 callback。共享组合快照在 native 变更事件时计算/缓存，quote callback 不重复全账户 JSON/收益序列交集。新增有界组合版本，候选 dispatch 前校验 version，不以缓存优化放松 fence。

验收：A stale/B fresh、A expired/B valid、A busy/B submit、未知/foreign、六层分组 5+1、前组已发后组失败，均有精确 accepted/rejected/pending 数；group 非原子、仅 confirmed-unsent 可撤销 reservation。

测试/commit：新增 `target_relative_quote_v2.rs`、`market_quality_v1.rs`（adapter integration tests）和 `tests/test_target_zero_policy_v2.py`、`test_continuous_close_scheduler.py`、`test_l2_quality_caller.py`、`test_multisymbol_runtime_v2.py`。A→B→C→D→E 的接口依赖串行；A 与 B 原 owner 文件可并行开发。分别 source commit；B2-NT/B2-Lattice 安装后 Q1 分项 receipt，Q2/Q3 真实订单谓词分项验收。

### S6：M3 / M6-G2 单标的真实纵向切片

改动：仅修 canonical caller/receipt 暴露的缺陷，不新造 runner；文件 `app/lattice_live.py`、`tools/verify_production_lifecycle.py`、`tools/receipt_validator.py`、相关 tests。native 缺陷若暴露，进明确修复批次，不用 Python 补账。

前置：B2 已加载；M1b/M1c/M1d 必需安全谓词、Q1 回收、activation/stop/恢复本地及加载测试通过；当前远端 readback 无不可解释风险。历史 UNKNOWN 记录不变。

Q2：每会话仅一个实际 venue 规则可执行、流动性和风险规则适合的标的；不硬编码象征性资金或强制成交。初始 bounded active interval 180s、cleanup 60s（计划运行界限，不是性能实测）；在订单前按场景要求可配置更长，但禁止运行中自动续期。剩余 residue 时禁新风险，输出具体状态。

观察：每 exact ID 的 quote/decision/dispatch/ACK/fill/cancel/close/terminal；当前账户 cut 连续性；真实 fees；local fresh snapshot；native remote readback。

验收：至少真实 submit+venue ACK 或结构化拒绝，不能把零发送 PASS 当订单生命周期；fill full/no/partial 只作观察。实际 close dispatch 需有真实仓位；未有 fill 则 close 运行谓词不完成，可在独立 lease 再做有界自然观察，不追价强制成交。风险退出不要求全部真实异常都在 Production 故意触发，故障注入仅离线。

每次会话回收成功才进入下次；S6 订单/停机/恢复必要事实满足后进入 S7。commit：caller 修复独立、runtime receipts 独立。无源码改动则无构建/源码 commit，只提交真实 evidence。

### S7：M4+M5 / M6-G3 多标的、换向、故障隔离

仅 canonical 同一 LiveNode。初始两标的（满足规则的实际标的在 preflight 选定并冻结），每场景 active interval 600s、cleanup 120s（计划值），再扩到 manifest 明确的目标集合；不预设“30 个即交付”。

场景/独立判据：
1. A 存在真实 accepted/open order 时 B 的真实 submit/ACK；订单时间区间重叠，按共享 reservation/组合限额验证，这是 S4 的 Production 验收。
2. A/B 交错 fills/cancels，原订单 identities、position leg、symbol counts 不串；实际没出现 fill 时该谓词未实证。
3. 通过 canonical Target control 更新新 epoch，在已有仓位时观察旧腿 passive close 与新腿 opening；不等待全局旧仓三零，不把 opposite opening 当 close；gross 边界始终成立。
4. 真实没有 gap/断流时只证明无故障运行，gap/超时隔离靠离线 native 故障测试；如需在线停订阅，必须通过 canonical membership 控制且先界定已有 exposure，不断开账户 WS 制造失联风险。
5. 同一次会话各标的有新 local snapshots，最后 native remote readback 独立记录，不以本地三零代替远端证明。

S7 必须单独验收，不与 S6 合并成“都通过”。真实 close/反转未观察到时报告 `PARTIAL_NO_REQUIRED_EVENT`，可推进不依赖该事件的文档/性能测试，但不得进入依赖它的 Q4 带单稳定验收。commit 为修复和场景 evidence 分开；无 native source 变化不构建。

### S8：M6-G4 / M7 / M8 最终稳定与交付

前置：S7 必需真实谓词通过；有界内存/队列、校时、保护恢复、watchdog/lease expiry、readback 和 emergency 处置可用。

Q4：单次 24h lease（到期自动撤销新增风险），覆盖 UTC 日界；scope 为上阶段已验收的 manifest 集合。正常结束后最多 300s cleanup 观察，超时标残余/UNKNOWN，不延长订单权限。若必须保留低级 readback，使用明确的 readback-only 子状态，禁止继续 opening。

性能合同（计划验收值，运行前固定，不得事后放宽凑 PASS）：
- 以 Q1 实际流量做离线 replay，1x/2x 已测峰值，预热后持续 30min；记录事件率/符号数/配置。
- quote callback p99 ≤10ms、p99.9 ≤50ms；本地 kill 收权确认 ≤1s。网络 ACK 单独报告，不当本地延迟。
- 无 callback 网络等待/同步文件持久化；队列长度始终≤配置容量、关键交易事件静默丢失=0。
- native/Python retained counts 均有上限；RSS warm plateau 比较相同负载窗口，不能随历史事件数线性增长。规划值：24h 末窗口 RSS ≤预热稳定窗口的1.2倍且不触发OS内存压力；保留原始曲线，若正常已知缓存形成新平台需说明并重新定义下一轮门槛，不覆盖本轮失败。
- 磁盘至少保留未来 cleanup/证据所需 headroom，worker backlog 超过 deadline 收权；资源阈值在配置中，不散落硬编码。
- Funding 每个 interval complete/watermark/status；纯 attribution 缺事实显示 unknown，不自动污染融资许可；保护依赖事实失效则按其明确 TTL 收权。
- 24h 没发生 429 只叫未观察到；429/418 safety 来自 native 故障回归，真实发生则记录响应/处置/恢复状态，不为追求零429隐藏错误。

恢复验证在 Q4 回收成功后使用单独 Q1 lease：全量保护状态/RuntimeUniverse manifest恢复、默认 Paused、native readback、无自动新单，再回收；不在持仓未知时用 kill -9 作为首次测试。

最终产物：源码/构建/安装/evidence commit map、性能曲线、逐符号订单/仓位/资金/归因索引、运行手册、fault runbook、原 evidence 保留说明、`LATTICE_BUILD_BASELINE.md` 新 promotion。最终 `trading_enabled=false`、无活动交易 lease；quarantine恢复为关闭权限，最新远端事实单独记录。不是长期驻留交易授权。

## 3. 真实环境开启计划

### 3.1 级别与允许动作

| 级别 | 允许动作 | 明确禁止 | 使用阶段 |
|---|---|---|---|
| Q0 | 离线测试/构建/安装/导入，本地 loopback | venue 请求、启用交易 | S0 及所有源码施工 |
| Q1 | 明确预算的 native public/signed read-only、preflight、账户/订单/仓位/readback、原生数据回调 | submit/cancel/flatten/转账；不能以只读名义清理账户 | S1–S5 真实事实与加载链验证、S8恢复 |
| Q2 | 一个冻结标的的 maker opening、exact close、撤单、授权 stop 风险收缩、readback | 第二标的、foreign cleanup、强迫fill | S6 |
| Q3 | manifest明确多标的、共享风险下的maker/close/Target更新、readback | 未列标的/无限热加、旁路runner | S7 |
| Q4 | S7 已验收集合的有界24h运行及必要后台对账 | 自动延期/放宽风险/扩大范围 | S8 |

同一 Q2/Q3/Q4 会话自带开始和结束只读 preflight/readback，不必为了这些附属动作另开 Q1；但不能为单独拿只读证据启用 Q2。不同级别会话先回收旧级别再开新级别，不常驻较低级等待。

### 3.2 每次会话的状态机与快照

所有时刻记录 UTC wall time 与 monotonic interval（重启后 monotonic epoch 另起），禁止跨进程相减。

1. T0 `CLOSED_SNAPSHOT`：quarantine/control/native governor、scope-binding/pending摘要、配置trading flag、活动runner/PID、revision/loaded hashes、manifest/账户identity。凭证与订单敏感内容脱敏。
2. T1 `OPEN_REQUESTED`：冻结 run_id/Qn/expiry/symbols/actions/request预算/risk policy hash；审计历史隔离原因。批准范围来自已确认方案，不每步追问；native ban/pending恢复前提不是授权口号。
3. T2 `OPEN_EFFECTIVE`：读取 exact native enforcement 与 canonical runner 实际状态，而非只读配置文件。Q1确认orders仍禁用；Q2+先全部Paused，fresh preflight通过才激活冻结标的。若控制层写入但native未生效，不运行。
4. T3 `EVIDENCE_CAPTURED`：request/event IDs、计数、code/artifact/contract、期限，记录实际 venue response；不把 method return 当ACK。
5. T4 `REVOKE_REQUESTED`：先撤销新风险与排队候选许可，停止新Target/quote生产；保留受限cancel/close/readback能力，只用于本会话已归属对象。
6. T5 `REVOKE_EFFECTIVE`：native readback证明没有新risk permission、queued candidates已失效；在途未知保留；stop/撤单/必要收缩有deadline。
7. T6 `TERMINAL_OBSERVED`：同execution LiveNode中新的本地snapshot；NT原生signed远端readback单列；声明orders_open/positions_open/orders_inflight各自源。远端没有本地inflight概念时用native request/未决身份集合表示，不能伪称REST返回inflight=0。
8. T7 `RESTORED_CLOSED`：活动lease清空、config trading=false、quarantine网络许可关闭、native lease失效、进程/连接停机或只读已关闭、config非交易字段与原始摘要一致。实际读回确认后才标成功。

历史 `remote_state=UNKNOWN` 不覆盖。新记录是“某时间/某scope的current readback”，不能证明过去所有未知请求从未发生。

### 3.3 失败处理：不挂“等待授权”，也不带未回收状态推进

- 开启失败：至多一次受控开启尝试及一次只读状态核验；若本来不允许网络，核验仅本地；记录例如 `MANUAL_PENDING_UNRESOLVED`、`SCOPE_MIGRATION_REQUIRED`、`VENUE_418`、`ACTIVATION_NOT_EFFECTIVE`、`PREFLIGHT_FOREIGN_EXPOSURE`，撤回本次控制变化。能本地修复则继续Q0施工，不重复探测、不换scope。
- 429：遵守 Retry-After/native cooldown，当前lease不自动延期。冷却长于剩余期限则结束场景并回收。418/manual或不明retry-after不做无限尝试。
- 回收失败：立刻撤销新增风险；只在既有owner和剩余合法预算中做一次有界recovery。记录未决order/position/request IDs和最后快照。不得清文件、强制释放reservation或开新scope。仍失败则停止后续真实阶段，升级具体人工处置；允许保全证据/离线分析，不把阶段标PASS。
- supervisor kill/主机断电：持久lease有绝对expiry；native发送前核验、重启默认Paused。活动进程死亡后不承诺能自动清仓，残余由canonical恢复进入Recovery，再native对账。
- 真实事件没发生：`PARTIAL_NO_FILL/NO_CLOSE/NO_REVERSAL_EVENT`，下一轮有界场景必须重新开启并preflight，不保留交易开关等市场。该观察不是策略失败，也不是能力Production PASS。
- native已知旧pending无法安全迁移：明确报告哪个文件schema/请求/终态缺失以及为何原生recovery不足；这是安全事实阻塞，不是“缺授权”。

## 4. 构建批次规划

### 4.1 目标批次：两个集成批次、四次 release 产物构建

| 批次 | NT wheel | Lattice PyO3 | 选择理由与验证 |
|---|---|---|---|
| B1 安全基础 | 1次：账户事实/continuous cut、income分页/校时、activation enforcement、HTTP调度/outcome、必要close wire | 1次：MMRS cashflow/full restore、close contract、SIM markout/有界观测、PyO3 wires | 同属“允许真实风险前的账户/执行安全合同”，相互依赖；先各模块测试再冻结，不按每项单独wheel |
| B2 报价/微结构 | 1次：L2 native hook、quality/连续性失效传播及必要binding | 1次：Target-relative/零目标/信号evaluation time、L2结果、降级、close scheduler决策、组合版本 | 同属完整报价决策合同；与B1分开，避免把L2实验延误安全基础Q1 |

预计：**NT wheel 2次 + Lattice release 2次 = 4次**；是计划目标，不是保证零返工。单独源测试/`cargo check`不算release构建；Python-only S0/S4/caller修复不重建native。若B2 native hook能完全复用现有真实接口并在B1前证明，合并NT输入可降为NT 1次，但不得仅为省编译把未经验证L2改动塞入B1。

### 4.2 每批构建门禁

1. 源码审计/依赖修复、RED/GREEN、字段单位/兼容测试全过；冻结parent/vendor提交、manifest/hash，确认没有未结束子代写文件。
2. 构建前核验原进程/lock/磁盘，既有target/profile，不并发启动第二轮。当前6GiB不当作足够；通过已有产物和历史峰值估算最大临时开销+wheel+恢复证据headroom，不足则先按授权清旧debug/旧wheel/cache，保留canonical release/源码/evidence；禁止cargo clean全target。
3. 沿用 `tools/build_native_incremental.sh` 的target/toolchain/features合同；先审查其实际packaging source指向和alias替换原子性再使用。它当前lattice分支会直接cp alias、NT分支仅build，不可误称完成安装。必要脚本修复是单独Python/shell控制任务，不凭脚本名推断。
4. NT完整facade wheel按当前 `tools/package_nt_candidate.py` 和baseline核验，不重复M1a历史“只含extension缺Python facade”。新dist使用独立batch目录，不覆盖历史wheel。
5. canonical venv安装，记录真实exit code；实际import `nautilus_trader._libnautilus` 和 `lattice_py`，核验路径/hash、必要符号和实际语义。先把待验alias写临时文件，再原子替换；不把旧进程已映射so当成新加载。
6. 现有安全suite保持通过，新contract tests逐项跑；完整Python caller、Rust workspace/受影响vendor scope、fmt/clippy/compileall/diff-check按实际结果报告。历史失败无独立baseline对照不得称pre-existing。
7. 两个包都加载匹配后才启动Q1；一包装载失败保持交易关闭，不回滚伪装通过。修复包装可不重编译；native语义缺陷需受控增量修复批次。
8. 更新 `LATTICE_BUILD_BASELINE.md` 当前promotion：输入revision、产物hash/路径、安装/加载测试、性能/Production边界。旧段落和receipt保留。

可执行本地测试入口示例（未来执行，不在本轮运行）：
```
PYTHONPATH=target/release .venv-nt-wheel/bin/python -m pytest -q tests/test_m1a_no_rest_admission.py tests/test_m1a_frequency_contract.py tests/test_m1d_canonical_batch_gap.py
cargo test -p lattice-adapter --test maker_close
cargo test -p lattice-adapter --test target_inventory
PYTHONPATH=target/release .venv-nt-wheel/bin/python -m pytest -q tests
```
NT、MMRS、SIM scoped命令以各Cargo.toml真实package/feature确定，执行前读取，不猜package名；NT完整HTTP必须沿用M1a确有执行child的test target。未新增的测试文件是本计划待创建项，不可提前报告存在/通过。

### 4.3 构建后验收不混批

B1验证重点：M1a全安全回归、账户delta coverage、income/保护restore、HTTP同scope/unsent/pending、close mapping、SIM horizons、activation expiry/回收。B2验证重点：B1不回归、Target-relative符号/单位、零目标、OFI当前时间、L2quality、final BBO、close调度与共享组合准入。Q1分别给batch和subtask IDs，不因同批构建把子任务验收合成一个布尔值。

## 5. 冲突检查

| 任务对/冲突 | 解决方式与不可违反的边界 |
|---|---|
| M1a闭合 vs continuous account delta | M1a原receipt不改；新ACCOUNT_FACT_CUT另立验收；未覆盖delta仍NOT_READY |
| S1 income vs S3 HTTP vs S5 L2 修改NT | execution/cache/http由NT单integrator串行合入；B1冻结后B2从已提交B1基线做，不在构建时改输入 |
| S1保护权益 vs S5 Target/scale | 同一EQUITY_CUT含equity/UPL/free/observed时点；不同用途字段显式命名，不用free collateral替equity |
| Target=0 vs旧ReduceOnly | V2显式valid-neutral，与expired/paused分开；旧V1保留可识别状态，不静默全局改含义 |
| 自然换向 vs旧flat-before-reversal | 只替换V2政策；旧订单slot、reservation终态纪律保留；gross上界不以net相抵 |
| S4去跨标的拒绝 vs共享风险安全 | 删错误的blanket guard，不删风险准入；owned/foreign/unknown分别处理；S7真实证明 |
| close scheduler vsopening batch/native market exit | exact PositionId、action role、同一原close reservation；stop停止新opening并协调已有close，避免双平 |
| M1d优先级 vs429/418 | 调度优先不绕provider ban；留reserve不制造venue额外quota；pending持久化不删 |
| L2 fallback vs第二本簿 | NT唯一簿；typed native view/quality；无合法hook则升级，不Python处理delta |
| trade-flow vsbook OFI | 字段名、单位、窗口、quality分开，不能同名替换；stale用evaluation time |
| S2 attribution vs hotpath/风险owner | SIM保持指标owner；单向bounded证据队列，worker不改风险；关键证据不可静默丢弃 |
| Q1 vsclose/历史foreign仓位 | 只读不能清理；超出归属需人工决策；新readback不改历史UNKNOWN |
| 构建节约 vs阶段Production | 两出口状态+共享会话子receipt；不把source完成冒充交付，不为每task独立wheel |
| S0 supervisor vs真实native fence | Python开关只是请求；只有native有效状态能证明权限生效/撤销；finally不是崩溃安全 |
| same app/lattice_live.py多任务 | 父单writer，按S1→S2→S3→S4→S5顺序接入；子代精确文件独占，不同时提交该文件 |

## 6. 升级条件

不因普通施工步骤重复问确认；满足门禁即继续。只有以下明确情形停止受影响的真实路径并请求人工决策：

1. native readback发现foreign/unowned订单/仓位、账户/持仓模式与合同不符。报告原始native身份和scope、可保守风险上界、为何不能自行处置；不得擅自cancel/flatten。
2. 历史manual/418/unknown pending无法通过审计迁移+原native只读恢复安全解释。报告已尝试路径、原生拒绝码、必须缺失的事实/账户侧操作；不得删除隔离状态。
3. 回收后native仍有新增风险许可、无从确认进程终止、未知在途或残余敞口无法在合法预算内收敛。停止下一会话，不以本地配置false冒充回收成功。
4. NT无法提供Rust owner内合法数据hook、必要账户delta缺原生事实、或close执行语义无法在现有adapter证明。先列至少一个已验证的架构内方案及编译/API/行为反证，再提出最小扩展；不引入第二簿/账本/限流器。
5. 必须新增实际转账、改变杠杆/持仓模式、提高风险硬限、允许非post-only正常entry、操作foreign资产才可继续。既有实施授权不等于这些动作获准。
6. 只有扩大slippage/放松止损/移除fail-closed才能完成运行。报告风险/代价/候选方案，保持关闭，不凑PASS。
7. 本地性能门槛确实无法在既有架构满足且需改变hotpath语言/owner模型。先给profile和内存/队列证据，不以“Python慢”作推断。
8. 凭证缺失/被拒、IP白名单不符、账户API权限不足。只报告脱敏错误与所需账户侧修复；不得猜凭证或旁路来源。
9. 磁盘不足且授权范围内无安全可清理内容。给可用空间、增量峰值证据、保留清单与所需容量，不全target清理。

普通编译错误、合同字段不一致、本地测试失败、caller漏接线属于架构内修复，不自动升级人工。安全前置失败时可继续Q0独立工作，但阶段交付状态如实停在具体谓词，不能称整套方案完成。

## 7. 风险与未决项

1. **native L2 hook真实可用性**：尚未实现；B2前必须有同owner编译级证明。增量簿由NT维护不可动摇。
2. **账户连续cut范围**：first submit可用不等于长运行可用；非空订单/仓位delta、funding/fee/foreign、重连顺序可能扩大NT工作量，需范围矩阵。
3. **非零现金流Production证据**：不主动转账；没有自然事件则保留未实证标记。不能为满足“每阶段Production”制造资金动作或伪造事实。
4. **真实close/换向的市场事件依赖**：不强制成交；bounded尝试可无fill。无事件时不能宣称闭合，也不能无限维持lease。
5. **报价/方向未校准**：gamma/kappa/observed-bar方向和V2尺度接线不等于盈利或校准；M6报告须保留该性质，风险边界不依赖获利假设。
6. **raw account余额与equity/UPL口径**：当前不同caller存在口径差；S1定合同前不能直接共用同名balance值。
7. **Hedge双腿重叠**：允许风险内重叠不保证经济性；funding/手续费/gross margin按两腿计入，不以净仓掩盖成本。
8. **共享出口覆盖**：M1a证明一个persisted base绑定scope，不是hostwide/跨机器保证。其他进程/机器同出口会影响限流；S3必须盘点本机相关caller和明确未覆盖外部共享，不宣称控制所有公网egress。
9. **远端三零的能力边界**：远端orders/positions与本地inflight不同概念；查询不是远端原子快照；必须给时间跨度和覆盖范围。
10. **安全持久化的代价**：fsync和跨进程锁不能为快而删除；worker化、批次化、串行scope设计须用真实profile和崩溃一致性证明。
11. **已有supervisor可靠性不足**：finally/communicate/sanitization只是现状，S0/S3后才有健壮生效与回收证据；不能直接拿旧脚本开启交易。
12. **构建四次目标的偏差**：新NT wire/ABI错误可能要求增量修复，必须记录原因与新增batch；不为了守次数跳过必要重编译，也不因Python改动重编译NT。
13. **24h资源门槛是新验收要求**：未实测，不是当前系统性能承诺；失败保留原记录并优化后新轮验收。
14. **历史UNKNOWN与现在CLEAN并存**：保留原历史事件，current remote observation只代表其时间/scope；禁止覆盖历史证据。

### 完成定义

只有source/owner/caller、实际加载产物、对应真实Q级谓词和回收恢复均有可读回的当前证据，子项才标DELIVERED。最终M1a保持原LOCAL PASS；M1b–M8按独立证据矩阵报告，任何缺失真实事件、失败回收、未解决安全谓词都保留PARTIAL/BLOCKED及精确原因。方案完成不是代码完成，测试数和构建成功均不替代上述交付。
