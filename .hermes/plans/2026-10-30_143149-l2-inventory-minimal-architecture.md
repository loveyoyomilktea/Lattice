# L2 + 库存驱动单向持仓做市：架构审计与极简重构方案

状态：PROPOSED，等待用户明确回复“同意该方案”。本文件仅为审计和设计，不授权施工。

目标：沿唯一canonical NT数据/执行链消除业务membership污染、全量订阅突发和消费热路径阻塞；使NT、LATTICE、MMRS、SIM与桥接层各有唯一职责。

架构：NT保管事实，LATTICE决定业务，MMRS计算特征/价格/风险，SIM计算markout/毒性/归因，桥只转换与原生调用。LATTICE按标的局部就绪，按事件逐批订阅。

技术栈：Rust NT/MMRS/SIM/LATTICE，PyO3 wire，Python NT Strategy orchestration。

## 1. 审计基线与交付边界

项目 `/root/lattice-native-integration`。主仓HEAD `fd5018d9ea908b2ff4d3f42ca8f99bcf88f0eed1`；NT HEAD `3fc1808c70fd091851434ee7145fee7ceef00c33`。当前工作树含既有dirty文件，包括NT `crates/live/src/node/state.rs`；本报告以实际源码为准，不把HEAD当全部构建输入。

本轮仅只读源码/历史证据和编写本报告，没有修改代码，没有构建、安装、测试或Sandbox运行。上一版报告保留原样。本版在上一版底层/Bridge全范围扫描基础上补充MMRS/SIM、全局分配依赖、数学owner和热路径行数。

上一版逐文件清单 `.hermes/plans/2026-10-30-membership-architecture-scan.json` 的1438个文件、1121901行，重新逐文件SHA256核验全部未变。补扫MMRS全目录105个Rust/Python文件45743行，SIM workspace全目录25个文件7778行，共130文件53521行。补扫文件排序后path/line/hash列表摘要：`b493ab18b0ebd92ed792c053cf4c040feeff7e1c717a04e8cbf67d9b4d6aa175`。

Bridge Python与Lattice关键caller全文阅读；底层全文件模式扫描、深审canonical Binance Futures/LiveNode/DataEngine/Cache；MMRS/SIM全文模式扫描并深审真实caller链。此范围包含测试与生成代码；不是对所有venue近百万行逐行正确性认证。不能把每个for/sleep/lock命中都判为生产故障。

本文代码路径均相对项目根；`NT/`代表`vendor/nautilus-trader/`。

## 2. 核心结论：已确认事实与尚未证明的因果

### 2.1 确有未分批的全量订阅提交

`strategies/l2_inventory_mm.py:122` on_start调用sync_membership；`:159–166`遍历全部instrument_ids，连续提交status/quote/trade/L2订阅，没有每批3–5个的完成门槛。controller restore后也通过 `universe_controller.py:194、259` 进入该路径。当前20标的配置下构成20标的连续入队突发。

这证明未分批提交，不证明20个HTTP/WS请求都在同一时刻真正执行：底层池、metadata和membership gate还会串行化部分动作。`NT/crates/live/src/node/mod.rs:2032`则一次取完membership队列并建立多个future，进一步缺少应用侧批宽。

### 2.2 不是一个“等20全部Ready才消费行情”的单一锁

发现三种不同耦合：

1. **控制面全局门禁**：node/mod.rs:1971、2044、2054、2319以membership_tasks为空作为protection、scope、retirement和reconciliation的条件。一个标的pending会延后其他标的控制任务。
2. **持久化/准入共享版本门禁**：universe_controller.py:146–151要求checkpoint已确认当前全局universe_version且无pending；`:200–206`有pending write时提前返回。新操作可暂时影响既有成员报价。
3. **组合数学全scope依赖**：netting_service.py:475–482要求所有allocation_ids都有新鲜READY波动率；否则抛FULL_UNIVERSE_MMRS_VOLATILITY_UNAVAILABLE。allocation_ids在:99–107包含Active与Warming。`:87–96` membership key变化会reset correlation并清空全部models/observations，再次引发共享warmup。

同时，controller `_resume_preloads`（:262–274）一次只resume一个且等所有active operation终态，不是20个prepare同时启动。局部成员admission也确实存在（`_on_l2:305–312`）。

