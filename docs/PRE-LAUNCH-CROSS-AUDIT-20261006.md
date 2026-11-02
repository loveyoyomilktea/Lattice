# Lattice 上线前交叉审计报告

evidence_class=HISTORICAL_ONLY
source_revision=6de5fa69465243cdd25b210da7c458f74d6c5344
worktree_revision=331d9357f305372c9fddc3909146620a58c72eba
runtime_verified=false
superseded_by=docs/CURRENT-PROJECT-STATUS-20261008.md

审计日期：2026-10-06（系统会话日期）  
审计基准 HEAD：`6de5fa69465243cdd25b210da7c458f74d6c5344`  
工作区：审计开始时干净  
范围：用户提供的《LATTICE 项目全貌 README》与 Binance 个人账户 U 本位 Maker 自查清单，对照当前 clean-room 仓库源码、配置结构、测试、权威进度文件及已有运行 receipts。  
审计类型：静态源码/文档与既有证据交叉审查；本次未连接 Binance、未使用凭证、未发送请求或订单。

## 1. 总体裁决

**上线结论：BLOCKED / NOT READY。** 不批准 Production，也不批准把当前构建作为自动报价系统投入 Testnet 长时间运行。本次没有新的交易授权或 Testnet 运行。

**当前可支持的最强结论：** clean-room 本地回归通过；canonical bounded Testnet 的若干只读、拒单观察、重连和单次 Maker no-fill/cancel 证据存在。但最新两周期稳定性 attempt 以 `FAIL_CLOSED_TESTNET_ORDER_LIFECYCLE_STABILITY_INCOMPLETE_NO_FILL` 结束：配置两周期，实际完成 0 周期，未成交、未 flatten、未完成持仓后观察；exit 1。远端独立 readback 零挂单/零仓位是清洁终态证据，不会把稳定性失败升级为 PASS。

权威阶段仍是 P8，P9 参数校准 pending，P10 正式阶段 pending，订单门禁 `CLOSED`，Production `NOT_READY`。P10 本地运维准备为 `PASS_LOCAL_PREPARATION_ONLY`，不等于部署、Testnet、Production 或正式阶段通过。最新 Testnet stability receipt 是 `evidence/P9-Stability-20261006-no-fill-fail-closed.json`，它记录的 exercised code revision 与 metadata HEAD 不同；历史 receipts 不自动代表当前 HEAD。P10 receipt 的 exercised code 为 `7be1805c751f361309837227fec462a64719686c`，当前 HEAD `6de5fa6...` 主要增加证据/状态记录；两者不可混称为同 revision 运行。

本次可复现实测：`.venv-nt-wheel/bin/python -m pytest -q`，结果 `145 passed in 14.34s`，exit 0。该结果是当前工作树本地测试，不是 Testnet/Production 证据。

## 2. 裁决口径

- **PASS（限定范围）**：当前可核查测试或 receipt 明确覆盖该能力，仅表示所注明的 Local / Testnet observation / read-only 范围。
- **PARTIAL**：有 owner/API/配置/局部 caller 或有限运行观察，但缺完整链路、持续运行或独立证据。
- **BLOCKED**：关键能力缺失、正式 gate 未通过、失败/不完整证据，或无法证明安全运行。
- **NOT VERIFIED**：本次无充分源码/测试/运行证据；不等同于断言功能绝对不存在。
- **N/A / NOT APPLICABLE**：按清单或数据条件不适用，例如没有成交时成交归因字段不得填造数值。

源码存在、API 可导入、局部单测通过、只读网络证据、实际 Testnet 订单证据、生产证据是不同等级，不相互晋级。清单所称“Binance 官方”按用户提供的操作清单审查；本报告未逐项向 Binance 当前官方规则页独立复核，因此不把该称谓当作来源验证结论。

## 3. 架构与全貌交叉审查

