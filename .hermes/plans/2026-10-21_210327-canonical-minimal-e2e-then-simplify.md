# LATTICE 最小主链端到端验证与验证后精简施工方案

> **For Hermes:** 执行时逐项核对本方案及实际文件；子任务只按精确文件独占分工。当前为方案交付，不执行施工。任何执行技能不得扩大本文授权或绕过冲突。

**Goal:** 在唯一 canonical 链路完成单个 config 初始化 TradFi 标的的真实行情→报价→风险→订单→成交→归因→回收；取得证据后才精简。

**Architecture:** RuntimeUniverse → admission → NT LiveNode/Data/Execution → reconciliation。NT/Cache 独占市场、账户、订单、成交和仓位事实；现有策略只产生 intent/风险判断，归因从 NT 权威成交派生。不存在验证专用 runner、影子行情、独立下单、独立 REST 清理或新成交身份账本。

**Tech Stack:** 当前 NT、MMRS、SIM、现有 Lattice Rust/PyO3 与 canonical Python caller。

## 0. 基准、范围和必须先解决的冲突

规划基准主仓 `05dc6405055fec9f858197ace28c2f611f38ab74`；NT `fd0497a61800361870cd35b024ae262320da6a1f`；MMRS `de78af6bb302b3b23289ae0f2ec88098ebca9d0f`；SIM `71c83b0bf4f7555300fe1e0780facc7989c81810`。行号仅用于定位，执行时以函数为准。

本轮 Production 授权已存在，但本次只出方案。它不是已经执行的 OPEN_EFFECTIVE，也不是修改 quarantine 的指令。只允许单标的、一次有界生命周期及其必要回收；不扩大为多币、换向、长运行。阶段一真实成交和归因成功且回收成功后才允许阶段二施工。

只读查得 `config/production.json`：trading_enabled=false；strategy_mode=CONTINUOUS_MAKER；opening_policy.version=OPENING_TARGET_V2；runtime.max_runtime_secs=4200；quarantine clearance=NOT_GRANTED、network_requests_permitted=false。4200 秒为现存上限，不是本轮运行时长目标。

初始化允许集合 S0 原样冻结（30 个）：SPYUSDT、QQQUSDT、IWMUSDT、AAPLUSDT、MSFTUSDT、NVDAUSDT、AMZNUSDT、GOOGLUSDT、METAUSDT、TSLAUSDT、JPMUSDT、HK0700USDT、HK1810USDT、HK0992USDT、BYDUSDT、KODEX200USDT、SAMSUNGUSDT、SKHYNIXUSDT、HYUNDAIUSDT、NAVERUSDT、EWJUSDT、SONYUSDT、STXXUSDT、ASMLUSDT、EWTUSDT、TSMUSDT、XAUUSDT、XAGUSDT、CLUSDT、BZUSDT。

计划使用 SPYUSDT 作为唯一活动候选 S1={SPYUSDT}，通过现有 `--initial-active-symbols`/RuntimeUniverse 选活；不改 config.symbols、不热增删、不自动换币。若该标的不可交易/规格不满足/市场关闭，则本轮无订单结束，不替换。S0 是允许初始化集合，S1 是唯一交易活动集合；初始化其他配置上下文不得产生其他标的报价 intent 或订单。账户级风险/readback 仍全账户读取，不按单币掩盖外部敞口。

### 0.1 当前方案不是无条件可执行：四个精确冲突