行情仍在node/mod.rs:2451–2489经select消费；membership future完成在:2257另一分支处理。因此“全局Ready等待同步阻塞整个数据通道”不是当前源码可支持的准确描述。能确认的是控制面耦合、提交突发和消费成本风险；完整运行时因果仍待批准后实测。

### 2.3 Fenced的直接代码条件

- `NT/crates/adapters/binance/src/futures/data.rs:1437–1441`：snapshot发布sender.send返回Fenced并打印错误。
- `.../futures/producer.rs:95–151`：冻结bindings与registry当前epoch不匹配或retired时拒绝；`:74` snapshot冻结整张instrument→membership epoch表。
- `NT/crates/common/src/live/runner.rs:56–62`：底层producer被fence移走sender才返回Fenced；receiver关闭是OwnerUnavailable。这里使用unbounded channel，不存在queue满→Fenced。
- data.rs:958将buffer.epoch与producer membership epoch比较；buffer在prepare:2582来自membership epoch，在普通subscribe:2973和reconnect:1145来自book_epoch，存在域混用。
- snapshot从buffer抽出到send之间（:1354–1438）可与fence/replacement交错；拒绝旧任务有必要，不能通过绕过sender检查消音。

历史Sandbox确有Fenced与queue峰值1759，但报错附近队列曾低至3/0；峰值不能证明持续增长，更不能证明队列导致Fenced。已定位拒绝机制与静态不一致，未定位该次运行的精确instrument/代际/退休分支。不能声称方案已解决故障。

## 3. 违规与隐患审计清单

### 3.1 底层并发、锁和轮询

| 位置/函数 | 发现 | 处理方向 |
|---|---|---|
| l2_inventory_mm.py:159 / sync_membership；NT node/mod.rs:2032 | 全量订阅提交及取完全部membership命令，无batch窗口 | Lattice单owner批宽默认3，可配置3–5 |
| NT node/mod.rs:1971、2044、2054、2319 | 业务membership全空门禁跨标的耦合 | 退役业务membership门禁，execution原生冲突域保留 |
| NT futures/data.rs:2391、2632、2744、2903 / prepare/fence | 全局异步membership_gate跨metadata/旧ACK；fence跨两池drain。prepare在新ACK前释放gate | 业务prepare/fence编排移出NT；不改NT原生锁 |
| NT streams/client.rs:632、674 / wait_membership | 每1ms扫receipt，依赖外层deadline | 删除业务轮询链；原生ACK使用已有事件完成路径 |
| NT futures/data.rs:1706、1728、2652 | buffer每100ms轮询及yield等callback消费 | 删除外挂business等待；原生book recovery保留正确性，优先复用原生通知而非再加sleep |
| NT futures/data.rs:958、1145、2582、2973 | book同步epoch与业务epoch混用 | 退役业务publication overlay，保持独立原生同步identity |
| NT futures/producer.rs:96；common/live/runner.rs:57 | registry全锁→单producer锁；buffer→registry嵌套 | 删除业务registry层；无证据证明反向锁序自锁，不虚报死锁 |
| NT futures/data.rs:637 / metadata refresh | async mutex跨HTTP/缓存发布 | 潜在长等待，但保护metadata/parser事务；本轮方案不改原生锁或事务顺序 |
| runtime_support/bounded_event_sink.py:821、930–934 | owner投递与worker磁盘append共享reference_lock，磁盘可拖住owner | sink worker独占I/O，owner仅有界内存投递 |
| strategies/control_socket.py:40、103、119、132 | owner同步sendto；timeout .1，pump可连续处理默认128条 | transport worker发送回复；owner限制每次命令预算 |
| strategies/l2_inventory_mm.py:175、208、216、241、245、304 | 多行情callback与100ms timer重复pump/progress | 唯一control调度器，行情不推进全部生命周期 |
| netting_service.py:203；netting_sim.rs:265 | 每次pump将最多5000条SIM诊断历史转Python并据此枚举deadline目标 | SIM原生pending索引和resolve-due；不复制成交账本 |

不把网络worker等待、有限窗口清理、顶层node.run生命周期或测试sleep当成热路径违规。禁止外挂阻塞轮询/sleep业务状态机；NT已有必要重连/限流定时器与sequence安全不能因为文字简化要求一刀删除。没有测得锁耗时与吞吐，以上锁竞争为静态风险，不是已复现死锁。