| 项目全貌要求 | 结论 | 依据与边界 |
|---|---|---|
| 唯一 canonical 路径 RuntimeUniverse → admission → NT LiveNode/Data/Execution → reconciliation/readback | PARTIAL，路径存在；整体运行 gate BLOCKED | `app/lattice_live.py` 声明唯一入口，NT builder、admission 和 reconciliation 代码可见；最新 Testnet stability 未完成。`docs/PHASE-PROGRESS.md` 与 `evidence/PHASE-PROGRESS.json` 保持 CLOSED/NOT_READY。 |
| 唯一 owner、原生优先、无重复状态源 | PARTIAL | `docs/OWNER-CALLER-MATRIX.md` 标出 NT Cache/Portfolio、RuntimeUniverse 与 MMRS/SIM owner；也明示 M1 CacheDatabase load/save 未运行、M8 admission caller pending、M9 NT Portfolio projection 未接、Microprice 无 pinned native API。不得将全部 32 项写作已接线。 |
| Rust 核心，Python 仅 PyO3 wire/orchestration | PARTIAL / 需架构收敛 | Rust crates 承载 Runtime/adapters/PyO3 功能；但 canonical 生命周期与 Binance caller、配置解析、运行协调主要仍在 `app/lattice_live.py`。按给定原则，Python 当前不只是配置加载、receipt 序列化和薄 wire；应列为架构偏差核查项，不能凭 Rust 库存在判 PASS。 |
| NT 10 项执行骨架全部接线 | PARTIAL | Binance NT Data/ExecutionClient、Strategy callbacks、风险引擎配置、reconciliation、socket reconnect 有局部证据；CacheDatabase 实际连接/保存恢复、RiskEngine 限速语义、持久化重启恢复、完整活动订单恢复等未由当前 receipts 证实。 |
| MMRS 13 项按需接线 | PARTIAL | A&S 默认 quote owner、OBI、trade-flow OFI、AdaptiveSpread、VPIN、CircuitBreaker 等有本地 owner/parity 证据。P7 breaker permission 是本地 wiring，尚未接入实时 quote/order 权限的 Testnet/Production 运行。GLFT/A&S 四层报价合成及真实策略默认运行没有完整实盘证据；book-snapshot OFI 与 microprice blocked；组合风险多个模块仍为 research/observation-only。 |
| SIM 仅归因 | PARTIAL | SIM `metrics-engine` quote/fill bridge 有 Rust/PyO3 和本地 typed cohort；Testnet 实际最新 cohort 无 fill/PositionClosed，相关 fee、realized PnL、execution deviation 为 `NOT_APPLICABLE_NO_FILL`。Paper/Shadow 成交归因不应宣称完成。 |
| Lattice 白名单 7 项 | PARTIAL | RuntimeUniverse/admission、限额及本地 watchdog/receipt 存在；热增删、统一报价路由/状态控制、跨重启持久态、外部审计告警和完整交易所规则覆盖未形成上线证据。 |
| 同一应用代码路径、Testnet/Production 仅配置环境差异 | BLOCKED | 当前 `load_config` 只允许下单生命周期 TESTNET；`run_order_lifecycle` 的 Binance clients 硬编码 `BinanceEnvironment.TESTNET`。Production service/canary 未实现，配置虽区分 endpoint，但同一交易订单路径未证明支持 Production。见 `app/lattice_live.py:469-472, 1419-1484, 2130-2156`；`docs/P10-LOCAL-OPERATIONS.md`。 |
| Production readiness | BLOCKED | 无独立 Production 授权、真实 IAM/egress/账户隔离、部署、canary、外部告警、独立生产评审；生产配置未可用验证。P10 receipt 明确 NOT_READY。 |

### 关键能力边界