| 编号 | 源码事实 | 与本轮限制的冲突 | 可选处理；当前不擅自选择 |
|---|---|---|---|
| C1 连续保护输入 | `app/lattice_live.py::_consume_protection_account_cut` 要求 no_late_arrivals_proof、no_inflight_proof=true 和 equity_cut_time；NT `futures/execution.rs::reported_financing_account` 明确发布两个 false，且无 equity-cut producer | 接线不能把不存在的事实变成 true；本轮禁止 continuous prefix、新逻辑、新合同 | 若已有同一 canonical 路径、同一策略语义且满足当前风险要求的原生事实入口，可证明后直接接；目前未找到。否则保留关闭，记录“范围内无法接通”；另一选项需用户明确改变现有保护判据/接受较弱当前状态语义，属于范围变更，不在本方案执行项。不得把旧 V1 切换当接线 |
| C2 缺既有 caller 的参数 | config 缺 runtime.exchange_clock_v1、protection_income_query_v2、observation_queue_v1 和 maker_economics；相关 caller 要求显式字段 | 本轮禁止增加配置项，也不得硬编码值或从不等价字段猜值 | 若现有配置/owner已有单位和含义完全相同的参数，可仅复用已批准来源并列证明；当前未证。否则停止受影响路径。增加这些字段或定义新默认值都超范围，不能自行实施 |
| C3 activation | `tools/verify_production_lifecycle.py::main` 固定 ACTIVATION_NATIVE_ENFORCEMENT_UNAVAILABLE；S0仅 supervisor框架 | 文本授权不产生原生 effective/revoke；编写新 enforcement 不是纯接线 | 只允许接已存在且可读回的 native enforcement；当前未找到。可选范围变更是批准原生 enforcement 实现或改变该合同；均不得在阶段一偷偷实现，也不得直接绕过 CLI/删quarantine |
| C4 归因身份/门控 | `_continuous_order_event` 仅在 maker_economics 配置存在时调用 `_observe_continuous_sim_fill`；后者通过 economics第二份fill身份map决定 Accepted | 本轮要求从NT权威成交派生、不新增第二份成交记录；同时缺配置 | 先确认正常 NT OrderFilled callback 在真实fill去重之后的唯一交付语义。若可直接复用原执行身份与现SIM现有入口，仅改caller和原bridge必要投影，禁止新map；若不能证明一次交付且SIM只能靠新记录去重，则该归因接线有冲突，暂停，不能沿用第二成交账本来完成“验证” |

当前 C1/C2/C3 不满足，不能承诺仅靠所允许的接线就跑通。以下是可核对施工顺序及最小候选改动集；冲突未解决不得进入真实开关步骤，阶段二不得启动。方案没有把“先验证”改成“先改合同”。

## 1. 阶段一主链清单与接通判据

状态为当前源码状态；未代表当前已安装制品。