### 3.2 胶水、数学与业务状态污染

| 位置 | 当前行为 | 唯一目标owner |
|---|---|---|
| bridge/全5个Python文件（142行，含33行测试） | 未发现q*/中轴/加量公式、锁、membership状态机或时间政策；存在None/字段/类型检查 | 保持薄转换；不能把必要错误检查称业务if-else |
| crates/lattice-py/src/netting_model.rs:164–191 | 1秒采样、gap清空、窗口淘汰 | MMRS数据窗口owner |
| 同文件:220、245–280、339、379–383 | 时间单调性、fill identity/epoch、估计有效期和κ变换 | MMRS estimator；NT给原始事实，桥不维护估计状态 |
| 同文件:343–375、531–564 | flow cleanup、Z观察、target/circuit组合、GLFT与最终spread编排 | 微观/价格/风险在MMRS；target与动作组合在Lattice Rust |
| 同文件:45、558 | product helper及normalized中轴乘mid在binding做 | MMRS价格pipeline返回绝对中轴/距离 |
| crates/lattice-py/src/netting_policy.rs:124–168 | quantity业务决策与两侧ladder组合 | Lattice quantity owner调用MMRS risk与原生约束；binding只wire |
| crates/lattice-adapter/src/target_inventory.rs:31–64 | direction、q_max、q*、q_eff | Lattice Rust策略模块，迁移唯一实现而非复制Python公式 |
| maker_inventory.rs:103–126 | 弱侧一致性与加量系数 | Lattice策略quantity |
| maker_inventory.rs:161–244 | VPIN缩量/暂停、硬库存0.65阈值、reduce-only与capital admission混在倾斜代码 | MMRS风险决定约束；Lattice执行动作组合，不在桥再判 |
| quotes/layer_prices.py:25–27 | r±level×half-distance的Python价格公式 | MMRS返回完整level价格；Lattice决定层数/数量，桥仅NT scalar转换 |
| netting_service.py:219、222、299 | midpoint重复算术及原始事件筛选 | NT原生mid事实；MMRS estimator消费原始事实 |
| netting_service.py:515–522、560–600 | 最小名义量、baseline、occupied/pending/position notional、资本上限和单笔风控预处理 | NT给真实q/orders；MMRS typed portfolio/risk上下文算术；Lattice仅配置预算意图 |
| netting_service.py:294–304；l2_inventory_mm.py:274–295 | accepted quote时间筛选、final-dispatch freshness/generation检查 | 估计筛选归MMRS；dispatch事实身份由NT提供、策略执行门禁保留，桥无时间逻辑 |
| universe_controller.py:108、172、395、618 | 多phase operation字典、各处deadline、永久历史与全表轮询 | Lattice有界订阅队列/批次timer；数据membership状态机删除 |
| crates/lattice-adapter/src/sim_attribution.rs:713–777 | SIM指标加权均值/legacy缺样归零在adapter聚合 | SIM metrics聚合接口；bridge不得算markout汇总 |

MMRS已有的实现不能再次造轮子：`analytics/rolling_signal.rs:57、91`管理独立原始Z-Score；`strategy/glft.rs:258、327`计算中轴和宽度；`strategy/adaptive_spread.rs:501`最终合成；`risk/limits.rs:137`capital admission。API存在不等于完整pipeline owner已经收敛。

**OFI语义必须披露**：当前netting_model导入OrderFlowAnalyzer/TradeFlowImbalance，使用买卖主动成交量窗口。它是trade-flow imbalance，不自动等于基于L2档位变化的book OFI。必须在MMRS明确字段语义；不能借本次瘦身静默替换信号。

**额外特征状态污染**：service:232在真实QuoteTick观察中调用_observe，:473又在L2决策调用_observe（默认observe_features=true），同一毫秒也可重复写入两个Z窗口；MMRS RollingZScore允许同时间观测。这让特征采样依赖决策次数。netting_model.rs:342–355依次更新时间/flow/两个Z，后续失败没有组合级整体回滚；observe_features=false又复用last_z，而返回as_of_ms是本次决策时间，不能证明特征独立新鲜性。目标MMRS区分observe(event)和只读quote(snapshot)，携带真实feature timestamp；不在PyO3缓存窗口。