| 全貌能力域 | 状态 | 审计意见 |
|---|---|---|
| 市场数据、订阅和 callback | PASS_TESTNET_READONLY（有限）；稳定性 PARTIAL | 当前及历史只读 callback receipt 证明真实行情事件经过 NT callback；不代表增量 order book sequence gap 检查、行情 stale 自动停报、乱序恢复等已实现。清单里的 snapshot+diff 连续性校验未见 Lattice caller 证据。 |
| Maker-only entry / flatten 例外 | PASS_TESTNET_OBSERVATION（有限） | 代码 entry LIMIT `post_only=true, reduce_only=false`；flatten MARKET `reduce_only=true`；本地测试检查语义。Binance `-5022` post-only rejection 与 `-2022` reduce-only 无仓拒单有 observation receipt。没有成交的最新 lifecycle 不证明 flatten 成功；紧急 stop 行为还需独立场景。 |
| admission / 最低名义金额 / 交易规则 | PARTIAL | Rust admission 检查 price/step/min notional/max notional、position/pending exposure；生命周期从 NT metadata/native position-risk 查询输入规则，项目 min 10 USDT 双检查可见。未证明覆盖 Binance 全部订单过滤器、动态价格保护、margin/leverage/资金费率。 |
| 风控链路 | PARTIAL | MMRS RiskLimits/CircuitBreaker/组合风险等存在本地组合和研究证据；只有 CircuitBreaker 本地 permission wire；未证明六层均在实时下单前按序实际仲裁。NT RiskEngine 配置存在，不等于 max order rate、账户资金/维持保证金报警、日亏/回撤策略门禁全接通。 |
| 归因 | PARTIAL / 当前样本 N/A | owner 边界清楚，但最新订单零成交；不得把 SIM 的零初始值当作有效收益/markout 样本。maker price deviation 与 adverse selection 应分别报表，现有 owner 划分支持语义区分，需真实 fill cohort 验证。 |

## 4. Binance 做市自查清单逐项裁决

### 4.1 账户与权限

| 检查项 | 裁决 | 当前证据/缺口 |
|---|---|---|
| 地区可用性、U 本位功能合规 | NOT VERIFIED | 需账户持有人按所在地/账户资格确认；代码无法证明。 |
| API 权限最小化、关闭提现 | NOT VERIFIED | 配置 schema 仅有 key/secret，无权限 introspection 或权限审计 receipt。必须在 Binance 控制台确认只读/合约交易所需权限、withdraw 禁用。 |
| IP 白名单、固定出口 IP | NOT VERIFIED | 仓库/receipt 无服务器出口 IP 和 Key 白名单核验。 |
| Secret 安全存放与日志脱敏 | BLOCKED / 不可上线 | 结构上允许 local config credentials；Testnet config 被 gitignore 且 mode 600 的历史状态有记录，但代码 schema 本身不限制权限/密钥管理，不证明生产 Secret manager、轮换、日志扫描。当前本机私有 config 只检查存在性与权限，不读取或回显秘密。本报告不要求分享凭证。 |
| Key 轮换/紧急禁用 | NOT VERIFIED | 无轮换演练或禁用流程 evidence。 |
| 合约/持仓/保证金模式一致 | PARTIAL | HEDGE/NETTING 映射 NT OMS config，最近 receipt 记录无模式 mismatch；缺真实账户设置独立审核、逐 symbol leverage/margin mode 和双向/单向仓语义验证。 |
| 禁止误操作非目标账户/交易对/环境 | PARTIAL | endpoint 与 environment 强校验、RuntimeUniverse、显式 symbol 有助 fail-closed；但配置允许的 Production 路径/账号身份隔离无运行证据。 |

### 4.2 行情与 WebSocket