| 环节 | 输入→输出 | owner/文件与函数 | 当前状态/是否canonical | 真实接通判据 |
|---|---|---|---|---|
| 活动范围 | config S0 + S1→member permit | `crates/lattice-runtime/src/lib.rs::RuntimeUniverse::{activate,permit}`；live `initialize_runtime_universe/resolve_runtime_startup` | 已贯通；是 | 本轮epoch、唯一活动SPYUSDT，其他symbol无entry intent/order |
| admission | NT Instrument/status/rules→允许/拒绝 | runtime `admit_order`；live `_runtime_entry_allowed`、`continuous_submit_admission` | 部分接线；是；既有loader在node外的HTTP取数不得另调用 | 同node原生instrument/status查询结果，精度/数量/notional/市场状态通过，来源时间和permit可核对 |
| 行情进入 | Binance bookTicker/aggTrade→QuoteTick/TradeTick | NT `futures/data.rs`、`parse_data.rs`、DataEngine；live `on_quote/on_trade` | 已贯通；是 | 原DataClient真实消息、instrument、ts_event/ts_init、callback可关联 |
| Cache/簿 | typed market data→NT缓存 | NT DataEngine/BookUpdater | quote/trade已贯通；L2策略未接 | Cache与callback同instrument/payload；阶段一只采用现有L1/成交流，无L2能力声明 |
| 观测/信号 | NT quote/trade→既有impact | `A/live_quote.rs::observe_tick`；`A/live_signals.rs::{add_trade,impact,apply}` | 部分接线；是 | 真实有效报价/成交输入、原生OBI/成交流/VPIN实际输出及采样时间；拒绝的quote不进入后续归因 |
| 方向/Target | 原NT历史/完成bar→现有target intent | live `on_historical_bars/on_bar/runtime_universe_command`；TargetRegime/TargetInventory | 部分接线；是 | 实际bars足够warmup，snapshot及现intent身份/有效期与数量输入对应；不制造target、不换向 |
| 报价 | quote+NT净仓位→GLFT+现modifier→intent | `A/live_quote.rs::plan`、MMRS GLFT；live `_apply_signals/_continuous_reconcile_quote` | 已有调用；是 | 真实输入生成可核对bid/ask/数量；最终tick/passive边界通过；不声称target已进入GLFT中轴 |
| 融资/风险 | NT账户/订单/仓位+既有pending→预算/允许 | live `observed_financing_from_cache/_opening_financing_facts`；financing_snapshot/maker_batch_risk；NT RiskEngine | 部分接线；C1/C2；是 | 原Cache事实身份、新鲜度及实际预算计算，最终dispatch重验成功；不得伪造coverage |
| 订单意图/构造 | 允许intent→原NT LimitOrder | live `drive_maker_slot_commands/_continuous_drive_commands`；原QuoteSlots、OrderFactory | 已贯通；是 | client ID、slot/member epoch、精确量价、post-only、strategy/account身份可核对；单活动symbol |
| dispatch | 原order→NT Risk→Execution→venue | 原Strategy submit_order/submit_order_list、RiskEngine、BinanceExecutionClient | 已贯通；是 | 原Execution发出和venue ACK/拒绝；请求hash/ID及时间关联，不以本地Submitted冒充ACK |
| ACK/未知/partial | 原NT OrderEvent→Cache状态/slot | NT execution engine；live `_continuous_order_event/observe_maker_slot_event` | 部分接线；是 | 权威OrderAccepted/Rejected/Filled/terminal与Cache对应；测量错误不跳过事实；Unknown不自动重发 |
| 仓位 | NT accepted fills→Position/Portfolio | NT `handle_order_fill/handle_position_update` | 已贯通；是 | OrderFilled的trade ID/quantity/commission与实际Position变化关联 |
| 归因 | 原NT权威fill+有效quote→现SIM输出 | live `_observe_continuous_sim_fill`、现SimAttributionBridge、SIM tracker | 部分接线；C4 | 同一原NTtrade引用产生fee和至少一个实际markout样本；不创建第二成交记录；无价标Unavailable不算有效markout |
| 回收/对账 | 停新风险→cancel/必要flatten→reports/readback | 原NT managed exit、same LiveNode reconciliation；live `_continuous_shutdown/post_market_exit/on_stop` | 部分接线；是 | 原node远端reports＋新Cache snapshot确认本轮订单/仓位；provider和Production开关回收独立确认 |

本轮最小归因出口：至少一个真实原NT fill（partial也可），佣金原值/币种明确，基于该fill实际生成至少一个1s markout可用样本、时间/quote/fill身份可关联。5s/30s/300s只观察，不为等待全部horizon延长风险暴露；funding明确未覆盖；不把Position.realized_pnl标签当全成本净收益。

无成交：有效no-fill观测，不是端到端成功；订单拒绝/无法产生有效markout/回收不明均不通过。不得用mock、手工fill、research报价、外部行情、单测日志替代。

## 2. 阶段一最小候选改动集

所有代码项都必须是现有能力接线。下列“条件”不满足就保留断点，不转成新逻辑任务。