**短期溢价缺口**：已扫描Bridge、binding、adapter、MMRS源码，未找到明确独立premium API/caller；名称检索不能排除其他命名等价功能，但当前不能证明已接线。方案把短期溢价能力归MMRS，须沿现有adaptive/GLFT接法核实数学定义及输入；不擅自发明新系数、二次FairValue或用SIM markout冒充报价信号。若确需新增公式，应在施工输入冻结前提交精确定义，不能拿占位值冒充完成。

## 4. 五方唯一职责与计算链

| 层 | 承诺的职责 | 禁止内容 |
|---|---|---|
| NT | 行情/连接/sequence、原生OrderBook、订单与账户事实、撮合、持久化及原生执行对账 | 业务membership准入、全universe ready等待、业务receipt轮询、第二状态机 |
| LATTICE Rust策略 | 标的意图/热增删、3–5批次调度、局部ready、q*/q_eff、弱侧倾斜/强侧B、动作编排 | 第二订单/仓位/盘口、特征和中轴spread公式、markout计算 |
| MMRS | OBI/已定义OFI原始Z、短期溢价能力、中轴/最终HS/价格层、估计窗口、组合与订单风险/预算计算 | NT事实账本、独立quote中轴竞争owner、Lattice q*重算 |
| SIM | Markout成熟/失效、毒性信号、spread capture/adverse selection/归因和指标聚合 | 执行/报价、第二真实订单账本 |
| Bridge/PyO3 | 类型/单位转换、typed原生调用、结果提取、NT OrderFactory原生订单构造并委托策略submit | 公式、政策if-else、时间比较、窗口、准入状态与业务重试 |

单向持仓按NT NETTING账户事实理解：每iid一个净仓q，不引入双腿HEDGE账本；仍可双侧maker报价。实际买卖占用、pending/inflight与风控必须共用同一账户q。正常post-only maker-only，正常stop撤单保留仓位；本报告不授权taker flatten。

目标调用链：

NT Cache/Portfolio事实 → MMRS features原始Z → Lattice q*/q_eff → MMRS唯一中轴/最终HS与层价格 → Lattice弱侧数量意图 → MMRS最终风险/资本约束 → NT scalar/OrderFactory → 策略最终dispatch校验 → NT执行/持久化。SIM只消费同一NT quote/fill事实，发布毒性给策略动作/最终HS合成。

q*保留现有唯一公式语义：q_max=capital/mark；q*=q_max×clip(0.5z_OBI+0.5z_OFI, -0.3, 0.3)；q_eff=q−q*。倾斜保留现有consistency定义与方向：raw Z满足阈值且预测方向与q_eff相反时，弱侧乘`1 + size_boost×|q_eff/q_max|`，强侧基线B不加量。以上是源码事实和迁移输入，不在Python再实现。

**强侧B与风险约束**：当前maker_inventory后续还会对双侧做VPIN/common scale。方案明确B为风险批准后的基线；Lattice倾斜操作保持强侧B，仅弱侧增加。MMRS如风险拒绝/暂停可禁止发单，但不能把额外平滑缩量偷偷混入Lattice倾斜。迁移时必须用before/after风险分解证明语义；不能笼统承诺最终成交数量永远等于未受约束原始B。

### 最终HS防线

`MMRS strategy/adaptive_spread.rs:14–28`的HalfSpreadFloor以mark×Decimal(25,5)约束每侧距离；compose_market:533及541在widen前后执行。源码已有每侧2.5bps硬下限。binding:560传入Decimal(3,4)是base_spread，不是floor配置，不能混称。

目标由MMRS一个typed quote pipeline执行最终合成，配置min_spread_floor_bps下界2.5、拒绝低于下界；原生硬防线保留，不允许caller绕过。NT量化后还需验证价格合法/post-only；不能以tick调整把最终任一侧几何压穿floor。保证的是相对MMRS reservation中轴的半宽。当前compose_market形参虽叫mark，binding:557实际传入mid，因此现状floor基准是mid，不是q*使用的NT mark_price。目标接口须把quote_reference_mid与inventory_mark_price显式分名，保留当前mid基准而不静默换量纲；不把库存偏移后的到mid距离混作另一floor定义。两侧half-width不对称时，最终bid/ask算术均值也不等于reservation中轴。