| 检查项 | 裁决 | 当前证据/缺口 |
|---|---|---|
| WebSocket 主行情、REST 不轮询盘口 | PARTIAL | NT Binance DataClient 实际行情 callback 有 Testnet 只读证据；本次未审完整 NT 内部行情请求频率与全系统 REST 用量。 |
| 快照+增量本地簿及连续序列校验 | NOT VERIFIED | NT DataTester manage_book 和 OrderBook callbacks 存在；Lattice receipt 没有 Binance update-id 连续性/重建故障注入验收。 |
| 断档/延迟/乱序/异常盘口停报并重同步 | NOT VERIFIED | 未见 Lattice 当前 freshness/sequence gate 和可核验的故障注入证据。 |
| 行情陈旧阈值拒绝新单 | BLOCKED | 有 bounded lifecycle 超时，不等同 quote-age cutoff。订单在 `on_quote` 触发且未发现独立 stale-age admission gate。 |
| 心跳、断线、重复消息、重连订阅恢复 | PARTIAL | Testnet market/user stream 的有限 reconnect receipt 显示两 endpoint CONNECTED→DISCONNECTED→CONNECTED，且当时活动仓位后单次 reduce-only flatten；没有完整重复消息/心跳/长时间测试。 |
| 重连先行情/账户/未成交订单/仓位对账再报价 | PARTIAL | NT startup reconciliation、fresh preflight 和独立 readback 有证据，P6 reconnect 后 flatten 有条件；尚无证明重连后所有状态对账完成前系统禁止普通报价的完整运行态 gate 与当前 HEAD 新 receipt。 |
| 多品种订阅/重连/订阅退订统一调度 | PARTIAL | P5 只读多标的隔离观察通过；无连接/订阅动作全局调度器或风暴容量测试 evidence。 |

### 4.3 订单状态机

| 检查项 | 裁决 | 当前证据/缺口 |
|---|---|---|
| 可追踪唯一 clientOrderId | PARTIAL | NT 提交/事件记录 clientOrderId；生命周期策略自有 id 固定为 `LATTICE-ORDER-001`，交易所实际生成 ID 的唯一性/策略、symbol、方向和批次编码规则未见证明。 |
| 全部订单状态覆盖及未知态对账 | PARTIAL | submitted/accepted/filled/canceled/expired/rejected/denied 有 callback；UNKNOWN_PENDING_RECONCILIATION 及断线/超时状态转移的穷尽测试未证明。 |
| 下单超时不重发、先查询确认 | PARTIAL | 当前 bounded entry timeout 执行 cancel 并等待回调；显式 no retry 测试存在。网络层“请求超时但实际受理”的权威订单查询及幂等恢复没有单独证明。 |
| 撤单超时不假设成功 | PARTIAL | 回调才 terminalize，final independent readback；无撤单响应丢失/仍有效故障注入 receipt。 |
| 部分成交重算剩余量并清实际成交 | PASS_LOCAL_MOCK / PARTIAL_RUNTIME | 本地 deterministic mock 覆盖 partial entry 按实际量 flatten；Testnet 最新运行无 fill，部分成交线上路径未验证。 |
| 拒单分类、禁止无意义重试 | PASS_LOCAL + TESTNET_OBSERVATION | 本地拒单回归 no blind retry；Testnet post-only/reduce-only provider code 观察且清洁 readback。其他精度/名义/价格保护错误分类未完整覆盖。 |
| 重启后从交易所状态恢复而非仅内存 | BLOCKED | NT Cache persistence 只有 factory/config wiring，实际数据库 load/save 未运行（M1）；restart recovery + open-order/position hydration/ownership 无通过 evidence。 |

### 4.4 Maker 报价逻辑