| ID | 文件/函数 | 精确接线内容 | 边界/验证 |
|---|---|---|---|
| W1 | live `run_order_lifecycle/resolve_runtime_startup`、`_runtime_entry_allowed` | 使用现initial_active_symbols仅激活SPYUSDT；所有entry dispatch消费同RuntimeUniverse permit。原config.symbols保留 | 不建新筛选owner；其他symbolentry为零；不改策略模式/OPENING_TARGET_V2 |
| W2 | live startup admission/`_membership_instrument`、`_request_membership_readiness` | instrument/status/preflight仅消费同LiveNode handle、Data/Execution/Cache现有接口；若旧启动loader独立HTTP调用仍在路径，迁移到已有node原生加载完成后再admit | 不新建client/REST通道；现node接口无法提供所需事实则冲突，不保留“临时bootstrap旁路” |
| W3 | live `_on_quote_impl` | 仅当既有observe_tick接受时向现SIM on_quote转发；用同一NT QuoteTick作为策略/归因行情来源 | 不新增quote校验算法；当前原tracker允许失序事实时不得伪称已解决，需记录 |
| W4 | live `_continuous_drive_commands` 的 `_measure_and_admit/admit_group`；`app/maker_command_admission.py::revalidate_final_dispatch` | 将现有最终组合重验接到实际单笔/组dispatch前，输入由同Cache/现reservation投影产生；与现fenced_maker_dispatch顺序一致 | SCALE只按现有rebuild/re-reserve逻辑；不得在这里新写risk公式/新合同。helper需要的事实若canonical无producer，不编造映射 |
| W5 | live `_continuous_order_event` | 先完成原NT事件到observe_maker_slot_event的映射；现exposure/SIM错误随后记录并撤销新增风险，不能提前return跳过terminal/partial事实 | 使用已有slot事件语义，不新增恢复状态。Unknown后走原查询/终止回收，不实现新ReconciledLive状态机 |
| W6 | live OrderFilled分支、`_observe_continuous_sim_fill`；必要时现`P/lib.rs` SimAttributionBridge wire | 从原NT去重/已应用fill callback传trade引用、commission、原quote到现SIM。移除该调用对第二份economics Accepted记录的依赖（仅该caller）；其余旧模块阶段一不清理 | 必须先证明原交付语义；SIM内部计算buffer可保留，不能扩为新fill账本。C4未解不得新写seen-map。无现有原生佣金转换则保留原币种费用，不引入汇率算法 |
| W7 | live `_resolve_continuous_markouts`、现bridge `resolve_markouts` | 同NT行情流按既有timer结算，缺价用现None；只取当前有效quote，不用重复/错误/未来quote覆盖latest | 无现成时间绑定且需新合同/算法才能保证时，记录冲突；不得引新行情缓存/旁路时钟 |
| W8 | live `_continuous_shutdown/post_market_exit/on_stop` | 复用原NT cancel/market_exit，同node原handle做fresh readback；同一生命周期确认后退出；触发点复用现`terminate_on_lifecycle_terminal`，不能新增一笔entry | 若continuous路径没有可消费的现有完成事件，禁止另造一次性策略。300秒总时限使用现supervisor active_timeout，另有独立回收时限；不得以kill代替flatten |
| W9 | `tools/verify_production_lifecycle.py::main`与原LiveNode activation接口 | 仅在查得既有native effective/revoke时接现supervisor；当前C3无实现，计划不编写enforcement | 不直接调用底层runner绕开该入口、不把写config当OPEN_EFFECTIVE |

W3/W5属于让事实沿原canonical分支到达消费者；不是阶段一删除模块。W6位于主链且直接违反“不复制成交记录”要求，最小caller解耦是接通所必需，模块本体不在阶段一批量删除。

### 2.1 多路径选择/不使用清单

| 现有路径/机制 | 阶段一选择 | 是否触碰 |
|---|---|---|
| `run_order_lifecycle`同一LiveNode+CONTINUOUS_MAKER | 唯一订单路径；不能改成旧固定数量策略 | 仅W项caller |
| data-only/minimal-callback/research/mock lifecycle | 不使用；不能证明同一订单主链 | 不触碰 |
| 原NT DataClient quote/trade/bar | 使用 | 必要既有接线 |
| data-only `on_book`计数/研究OBI入口 | 不使用；没有策略消费者 | 不触碰 |
| LiveSignalState已有L1 OBI/成交流/VPIN | 使用既有语义 | 不补L2/book OFI/新权重 |
| TargetRegime/TargetInventory | 现有路径保留 | 不改方向算法，不手工target，不换向 |
| final-dispatch helper | W4接原dispatch，禁止单独执行证明PASS | 触碰caller，不复制算法 |
| MakerEconomics第二fill记录 | 不作为归因事实入口/去重权威 | W6解耦；模块删除留阶段二 |
| native funding DataClient/旧FundingPagePoll | 本轮均不发funding查询；明确coverage未验证 | 不触碰 |
| normal passive close owner | 本轮不启动；必要残余回收用原NT managed exit | 不补新close执行逻辑 |
| financing_envelope无caller组件/accepted-event prefix | 不使用、不冒充READY | 不触碰；C1保留 |
| 独立外部REST/readback/cleanup | 不使用 | 不创建、不调用 |
| 当前S0 supervisor | 仅过程监控，非执行/授权owner | W9受C3限制 |
| quarantine/shared_budget/shared_transport | 原scope内保留 | 不删除文件、不清pending、不重置封禁换身份 |