## 5. 分批订阅与局部ready设计

### 5.1 最小状态

同一Lattice策略owner拥有desired_members（复用RuntimeUniverse热增删意图）、`ready_status={iid:False}`、去重FIFO、当前batch集合、一个deadline timer。有界控制幂等记录与诊断reason只用于控制/观测，不再建第二membership事实系统。成员identity与NT连接/同步identity明确分离。

默认batch_size=3，允许配置3–5；限制的是同时准备的iid数，不是每批只发3条wire message。每个iid所需status/quote/trade/book流均属于同一批次，不得L2分批却先全量发其余流。

### 5.2 事件流

1. 恢复期望成员并排队；on_start不再全量subscribe。
2. 调度事件取最多batch_size个iid，ready=false，调用原生managed L2及关联流订阅；返回事件循环。
3. 收到原生有效当前同步快照/恢复事实，Cache已应用且盘口可用时ready=true；只更新该iid。
4. 当前batch所有iid数据准备完成，排入一个下一轮调度事件；不在callback递归订阅，不sleep、不while wait、不每tick扫全universe。
5. 批次超时：失败iid仍false，停止继续扩批并报告；已ready标的继续处理。采用有界显式重试，无无限恢复循环。
6. disconnect/gap/resync/市场不可交易/remove/stop将对应iid立即false，撤销普通quote许可。旧事件不能重开ready。

批次完成只取决于数据同步，不等待Z/波动率/相关性模型warmup，否则后续批次可能永远无数据、形成新的依赖死锁。模型不就绪仅拒绝该iid订单；行情和其他批次继续。

### 5.3 原生快照事件的真实接口

现有策略接口是on_book_deltas/on_book_depth/on_book（NT trading/src/python/strategy.rs:701、710、719）；无on_book_snapshot。on_book为周期快照，可能是旧Cache；has_order_book和update_count>0也不能证明本次重连同步。

方案不“收到任意快照就true”。仅收到当前原生同步有效事实，且同一Cache L2双边正价量、非交叉、数据有效时true。BookUpdater先于普通callback更新Cache，但其apply错误只记日志，因此callback consumed不能替代apply成功。

批准后复用现有status/msgbus导出book-sync有效/失效事实；若尚无策略可见事件，在现有native sync完成/失效位置做最小只读事件接线，不新增锁、epoch审批器或第二同步状态机。事件身份由NT事实owner给出，策略不猜generation。首次同步、重连、reset与晚到旧snapshot必须能区分；接口尚未证明完整前此项为接口缺口，不假装已有on_book_snapshot。

### 5.4 on_quote与半残盘口保护

拟将真正quote决策触发统一为on_quote；on_book_deltas只更新数据就绪事实，on_trade只送MMRS特征，order callbacks只传NT事实给MMRS estimator/SIM。保留当前L2决策入口直至新单一入口行为测试通过，切换后删除旧决策caller，避免双重quote。

on_quote先投递真实quote观测给MMRS/SIM（ready=false也要warmup），再检查本iid ready；为false立即返回，不调用OrderFactory。为true时读取同一NT Cache/Portfolio typed事实并调用原生pipeline，MMRS模型/风险尚未就绪则返回明确无订单结果。ready只代表数据准入，不能作为风控批准替代物。

最终submit/modify前仍检查同一NT事实revision和quote/盘口新鲜性；ready自上次事件后可能失效，不能只看bool。策略拥有dispatch政策，桥只factory；控制/观测I/O不得混入此路径。行情到达密度变化会改变quote频率，需在批准后比较quote/modify次数与maker价量行为，不能因函数变短静默改变撤改单规则。

### 5.5 消除组合scope形成的隐蔽全局等待

仅ready字典不能解决service:475–482及membership reset。方案同步处理：