| 检查项 | 裁决 | 当前证据/缺口 |
|---|---|---|
| 下单规则确保不主动吃单，post-only | PASS_TESTNET_OBSERVATION（有限） | entry 明确 `post_only=true`，真实 crossing rejection -5022 被观察；正常报价模型到订单价格完整集成仍未证明。 |
| tick/step/min qty/min notional 全校验 | PARTIAL | admission 代码校验若干规则，NT instrument metadata；没看到全部 Binance filters 与 price/quantity rounding 边界矩阵当前 HEAD 运行报告。 |
| 最小改价幅度，避免无意义撤挂 | NOT VERIFIED | 无报价循环/最小 reprice threshold 的接线与证据。 |
| 最短挂单时间 | PARTIAL | lifecycle timeout 存在，不等同正常策略订单 minimum resting time；没有正式报价订单证据。 |
| 撤挂冷却/合并窗口 | BLOCKED | 全局/每标的改单撤挂限速与合并机制未发现实现/测试证据。 |
| 活跃/单边订单/待处理请求数量上限 | NOT VERIFIED | 风险 admission 有总 notional，未见该类订单计数硬上限和并发 in-flight guard 的完整证明。 |
| 连续拒单/延迟/状态不一致自动暂停 symbol | PARTIAL | admission/rejection fail-closed 的局部流程存在；symbol级 NORMAL/DEGRADED/CANCEL_ONLY/PAUSED 状态机和触发阈值未证明。 |
| 正常/降频/仅撤单/暂停状态 | BLOCKED | 未找到完整运行态报价模式切换实现及 Testnet fault evidence。 |

### 4.5 库存与风险控制

| 检查项 | 裁决 | 当前证据/缺口 |
|---|---|---|
| 净持仓、单边、未成交挂单敞口上限 | PARTIAL | Rust admission 接收当前/待处理 notional 和 max；未证明 position-side、所有 symbol 汇总、订单状态竞态和实际 strategy caller 全覆盖。 |
| 成交回报实时反馈报价/规模 | BLOCKED | 成交/PyO3/SIM bridge wired，但 MMRS quote signal/size 与实时 NT Portfolio 的闭环未证明，P8 成交样本仍为零。 |
| 保证金/可用余额/维持保证金预警 | NOT VERIFIED | AccountState 有限观察，不见阈值监控、触发告警和仓位行动证据。 |
| 资金费率/基差/波动/流动性恶化调整或停机 | NOT VERIFIED | 没有完整 canonical caller/风险策略和故障测试证据。 |
| 日亏/最大回撤/异常成交熔断 | PARTIAL | MMRS DrawdownTracker/CircuitBreaker 有本地 owner parity，P7 本地 permission wiring；缺实时权益输入、跨日窗口、成交损失触发后停止新单的 Testnet caller evidence。 |
| 熔断停止新单并处理挂单 | BLOCKED | 本地模型允许 reduce-only 例外，但没有运行态 Testnet 风险熔断后的撤单/清仓完整验证。 |
| 极端行情/跳空/流动性骤降压力测试 | NOT VERIFIED | 有 lifecycle deterministic mock，不是市场/行情压力测试或极端盘口压力证据。 |

### 4.6 限流与接口稳定性

| 检查项 | 裁决 | 当前证据/缺口 |
|---|---|---|
| 所有 REST、WS 管理、策略、运维统一全局限流 | BLOCKED | 当前 Lattice 树内无可证明的全局 limiter owner/caller/receipt；NT RiskEngine order-rate-limit 不能替代 Binance REST weight、WebSocket control 与多实例/脚本全局协调。 |
| 按 Key/账户/IP/endpoint 类别分层计数 | NOT VERIFIED | 无对应 telemetry 或限流状态。 |
| 下单/撤单/对账/查询优先级 | BLOCKED | 未见统一请求优先级/令牌预算或异常期间撤单与对账保留策略。 |
| 官方上限安全余量/容量测试 | NOT VERIFIED | 无负载、长期容量、权重余量证据。 |
| 429/418 立即抑制非关键请求并指数退避 | BLOCKED | 未见 Lattice 调度层明确实现或测试；未确认 NT adapter 的各类限流响应是否满足这一策略，不能假设。 |
| 禁止并发补偿重试 | PARTIAL | 生命周期订单层明确无盲目重试、局部 rejection 终态；HTTP/REST/连接恢复各调用方的并发退避未证明。 |
| 记录权重/动态降速 | NOT VERIFIED | 无响应权重采集与动态速率控制 evidence。 |
| 超时/5xx/签名/时钟/权限/参数错误分类 | PARTIAL | provider rejection 保存 reason；完整 HTTP transport error taxonomy 与不同处理路径没有当前完整测试矩阵。 |