不存在需要“临时经过非canonical”的允许项。如果接通要求这种通道，停止该项并报告；阶段二不是给临时旁路兜底的借口。

## 3. 授权开启、真实验证与回收

### 3.1 本轮动作和边界

S1唯一活动SPYUSDT；配置集合不变，禁止替换。允许原链真实post-only maker entry、原native必要cancel、原NT managed exit必要reduce-only flatten及真实归因。正常报价不转taker追成交；不得为了得到markout强制成交。不新增实验资金/名义阈值；数量、预算按现equity和已配置规则算，venue下限超预算则不交易。

一次生命周期可含现有intent必要挂撤；首次真实fill后立即停止新增风险，禁止开启第二cycle。若现有canonical完成语义无法做到这一限制，属于执行前冲突，不能以外部监督器只杀进程代替。默认选用现supervisor参数active_timeout=300秒作为总活动上限，cleanup/readback单独最多120秒；不是新增策略配置。若既有reconciliation/exit重试不能在此时限内安全工作，先明确边界，禁止真实启动。

### 3.2 Q级别与步骤

- Q0：离线/source/制品核验，Production关闭，quarantine保持原样。解决C1–C4，确认W项可以仅接线；任何一项不成立，停在Q0，不虚构执行命令。
- Q1：在同一node原有授权入口取得有界只读effective，读账户/市场状态/身份、全账户open/inflight/positions、当前资金和provider状态；不开订单。当前C3未解不能进入。若本轮前置残余未知，不为测试处理历史未知资产，停止且保留原UNKNOWN。
- Q2：原授权入口scope精确S1，有界order/cancel/必要reduce-only回收，trading_enabled=true仅为其中一项状态，必须另有原native effective readback。只运行唯一canonical入口。参数用现`--config config/production.json --run-order-lifecycle --initial-active-symbols SPYUSDT --terminate-on-lifecycle-terminal`表达；这是候选参数，不是绕过未实现activation的可执行发令。
- Q3/Q4：不进入；不做多标的、换向、长运行或跨日。

运行顺序：真实行情/历史bars实际warmup→admission→现quote intent→最终风险→原submit→ACK/Fill→NT仓位→SIM至少1s有效样本。每步记录实际事实；没有fill只记NO_FILL，不记主链成功。

### 3.3 回收顺序（失败同样执行）

1. 原node停止新增risk/quote intent，保留查询、cancel和reduce-only回收能力；先撤entry，不先切断网络。
2. 原NT managed exit取消活动订单并仅平本轮已明确归属的残余仓位；不启动旁路REST，不平未知外部仓位。
3. 同node原Execution reconciliation取得本轮新report，原Cache独立新snapshot核orders_open/positions_open/orders_inflight。远端reports与本地snapshot是两类证据，不把本地零当远端零。
4. 若仍未清或query未知：结果为回收未确认，不记CLEAN；先保留限制、记录真实残余和下一步原owner恢复入口。cleanup限时到不等于远端清理完成。
5. 原入口revoke并readback订单授权撤销；恢复config.trading_enabled=false，独立读回原config。
6. 将provider quarantine恢复到clearance=NOT_GRANTED、network_requests_permitted=false的关闭状态并读回；合并保留本轮新增429/418/unknown latch，不能用旧快照抹掉本轮封禁。原凭证不出日志。
7. drain/join原观察worker，记录pending/error，不能以join成功称durable；退出同node/进程，记录signal/exitcode。
8. 运行数据单独记本轮remote_readback；历史远端UNKNOWN不可改写。本轮新证据只有精确时间/scope，不获得账户历史整体CLEAN。

即使执行中失败，也必须关闭Production和回收授权；无法证明撤销/文件读回要记UNPROVEN并明确剩余风险，不能报PASS。

### 3.4 证据矩阵