- 任何无订单、无仓位、尚未就绪标的不进入新的报价资本分配集合；数据ready与数学feature-ready分开，不影响继续订阅。MMRS对当前有效报价集合分配实际equity，缺数不得填0sigma/虚构相关性。
- 既有仓位、pending/inflight、取消中订单无论ready是否false都保留在NT组合风险scope；禁止为了局部准入从风险中排除它们。
- 加入新标的只初始化其模型/窗口；未变标的模型/相关性历史不随全universe_version清空。若现有MMRS correlation只支持全reset，扩展原生owner按asset保留样本，不能Python复制窗口。
- 增员使预算重算时先在MMRS验证既有占用与新预算；不能把同一equity重复分配给不同批次。新标的相关性缺数时延迟它新增订单，已有可证明风险范围继续；存在持仓资产缺关键风险数据时，MMRS可拒绝依赖该事实的订单，不能承诺无条件局部独立。

这里改变的是scope与调度职责，不删组合风险。具体MMRS增量asset/correlation合同要在源码输入冻结前完成并复核；没有完整风险证明不靠局部ready绕过。

## 6. NT membership退役与原生保留边界

退役范围：controller数据prepare/fence/poll阶段、node业务命令队列/receipt编排/全局membership门禁、DataClient/PyO3仅服务业务membership的接口、Binance pending/prepared业务流程、membership_gate和冻结全表business producer映射。

保留范围：NT连接/任务取消、book sequence/overlap/replay、独立同步identity、metadata事务、原生订阅引用计数、socket限流、缓存与订单持仓持久化、execution reconciliation和必要FIFO quiescence证据。不能改raw sender绕过旧数据失效保护。

“不触碰NT锁”指不新增/替换底层Mutex、不改锁顺序/Cache owner、不盲目移走metadata锁；删除外挂business模块及自有gate属于本次退役。原生有限重连定时器、限流等待不属于业务轮询，保留其协议必要性。

热删先ready=false→阻止普通submit/modify→原生撤单及NT终态→最后消费者unsubscribe。book cache默认保留；NT cache.purge_instrument:4994会清多个事实域，不能作热删快捷键。正常stop保留仓位，未平仓标的继续NT托管与对账。不会用ready替代订单、持仓、durable retirement或quarantine。

## 7. 行数缩减目标：实测基线与估算

以物理非空代码/声明行为可比口径，禁止靠压缩多语句或藏helper达标。以下目标是设计估算，未施工，非已完成结果。

| 对象 | 当前实测 | 目标 |
|---|---:|---:|
| Python on_quote（174–188） | 15行，本来已<50 | 15–30行；重点将其变为真实唯一决策入口 |
| 当前实际_on_l2（297–346） | 50行 | 数据回调10–20行，仅就绪/事实事件；删除报价流程 |
| execute_plan（366–452） | 87行 | 25–45行执行入口；安全验证由typed owner/API承接，不藏原代码 |
| _dispatch_cut_current（274–295） | 22行 | 8–15行策略dispatch入口，原生事实校验复用 |
| Bridge Python共5文件 | 142行，含测试33行；生产109行 | 生产80–120行总量；每函数<50，无公式/窗口/状态机。增加OrderFactory薄转换可能不减少净行数 |
| lattice-py/src | 1516行 | 500–800行，typed wire/错误转换/导出；语义移到真实native owner |
| netting_service.py | 621行 | 180–260行transport/orchestration；删除数学、全scope扫描与诊断调度 |
| universe_controller.py | 777行 | 200–320行，含热增删/持久化/幂等，不再保留多phase数据membership轮询 |
| l2_inventory_mm.py | 489行 | 220–300行（含order callbacks/stop），on_quote<50 |

不承诺全仓净删等量行数：正确归属会增加MMRS/Lattice策略typed接口及测试。验收必须列旧函数删除/公式owner迁移表与新热路径调用图，证明没有把621行挪到另一个helper冒充瘦身。NT vendor大文件含测试，未经精确依赖删留分析不猜其最终LOC。

## 8. 实施分组、具体文件和验收（只在批准后）

### A. Contract与owner冻结

涉及：NT原生book事件、MMRS quote pipeline/risk context、Lattice strategy quantity、SIM metrics聚合。先列每个退出接口的caller/事实替代，明确定义OFI、premium能力边界、B基线与floor单位。若premium需新增算法，先交精确公式补充稿，不猜系数。

验收：每项公式/可变状态恰有一owner；原生事件缺口有明确producer与consumer；无双ready准入。

### B. NT数据层去业务化

文件：NT crates/live/src/node/{mod,state}.rs、common DataClient/messages/producer接口、adapters/binance/src/futures/{data,producer}.rs、websocket/streams/{client,handler,outcome}.rs，以及受影响Python绑定。