### 4.7 时间、签名与可靠性

| 检查项 | 裁决 | 当前证据/缺口 |
|---|---|---|
| NTP 与交易所时差监控 | NOT VERIFIED | 无主机 NTP 健康/偏差 telemetry/报警证据。 |
| recvWindow/签名/排序真实环境验证 | PARTIAL | NT Binance 原生 signed read-only/Testnet 请求运行成功，证明特定调用成功；没有完整参数/时钟边界故障注入或生产验证。 |
| 关键状态幂等或可对账 | PARTIAL | RuntimeUniverse/NT cache/readback 有状态边界；取消/下单响应不确定性的跨进程幂等恢复未通过证明。 |
| 网络分区下本地/交易所状态分歧 | PARTIAL | reconciliation/readback 设计与只读运行证据；没有正在挂单时网络分区后禁止重复下单/恢复清理的当前完整故障演练。 |
| 重启后恢复订阅、加载配置、对账后安全启动 | BLOCKED | 配置/启动 fail-closed 有 local ops 测试，但 cache DB 实际 persistence、真实服务重启恢复未验证。 |
| 健康检查、守护、告警、资源监控 | PARTIAL | local heartbeat/watchdog、metrics 文件和 default-off systemd syntax check；服务未安装启用，外部 alert 未投递，磁盘/内存/服务重启与 graceful teardown NOT_VERIFIED。 |

### 4.8 上线前演练

| 检查项 | 裁决 | 当前证据/缺口 |
|---|---|---|
| 从测试/极小规模完整链路逐步验证 | PARTIAL | 有 Testnet bounded 小量单次 maker 生命周期；最新两周期 attempt failure；正式灰度/分阶段放量标准无验证。 |
| 断线、拒单、部分成交、撤单失败、重启、限流、极端波动演练 | PARTIAL / 大多缺失 | 断线和拒单有历史 Testnet observation；完整 fill/partial 在本地 mock；撤单失败、服务重启、429/418、极端波动未验证。 |
| 紧急停机：停策略/停新单/撤单/核对账户 | BLOCKED | Ops kill switch 对只读 runner 可阻止/停止；本地说明明确 watchdog 不做交易所 cleanup。生产/交易模式紧停及清理不能宣称可用。 |
| 演练日志、结果和修复记录 | PARTIAL | receipts 和 raw logs 有记录，旧 receipts 多数不绑定当前 HEAD；本审计将历史证据限制在历史 revision。 |
| 告警送达与去重分级 | NOT VERIFIED | external alert delivery 明确 false/unverified。 |

### 4.9 监控与审计

| 检查项 | 裁决 | 当前证据/缺口 |
|---|---|---|
| 交易运行核心指标看板 | BLOCKED | 当前 P10 只有本地 metrics.prom 文件，未被 scraper 接入；没有行情延迟、拒单率、撤单率、限流、订单、仓位、PnL、margin 综合看板。 |
| 报价决策输入/输出/原因审计 | PARTIAL | bounded lifecycle events/receipts 有序列；正常 quote decision 生产链路尚未运行，缺参数与归因样本。 |
| Secret/signature/账户敏感信息不入日志 | NOT VERIFIED | receipt 有脱敏/审计做法的部分证据；无端到端 secret scanner 和 live logs 独立复核。本审计避免读取/展示私密配置字段。 |
| 告警去重分级 | NOT VERIFIED | 未见实现或外部验证。 |
| 本地成交/订单/仓位与 Binance 核对 | PARTIAL | 特定 Testnet lifecycle 结束后的 NT reconciliation + 独立只读 readback 证明终态清洁；不是持续 periodic reconciliation/全量交易账本核对。 |

### 4.10 最后一道上线开关