| 事实 | 最小证据 |
|---|---|
| 身份 | parent/vendor commits、dirty diff hash、config脱敏hash、S0/S1、strategy/account/epoch；不收凭证值 |
| 制品 | wheel和so路径/hash、实际import路径/加载符号、构建输入；source check不是loaded |
| 行情 | 原NT instrument、quote/trade/bar事件时间、接收时间、Cache值及同callback输出 |
| 策略 | 原GLFT输入/输出、既有signal/target、量价/tick、quote intent ID |
| 风控 | 原账户事实请求/事件身份、snapshot time、预算/headroom、最终exact order重验 |
| 下单 | 原client/native order ID、post-only/quantity/price、提交/ACK/reject时间、原Cache状态 |
| 成交/仓位 | 原NTtrade ID、commission/asset、last/cum fill、Position变化；归因仅引用这些事实 |
| 归因 | SIM原输出、引用trade/quote、horizon、sample/unavailable counts；maker deviation与adverse selection分别保留；funding未覆盖 |
| 回收 | cancel/exit事件、fresh远端report和新Cache snapshot、revoke readback、config/quarantine最终readback、退出码 |

证据只添加到本轮运行目录并索引，不另建验证数据通路；collector只观察canonical事实，不能产生行情/订单/成交或自签事实。单测、mock、debug脚本不能满足此矩阵。

## 4. 施工顺序、合并与构建

1. 只读预检：固定revision/S0/S1，查C1–C4、现run入口、signal交付/NT身份顺序和退出能力。列实际受阻，不修改合同逃避。
2. 接线分组：W1/W2 scope与原node事实；W3/W6/W7行情→fill→SIM；W4最终风险；W5/W8事实消费与回收。分组定向反例验证，但不启动真实账户；阶段一不删除无关模块。
3. W9仅查得原enforcement后接线；当前为缺实现，不把其研发塞进本批。
4. 对所有必要native/wire差异统一review；NT/Common/adapter、Lattice PyO3分别有明确source provenance；冻结后一次构建所需NT wheel，一次构建所需Lattice release。Python-only caller不触发native重建。若所有W项只需Python且已安装API足够，则不重建；不得靠旧so掩盖新接口缺失。
5. 构建前核df/可用内存、实际target/进程/峰值估算；当前仅约2.0GiB不能默认为够。先经已有授权回收旧debug/测试可执行、无用package cache，保留canonical target/release、源码、证据；禁止cargo clean全target。空间未过门槛不启动大构建。
6. 父唯一构建安装，NT使用`runtime/nt-source-p9/target`、Lattice独立target；锁定工具链/profile，不为小修反复全量build。子代不得复制debug到release。
7. 安装后验证真正加载路径、hash及所需接口；跑focused regression，再执行Q1→Q2一次。反例测试用于发现接线错误，不代表端到端成功。
8. 全部回收确认后冻结阶段一证据；未通过就停在断点，不启动阶段二。

## 5. 阶段二精简清单（严格从审计2.6取项）

不将“必要”改判删除；“策略必要性未证”的算法不删。触及主链的精简只删重复职责，不改数学/报价/风险/信号政策。每项先查所有实际引用和持久schema兼容；不能证明删除等价则留后，不靠新增替代机制完成精简。