先写针对epoch域混用、旧snapshot晚返回、unsubscribe/reconnect/stop交错的行为回归；再删除business caller并恢复独立sync identity。无新锁仲裁器，不提高queue容量掩盖。原生策略事件可读当前同步事实。

### C. MMRS数学与风险收口

文件：vendor/market-maker-rs/src/{analytics,market_state,strategy,risk}相关原owner；crates/lattice-py/src/netting_{model,policy,correlation}.rs；quotes/layer_prices.py；strategies/netting_service.py。

把窗口/估计有效期、最终绝对价格组合、level价格、组合risk算术归MMRS，优先扩已有API。保留κ prior10000和γ/κ未校准证据，不擅自校准。q*不搬进MMRS。floor<2.5bps配置拒绝、floor边界及tick后几何测试必须覆盖。

### D. Lattice策略与SIM收口

文件：crates/lattice-adapter/src/{target_inventory,maker_inventory,sim_attribution}.rs、crates/lattice-runtime/src/lib.rs及明确的策略Rust模块、vendor/microstructure-sim/metrics/src/{microstructure,performance}.rs、lattice-py/netting_sim.rs。

q*/倾斜迁移唯一实现；风险约束从quantity代码分离到MMRS，避免双侧隐蔽缩量。SIM保留现有MicrostructureTracker markout计算与rolling_signal，接管adapter指标聚合；不使用SIM另一套A&S/订单簿作为报价/事实源。

### E. 订阅/ready/热路径瘦身

文件：strategies/{l2_inventory_mm,universe_controller,netting_service,control_socket,observability}.py、runtime_support/bounded_event_sink.py、bridge/{nt_to_mmrs,mmrs_to_nt,native_book_projection}.py、run.py。

单调度owner、batch=3默认、局部ready、模型增量membership、唯一on_quote决策，移除callback内pump及I/O共享阻塞。控制回复worker发送，observability worker独占I/O且保留关键证据pin。

### F. 冻结、一次构建与有界canonical验收

所有组源码完成、自审及独立复核后冻结commit+dirty manifest，统一一次native构建；NT改动涉及wheel则构建安装对应canonical wheel，Lattice单独产物，fresh import核实加载路径/hash。失败/增加构建次数如实披露。

批准后的验证矩阵：

- 20标的数据准备同时最多3，批次推进事件驱动；第一个batch不等后续标的模型就绪即可继续收数。
- 单标的缺snapshot/gap/timeout不冻结其他数据消费；旧snapshot、周期旧book、晚回调不得ready=true。
- q*与弱侧公式迁移前后golden一致，强侧B与风险后处理分报；MMRS floor每侧≥2.5bps，无第二中轴；原始Z不截断成target信号。
- 同一NT q/account scope、双侧pending/inflight、budget重分配不超用equity；ready=false持仓仍在风险scope。
- SIMD markout缺数保持unavailable，不回填、不在bridge重算；源事件全部来自NT。
- canonical `run.py --config config/sandbox.json`有界运行：20/20数据ready、无ERROR/Fenced、每iid持续事件；记录queue曲线、入出速率、dispatch延迟与突发回落。batch≤3本身不保证持续流量可消费，须测真实吞吐。
- 准入完成后再完整最终Python/Rust回归，披露skip/filtered out/失败；同链热增第21与热删，证明原成员连续性、订单终态与共享订阅边界。
- 凭证只继承项目合法环境，不打印、不读外部凭证；永不启用Testnet。Production readiness保持DEFERRED。

测试目标优先复用tests/rebuild/test_{universe_controller,native_bounded_book_projection,strategy_callbacks,service,book_projection_wire,native_membership_concurrency_owner}.py及真实Rust owner测试；新增batch/ready语义回归，退役不再适用的membership结构字符串测试。仅改测试期待不是修复。

## 9. 最终状态

本报告为全面静态审计与可审查方案。源码缺陷、静态风险、接口缺口与未来验收已分开。Fenced完整运行因果、性能上限、最终LOC和20/20验收尚未验证，不升级PASS。

等待用户明确回复“同意该方案”后，才按依赖分组施工；之前不改主干代码、不构建、不安装、不启动Sandbox。