| Gate | 裁决 | 当前情况 |
|---|---|---|
| 行情新鲜、order book 连续、用户数据流正常 | BLOCKED | 曾有 callback/reconnect 观察，但无 stale-age + book continuity 实时 gate 的完整证明。 |
| 账户/仓位/未成交单/近期成交四项对账 | PARTIAL | startup reconciliation 与远端订单/仓位 readback 有有限 evidence；近期成交与四项同一 preflight 证据不完整，fresh attempt 也必须逐次重做。 |
| 无未处理限流、拒单、断线、状态告警 | BLOCKED | 无全局限流/告警系统。 |
| 保证金、库存、活跃单数量在阈值内 | PARTIAL | notional admission 有局部证据；margin 和活跃订单计数硬门禁未验证。 |
| 紧急暂停/撤单开关及通知链路可用 | BLOCKED | local read-only kill switch PASS 不等价于交易模式 stop/cancel；外部通知没有证据。 |
| 低频低规模少 symbol 灰度与晋级 | BLOCKED | bounded single-symbol test 有过，最新 stability FAIL_CLOSED；没有自动报价灰度晋级验收。 |

## 5. 必须解决的上线阻断项

下列项目属于 Gate，不是建议。保持 `order_gate=CLOSED` 和 Production `NOT_READY`，直到各项按权威依赖顺序逐项关闭并绑定当前 exercised revision：

1. **权威状态冲突与证据重绑**：权威表 P8/P9/P10 与 receipt 最新内容保持一致；每个通过项绑定当前代码 revision、实际 runner、exit code、receipt 及适用环境。不要静默重编号或把 metadata commit 当作业务代码重跑。
2. **完成 canonical bounded lifecycle stability**：按既定 Testnet observation 规则记录真实 fill/no-fill/partial/rejection，不把 venue 是否成交设为预期结果。需要验证每种状态下终结回调、实际成交量风险、撤单/flatten、readback 和自治退出；最近运行只完成一次 no-fill entry cancel，稳定性 attempt FAILED，不能靠 readback clean 修复。
3. **正常报价策略真正接入唯一 canonical caller**：证实 MMRS quote/signal/spread 与 NT Portfolio/market data/六层 risk/admission 串联，CircuitBreaker 真实阻止新 maker 单。Microprice 若 pinned source 无 native API，继续 BLOCKED，不自行替代；未接入能力不得纳入生产策略。
4. **市场数据安全门禁**：明确并验证 stale threshold、WS/用户流健康、order book 序列连续性、断线立即停止新报价、恢复先 reconcile 再解冻；覆盖重复/乱序/断档和重新订阅故障注入。
5. **全局限流**：确定唯一 owner 覆盖所有 Binance REST 权重、下单/撤单、WebSocket 管理事件、账户/多策略/运维调用；实现并测试 429/418、权重观测、优先级、预算余量、指数退避和禁止并发补偿重试。未有证据前，按阻断处理。
6. **订单全生命周期与持久恢复**：实际 CacheDatabase load/save 或明确 approved NT persistence owner；验证请求超时已受理、撤单超时仍挂单、部分成交、重启、网络分区/晚到回报；启动门禁必须先恢复并核对远端订单/仓位后才能允许任何报价。
7. **风险门禁闭环**：逐项证明交易规则完整性、净/单边/挂单敞口、10 USDT floor、账户/margin/available balance、日亏/回撤、VPIN/流动性及 breaker 都被 canonical submit boundary 实际调用；触发后普通 entry 禁止、已有单按明确定义处理，reduce-only 清仓作为单独授权语义。
8. **真实应急停机与告警**：交易运行态 kill switch 测试停止新单并处理挂单/仓位，不猜 REST payload、不盲目重试；确认 service manager graceful stop、watchdog 与外部告警到达、分级去重。当前 watchdog 是本地只读合同，不负责 venue cleanup。
9. **安全与账户运维**：由账户持有人证明地区/账户模式、权限无提现、IP allowlist、固定出口、secret 管理/日志不泄漏、轮换/禁用演练。不得在报告或聊天中提供 Secret。
10. **部署/release/生产隔离**：构建可运行且可验证的 release baseline（当前候选不包含 runtime/vendor 内容、无 remote、remote sync 未验证）；完成真实服务部署、IAM/egress/account isolation、运行态 rollback、独立生产只读 canary 和独立评审。Production config 示例/本机文件本身不是生产 evidence。
11. **可观测性与稳定性基线**：建立运行态行情延迟、连接、订单/撤单/拒单/限流、库存、未实现损益、margin、资源、对账告警，并验证通知接收；建立足够长的 Paper/Shadow 分层校准样本与 fee-adjusted 指标。P9 参数校准未完成。