| ID | 位置 | 审计依据与操作 | 删除最坏后果/可接受边界 | 触及阶段一/回归 |
|---|---|---|---|---|
| S01 | `app/maker_funding_poll.py::FundingPagePoll`；live `_request_funding_page/_progress_funding_query`、控制命令拒绝分支 | 删除被禁用旧executor wrapper和无调用wrapper；保留native DataClient funding route | 失去旧手工helper；本轮本就不使用。若其他正式消费者仍在，不删该消费者，不新写替代 | 不触主链；import/control拒绝行为回归 |
| S02 | live `ctx.attribution_events.append`、`context_attribution_receipt/attribution_receipt`读取 | 删除队列旁无界quote历史，保留现sink及已有当前snapshot；无新聚合器 | 无法回放内存全历史；原NT事件/sink证据已有且阶段一记录完整才可接受 | 触归因/证据；重跑行情→SIM→输出与回收，保留horizon/count一致性 |
| S03 | live `_continuous_order_event` exposure/economics异常提前return | W5若已完成只删除冗余旧错误分支；事实先消费，测量报错仍撤新增风险 | 若误删撤权可能在归因失败后继续；必须保留现必要撤权，不改变原NT事实 | 触事件链；partial/reject/terminal及真实fill→归因回归 |
| S04 | live `maker_reservations/maker_identities/portfolio_cache_row`；`QuoteSlots`相关投影 | 只删除已证明冗余的materialized数量镜像/重复查询，事实改读已有Cache；保留未下发预留和epoch/slot身份 | 删除前置预留会超配，不可接受；Cache identity可唯一重建且pending/cancel处理等价才可删镜像 | 高风险主链；budget→final dispatch→partial→cancel全回归+阶段一真实重跑 |
| S05 | `A/maker_economics.rs`、`P/maker_economics.rs`、`app/maker_economics_wire.py` | W6后若第二fill集合已无成本/close正式消费者，删除冗余identity记录路径；如仍用于必要fee分配则本轮保留，不为删除新写分配器 | 误删会丢fee/成本或重放双算；只有NT原身份和剩余现投影可等价承担才接受 | 触fill/归因，完整阶段一重跑；不能先删再找替代 |
| S06 | live DataTester初始化；NT DataTester潜在book管理caller | 删除无独立证据用途的重复观察actor调用；只删除app实例，不改vendor框架 | 若该actor是唯一证据producer则不能删；NT原策略callback/Cache已覆盖同输出才可接受 | 若影响订阅或行情回调，完整阶段一重跑；否则callback注册验证 |
| S07 | `app/maker_command_admission.py::revalidate_final_dispatch`与live `_measure_and_admit/admit_group` | W4成功后删除被统一调用替代的重复基础验证；保留最终风险/identity/venue拒绝 | 误删最终风险会超配，不可接受；仅逻辑完全等价重复检查可删 | 触risk/dispatch，完整阶段一重跑 |
| S08 | live多份receipt/status投影、当前文档重复current段 | 合并冗余索引/读取入口，仅指向原始不可改证据；历史receipt不迁移重签，不删除raw日志 | 失去旧路径引用可能破坏验收；保留索引兼容和历史原件才可接受 | 仅索引无需真实重跑；若运行receipt producer改动则重跑输出链及实际阶段一 |
| S09 | `A/live_quote.rs`不规则波动率分支 | 审计判可简化但等价性未证，本轮不删除：统一采样会改变算法，超“只精简” | 不知最坏策略误差，不能判断可接受 | 留后，不实施 |
| S10 | `shared_budget/shared_transport`、runtime/protection两持久seam | 审计判条件可简化，但本轮无已证等价实现；不合并、不改持久格式 | 可能丢封禁/恢复或风险历史，不可接受 | 留后，不实施 |

本轮删除对象必须从表中“可接受条件已证明”的项目选取；不预先承诺清单全删。没有已实例化第二position/book时不创造“删除成果”。

### 5.1 顺序和验证分组

- D1：S01与S08纯死代码/索引可一组，但保留原拒绝和原证据引用。
- D2：S02/S06观察冗余可一组，校验原NT订阅与SIM输出不变；停止后仍能复原阶段一证据链。
- D3：S03事件消费边界单独验证，不与S04风险预留改动混合归因。
- D4：S07最终风险统一后再做S04，先有唯一最终计算再删镜像；每项独立freeze/review，不能一次改掉所有owner再查偏差。
- D5：S05最后做，只有所有正式成本/close消费者已核清才删除。S09/S10不执行。
- 同一native源码批次必须先合并全部已审查精简再一次构建，不能每删小helper构建；真实回归按受影响依赖闭包合并成一次完整阶段一，独立反例按项分开。

## 6. 不精简项

保留单位/精度/身份wire；RuntimeUniverse/member epoch/router；venue Admission；有效quote采样检查；Target意图/有效期/现换向约束；必要库存尺度；融资所有权/未下发reservation；gross/net/pending风险；desired QuoteSlots；原NT fill/position owner；provider quota和429/418治理；SIM独立horizon/None/capacity；必要归因身份引用；runtime/MMRS风险checkpoint；bounded observation sink；真实终态readback。

理由分别是错单位、迟到callback、非法量价、失序统计、过期意图、资金漏扣/双计、对向额度错误释放、重复挂单、重放双算、重启丢halt、丢关键观测或残仓误报。均有审计具体反例，不能以“精简”直接去除。

不删除自研信号合成/TargetRegime/不规则波动率等策略必要性尚未证明的算法；删除会改变策略，不是本轮等价精简。

## 7. 两阶段门禁、回归与证据规则

阶段一完成必须同时具备：唯一活动scope、所有实际输入/输出关联、原NT真实ACK及至少一个fill、Position变化、原始commission、至少一个有效1s markout、无旁路/第二成交记录、真实终态readback、Production与quarantine回收读回、确切revision/加载hash。NO_FILL/Unavailable/timeout/partial证据/cleanup未确认均不能启动阶段二。

阶段二仅从已冻结阶段一revision分支施工，不清理历史证据。未触主链的死代码/索引项做引用/导入/输出等价验证；任何触行情、风险、dispatch、fill、归因、recovery、stop的改动必须重跑其反例和完整阶段一真实验证，不能只重跑单测。

授权边界冲突必须明确：用户本轮只授权“一次”最小真实验证。阶段二若触主链，必须按要求再次真实重跑，但首次完成后授权已回收，不能自动再开Q2。可选处理是仅实施不触主链的精简，将触主链项留待新的同scope有界重跑授权；或用户明确把后续回归纳入授权。本方案不擅自扩一次为多次，不先实施必须真实回归却无授权的改动。

阶段二证据：原阶段一receipt与hash不重写；新revision/native artifact改变时新增独立验证receipt，引用原baseline及精简diff，不将旧PASS改绑新HEAD。只有未触运行路径的索引改动，可增加source-equivalence说明；不得声称运行在新HEAD。重新运行若成功，新增结果含本次完整scope/time/回收；失败保留失败，不重签原结果遮盖。

## 8. 本轮不做与问题留后

不多标的、不替换/扩大S0、不换向、不24小时、不跨日、不补funding完整分配、不做continuous prefix、不新增策略算法/合同版本/配置项、不重新设计链路、不阶段一顺带清理、不阶段二新增功能、不为验证建runner/通道/账本/行情/信号/订单入口/归因入口。

可留后且不要求本轮完成：L2/book OFI接线、target进入GLFT中轴、dynamic parameter producer、全funding净收益、正常passive close（本轮仅原NT必要回收）、Unknown自动恢复（遇到则本轮终止并原owner查询回收）、长时间稳定性、多币隔离、跨日/crash恢复演练。它们未完成必须在结果中保留，不能假称完整策略交付。

不能当非阻断留后的问题：C1连续保护导致不能准入、C2参数缺失、C3无effective/revoke、C4无唯一成交事实到归因交付、最终风险不成立、非canonical loader/入口、没有安全回收、无真实fill/有效markout。它们直接使本轮主链判据不成立；记录断点且停止，不扩大授权或造旁路。

## 9. 实施前最终检查表

- [ ] C1–C4以既有事实/能力解决；否则标出未解决并保持Q0。
- [ ] config S0不变，唯一活动SPYUSDT，无自动fallback。
- [ ] 每项W接入同canonical node，不引新owner/map/transport。
- [ ] 不改变OPENING_TARGET_V2/风险算法，不填假coverage，不猜配置。
- [ ] 接线源码审查完成才批量nativebuild；空间/进程/target核验。
- [ ] 真实有效/revoke入口、一次生命周期终止与原NT回收可验证。
- [ ] 一次真实fill＋有效归因＋回收证据全部齐全才进入阶段二。
- [ ] 精简每项有等价依据和删除最坏后果，必要项未删。
- [ ] 主链精简需要真实重跑；没有剩余授权不修改这些项后假称完成。

本方案当前识别到的状态为：最小改动范围已列明，但存在不能仅靠接线消除的执行前冲突；未取得真实端到端证据，未启动阶段二。本次只保存方案，无运行或权限状态改变。