## 6. 证据索引与强度

- 当前权威进度：`docs/PHASE-PROGRESS.md`、`evidence/PHASE-PROGRESS.json`、`evidence/TASK-MATRIX.json`。
- Owner/caller 矩阵：`docs/OWNER-CALLER-MATRIX.md`。文件头部记录的 exercised code revision 较旧，使用时必须核对 receipt 与实际源码，不单独作为当前 HEAD 运行证据。
- 当前交接及正式边界：`docs/CLEAN-ROOM-HANDOFF.md`，尤其 P10 本地准备段及历史 receipt revision 边界。
- 最新 Testnet stability 失败：`evidence/P9-Stability-20261006-no-fill-fail-closed.json`。主要字段：2 cycles configured、0 completed、entry submitted/no fill/terminal、flatten false、`full_stability_pass=false`、exit 1、independent remote readback 0 order/0 position。
- P8 Testnet no-fill cohort：`evidence/P8-Paper-Shadow-Attribution-20261006-orderfilled-positionclosed-cohort.json`。单次 post-only entry 接受后取消；无成交，不提供成交归因样本。
- Post-only / reduce-only 拒单观察：`evidence/P4-Testnet-Provider-Rejection-Observation-20261003.json`，历史 exercised revision，不可冒充当前 HEAD 新运行。
- P10 本地准备：`evidence/P10-Local-Release-Ops-Preparation-20261006.json`；其 own receipt 表明 offline/local-only、orders 0、network false、Production NOT_READY、正式 P10 PENDING。并且它报告先前 receipts 70/70 不匹配该次 exercised code revision。
- 运行运维缺口：`docs/P10-LOCAL-OPERATIONS.md`，说明 systemd 候选未启用、无外部告警、真实服务停机/回滚及 production deployment 未验证。
- build/runtime 身份：`LATTICE_BUILD_BASELINE.md`；必须区分 NT source checkout revision、加载 wheel source revision 与 Lattice PyO3 artifact，禁止仅凭源码 API 宣称已加载运行。

## 7. 本次审计执行记录

- `git rev-parse HEAD`: `6de5fa69465243cdd25b210da7c458f74d6c5344`。
- `git status --short`: 空（审计开始时）。
- vendor submodules：NT `9a34c92e8db532a0f463a76c0d65580ea8a4881a`；MMRS `36899f3e910997400bc95c3a8f3606776c002fbe`；SIM `ca9fe4c1dd0b14587e0658ad23d41b7ba836d447`。
- `git remote -v`: 未配置 remote；本地/远端同步无法验证。
- `.venv-nt-wheel/bin/python -m pytest -q`: `145 passed in 14.34s`, exit 0。
- 未发起网络请求、未启动 Testnet/Production、未提交/撤销订单、未读取或输出 API Secret。

**最终判定：禁止 Production 上线；禁止把系统标记为完整做市就绪。保留 order gate CLOSED、Production NOT_READY。** 当前证据仅支持继续 clean-room、本地和明确 bounded 的后续验证；后续必须遵循仓库单项推进和权威计划，不因本报告批量改状态。
