# 系统架构审计、业务归类与并发重构方案

状态：PROPOSED / 等待用户明确“同意”；本报告不授权施工。
审计日期：2026-10-30。项目：`/root/lattice-native-integration`。
主仓 HEAD：`fd5018d9ea908b2ff4d3f42ca8f99bcf88f0eed1`。
NT HEAD：`3fc1808c70fd091851434ee7145fee7ceef00c33`。
审计对象是当前工作树，含既有 dirty 文件，不能只用两个 commit 描述全部输入。NT dirty 为 `crates/live/src/node/state.rs`。本轮没有修改代码、构建、安装、运行测试或启动节点；只写本报告及扫描清单。

## 1. 结论与证据边界

业务 membership 应从 NT 的业务命令编排和发布门禁中剥离，由 LATTICE 单一策略 owner 管理标的意图、局部就绪和分批订阅。桥只转换、提取、调用。`ready_status[iid]` 表示策略当前是否允许该标的进入报价，不承担 NT 订单、持仓、连接或盘口事实记录。

当前已确认：

1. LiveNode membership future 与行情 dispatch 并行，不是整个行情线程在同步等待 membership；但多个控制面入口以 `membership_tasks.is_empty()` 作为全局门禁，存在跨标的耦合。
2. Binance 部分路径把 book 同步 epoch 与 membership epoch 混用；这会在不相等时拒绝缓存增量。静态分支确定，是否触发了历史运行尚未证明。
3. snapshot 的 Fenced 来自 producer 已退休/代际不匹配等发布所有权检查。底层是 unbounded channel，没有“队列达到1759即Fenced”的分支。
4. owner 热路径还可能被 observability 锁内磁盘 I/O、同步控制回复和重复生命周期调度拖慢。减少订阅并发不能消除这些持续消费成本。
5. 原生 Python 策略没有 `on_book_snapshot`；实际接口为 `on_book_deltas`、`on_book_depth`、`on_book`。`on_book` 是周期 Cache 快照，不等价于初始同步完成。

历史运行仍是失败证据：出现 `Failed to send snapshot: Fenced`、data_queue 峰值1759，未证明20/20 Active。该事实不因本报告升级为已修复。峰值不是持续积压证明，更不是与 Fenced 的因果证明。

## 2. 全量扫描覆盖

逐文件 SHA256、行数与命中行号见同目录 `2026-10-30-membership-architecture-scan.json`：共1438个源码/接口文件，1121901行。扫描所有文件文本，再深审 canonical Binance Futures → LiveNode → DataEngine/Cache → Lattice caller。模式匹配含测试/生成代码，命中不自动等于违规。

| 范围 | 文件/行数 | 审查深度 |
|---|---:|---|
| bridge Python | 5 / 142 | 全文阅读 |
| strategies Python | 6 / 2566 | 全文阅读 |
| lattice-adapter Rust src | 5 / 1513 | 全文阅读 |
| lattice-py Rust src | 5 / 1516 | 全文阅读 |
| runtime_support、quotes、run.py、控制CLI | 7 / 1677 | 全文阅读，追踪热路径 |
| NT adapters Rust+Python | 1329 / 958581 | 全文件扫描分类；深审Binance Futures；其他venue未逐行语义认证 |
| NT live Rust | 28 / 62764 | 全文件扫描，重点node/runner/Python绑定 |
| NT common Cache Rust | 13 / 27737 | 全文件扫描，重点book、持久化与清理 |
| NT data Rust | 30 / 50655 | 全文件扫描，重点订阅、BookUpdater和snapshotter |
| 其余补读 | 详见清单 | Lattice runtime、Cache绑定、producer runner、trading Python绑定/接口 |

其他venue的sleep、协议重试、生成解码器循环不列为本轮canonical故障违规；没有声称近百万行均已逐行证明正确。涉及 canonical 路径的违规和风险逐项列在下节。Bridge纯Python五文件未发现membership业务、锁、sleep或数量公式。

## 3. 违规代码审计清单

路径相对项目根；`NT/` 简写 `vendor/nautilus-trader/`。高/中为静态架构优先级，不代表已经动态复现死锁。

| ID | 文件:行 / 函数 | 证据与问题 | 归位/处理建议 |
|---|---|---|---|
| A01 高 | NT/crates/live/src/node/mod.rs:1971、2044、2054、2319 / run owner loop | protection、scope apply、retirement、reconciliation以membership全空为前提；一个标的准备影响其他标的控制面 | 删除业务membership编排；保留原生execution owner冲突约束，不直接放开所有REST任务 |
| A02 高 | 同文件:2032 / next_membership_command drain | while一次取出全部命令并创建future，没有策略层批宽限制 | Lattice只提交当前batch；NT不负责选批次 |
| A03 高 | NT/crates/adapters/binance/src/futures/data.rs:2391、2632、2744、2903 / begin_membership_prepare/fence | 全局membership_gate跨旧操作ACK/metadata；prepare在新ACK前释放；fence仍跨两池unsubscribe/drain。是异步串行化，不是同步锁卡住DataEngine | 取消业务全局gate/prepare/fence控制状态，保留transport原生订阅与drain责任 |
| A04 高 | 同文件:958、1145、2582、2973 / handle_ws_message、reconnect、prepare、subscribe_book_deltas | buffer epoch来自两种域，却与producer membership epoch比较；legacy/reconnect与membership路径不一致 | 恢复独立book-sync epoch；业务membership退出feed publication；不能只降低并发掩盖 |
| A05 高 | NT/.../futures/producer.rs:74、95、148；streams/client.rs:302、893 / snapshot、send、bind_callback_owner | 冻结全instrument→membership映射，与可变registry共享；后续generation替换可拒绝旧producer。业务世代渗入每帧feed | 移除业务membership publication overlay；保留原生连接/同步任务失效机制及需要的FIFO生命周期能力 |
| A06 中高 | NT/.../streams/client.rs:632、674 / wait_membership | 每1ms重扫receipt，无内部独立deadline；依赖外层timeout | 业务等待随membership接口退役；若保留原生ACK await，必须复用原生事件完成机制，不再另建receipt轮询表 |
| A07 中 | NT/.../futures/data.rs:1706、1728、2652 / buffer waits、prepare | buffer每100ms轮询，prepare又yield等callback consumed | 业务prepare等待删除；book recovery仍由NT管理，是否改其原生等待方式另立变更，当前方案不改NT锁/调度机制 |
| A08 中 | NT/.../futures/data.rs:637 / metadata refresh | metadata mutex跨HTTP和发布，潜在长等待，但也保护parser/generation事务一致性 | 本次不动；不得简单移锁而引入旧响应晚发布。策略仅避免重复触发metadata刷新 |
| A09 中 | NT/.../futures/producer.rs:96；common/src/live/runner.rs:57 / send | 全registry锁内再锁单producer sender；buffer→registry嵌套在data.rs:954 | 业务registry退役后减去这一层；不改底层sender锁。没有发现可证的反向锁序自锁，不称死锁 |
| A10 高 | runtime_support/bounded_event_sink.py:930、934、821；strategies/l2_inventory_mm.py:409 / append与enqueue_reference | worker持_reference_lock执行writer.append（含目录检查/os.write）；策略enqueue也取该锁，可把磁盘延迟传回NT owner | writer独占I/O和引用提交；owner仅有界内存投递，保留durable pin语义，不旁路关键证据 |
| A11 高 | strategies/control_socket.py:103、119、132、40 / pump、send response | owner同步sendto；socket timeout .1；单pump最多默认128条，可能累计占用事件线程 | 收发worker负责回复；owner按有界命令/时间预算只投递结果 |
| A12 中高 | strategies/l2_inventory_mm.py:133、175、208、216、241、245、304；control_socket.py:187 / callbacks与RuntimeIO.pump | timer及多市场回调重复control drain/controller progress/protection/retirement | 单策略调度owner；行情回调只处理该标的事实与报价触发，批次推进只由就绪变化排入下一轮 |
| A13 中高 | strategies/netting_service.py:203；crates/lattice-py/src/netting_sim.rs:265 / resolver、snapshot | 每次pump序列化最多5000条nt_raw历史再枚举symbol驱动SIM deadline；诊断历史被当调度索引 | native SIM维护已有pending horizon的唯一索引；策略timer调用原生resolve，不复制历史账本 |
| A14 中高 | strategies/universe_controller.py:108、172、618 / runtime_operations、progress | SCOPE_PENDING/PREPARING/RECONCILING/FENCING/RETIRING流程表及多次全历史扫描；完成记录无明确清理边界 | 删除数据membership业务状态机；保留有界控制幂等记录及独立execution操作receipt |
| A15 中 | 同文件:395、403、509、310、332 / poll phases | Python deadline只在部分phase消费；receipt缺失可继续pending；native另有deadline | 单策略批次timer与明确失败终态；execution原生deadline不另做事实判断 |
| A16 中 | crates/lattice-py/src/netting_model.rs:339、359、375、531；netting_policy.rs:124 / quote、quantity | 薄绑定包含时间比较、model组合、target/circuit编排和ladder组合；虽公式调用原生，业务组合仍在binding | 移入Lattice Rust策略/model owner，PyO3仅解析/调用/返回。MMRS/SIM原计算owner保持唯一 |
| A17 中 | crates/lattice-adapter/src/target_inventory.rs:42；maker_inventory.rs:81 | q*与数量倾斜明确为Lattice业务，放名为adapter的模块易混边界；并非重复计算证据 | 移至Lattice策略Rust模块，删除旧位置/转调用壳，不能Python再实现一遍公式 |
| A18 中 | strategies/universe_controller.py:605、748 / hot-add base_qty | 要求正base_qty并存origins，但当前数量链没有consumer | 明确定义或删除无效配置；不能声称它控制实际下单量，禁止自行猜其新语义 |
| A19 中 | strategies/netting_service.py:54、531；maker_ladder.rs:112 / baselines、weights | service允许非等额baseline，caller却总传1权重，下游要求比例一致 | 策略预算owner输出一致schema；保持ladder唯一约束 |
| A20 低中 | strategies/l2_inventory_mm.py:133、483；control_socket.py:179、327 | 两个timer注册入口，started bookkeeping不一致 | 单一start/stop入口，保留managed stop语义 |

边界补充：`lattice-py/src/lib.rs:42/65`和`lattice-runtime/src/lib.rs:212`存在caller bool admission；当前controller确实校验多项receipt，不能描述成无保护。重构后ready bool只在策略owner内写，任何公开控制命令不得直接传true激活。`bridge/native_book_projection.py:24`的None分支、`nt_to_mmrs.py`的字段存在性检查、decimal解析属于转换与错误处理，不能机械地因为出现if就搬成策略政策。

## 4. 必须保留的原生机制

- DataEngine创建/更新OrderBook、Cache持久化、订单/持仓/撮合/对账事实，均留NT。BookUpdater在 `NT/crates/data/src/engine/book.rs:98` 应用delta，优先级10注册于engine/mod.rs:279、4166，早于普通策略回调。
- Binance `U/u/pu`连续性、HTTP snapshot overlap/replay、reconnect与book同步epoch、旧HTTP结果失效和buffer限额，留adapter（data.rs:1303、1392、1145、1277）。策略不能另做第二盘口或协议sequence判定。
- transport pooling、限额、连接epoch、请求ACK、订阅引用计数和最后消费者释放，留NT。分批3个也要遵守原有限流。
- 原生producer FIFO fence证明的是前缀同步dispatch消费，不能由bool替代，也不证明book应用成功。`common/src/live/runner.rs:77`、`live/src/runner.rs:429`。
- LiveNode metadata-before-exec和startup reconciliation属于账户/执行启动约束，不因为移除市场就绪全局等待就删除（node/mod.rs:1521、1667、1704）。
- execution ingress、撤单终态、pending/inflight、账户scope、position事实和持久化退休保留。正常managed stop撤单保留仓位；移出报价universe不等于持仓归零。持仓未消失的标的继续由NT保管和reconcile，不能直接删除事实。

## 5. 业务归类目标

| 责任 | 目标owner | Bridge允许内容 |
|---|---|---|
| 行情接入/重连/sequence/snapshot+replay/盘口/缓存 | NT Adapter→DataEngine→Cache | 从同一Cache取detached view、类型转换 |
| 模拟撮合/OrderFactory/订单及账户持久化 | NT | 传明确参数调用原生factory，返回原生对象 |
| 标的集合、增删意图、分批/重试/超时、ready_status | Lattice策略单owner | 事件字段及iid转换，不判政策 |
| q*、q_eff、consistency数量倾斜、策略动作组合 | Lattice Rust策略模块 | 调用一次typed策略接口、转换结果 |
| 报价公式、spread/风险计算 | MMRS | 提取MMRS结果；不重算 |
| markout/毒性/既有SIM信号 | SIM | 传递原生事实及结果；不维护第二成交记录 |
| 组合净仓q、occupied/inflight事实 | NT Portfolio/Cache | 账户scope转换；策略读取同一事实用于业务决策 |
| 观测落盘 | 独立sink worker | bounded enqueue，禁止热路径文件I/O等待 |

“桥严禁if-else业务逻辑”的落地标准是禁止政策分支、时间比较、状态推进和公式，而不是禁止必要的Option/异常/格式解析。Bridge中的OrderFactory只接收已经决定的side/price/qty/post_only等参数；admission、证据pin和submit由策略owner完成。不会因为移动文件就认定职责已移交；必须查调用者和可变状态owner。

## 6. 重构方案：局部就绪与分批平滑订阅

### 6.1 状态最小化

Lattice唯一可写状态：

- `desired_members`：策略期望报价的iid集合，复用现有RuntimeUniverse成员意图，不再保留与之并行的membership状态机。
- `ready_status: dict[iid, bool]`：只表示本地策略可报价；新增/取消/断线/数据失效时立即false。
- `pending_subscriptions`：去重FIFO；`inflight_batch`最多3个iid；一个批次deadline timer。
- 有界诊断reason与控制幂等缓存：不参与是否可交易的第二判断。完成操作及时移出active表。

这些状态归同一策略event owner。ready dict可以是策略内派生视图；不能同时再用Rust Universe Active和Python bool分别做独立准入。方案要求选一个权威准入读取点：策略的单一`can_quote(iid)`消费当前ready与既有风险/账户事实；RuntimeUniverse不再存第二套市场ready判定。成员热增删identity可保留，不继续与feed同步epoch复用。

如为保护取消后晚回调保留本地request identity，只用于关联请求/诊断，不作为NT连接世代事实。不得重建复杂epoch审批链。

### 6.2 订阅调度

1. on_start只把期望成员入队。调度器从队列取最多3个，先置false，再沿原生subscribe_book_deltas订阅L2及必要关联流；不能一次向NT提交全部20个future。
2. 保留3作为策略batch配置默认值，不改NT socket池、锁、限流器或队列容量。关联quote/trade/status订阅同样纳入该iid一次调度，不能先把其他所有流全量发出。
3. 原生事件更新某iid的ready；当前batch所有iid完成，才投递一次策略调度事件发下一批。不要在callback递归发下一批，不用sleep/while等待，不在市场每tick全表扫描。
4. 首批已ready标的可持续处理与报价；不等待全20就绪。最终验收仍要20/20同时ready。
5. batch timer超时：失败iid保持false，记录明确原因，停止自动扩批；已有ready标的不被全局暂停。用户控制或有界重试政策可重试失败iid，不能无限重试，也不把pending改为ready。
6. 热增同样进入唯一FIFO；热删先false并移出queue/inflight，再走原生unsubscribe/策略撤单与独立execution保管流程。

20个启动成员按3个一批意味着多个调度轮次；完成轮次由实际事件决定，不预先用sleep排列时间。

### 6.3 就绪事件的真实可行性与缺口

现有API：`NT/crates/trading/src/python/strategy.rs:701/710/719`与`python/nautilus_trader/trading/__init__.pyi:619`，可用on_book_deltas/on_book_depth/on_book。没有on_book_snapshot。

优先通过managed L2 subscription的on_book_deltas读取已更新NT Cache；不在策略再apply delta。book存在、L2类型、更新、双边正价量、非交叉和新鲜性是当前内容质量检查，调用原生完整性方法而非重写sequence逻辑。`cache.order_book_snapshot`（common/src/python/cache.rs:806）只有内容/ts/update_count，没有当前同步世代状态。

**明确的接口缺口：现有回调/Cache投影不足以单独证明“当前重连已重新同步”。** 空book在订阅时就可创建（engine/mod.rs:4139），旧book也可能仍有非零计数；on_book周期快照不能独立放行。不能写出一个仅凭非None即true的伪方案。

批准后先核实并复用现有原生连接/status路由能否向策略提供同步失效/恢复事实。若缺少，需在NT现有book-sync状态发生处导出一个最小只读事实事件（iid、连接/同步身份、synced/invalidated），通过现有msgbus派发；不新增底层状态机、锁、锁顺序、worker或平行账本。这个接口是本方案的一部分，属于必要native事件接线，不是策略另做同步验证。若现有结构根本没有可靠事实owner可导出，须保持该接口项BLOCKED并补充可审查设计，不能假装已存在事件。

策略收到当前有效同步事实且同一NT Cache内容可用，才设置ready=true；disconnect/gap/resync/remove/stop立即false。晚到旧book事件不能在没有当前同步事实时重开ready。就绪判定采用同一策略owner单次处理，避免跨线程dict写入。

### 6.4 从底层剥离业务membership的具体范围

删除候选必须整条caller同步退役，而非删安全检查后沿用旧caller：

- Lattice controller的data prepare/fence polling phases、scope/ready全局等待与永久operation历史。
- NT node business membership command queue、concurrent membership task编排和相关全局`is_empty`门禁。
- DataClient trait/command/receipt/PyO3中仅服务此业务membership的入口。
- Binance pending/prepared业务receipt、membership_gate、business epoch publication overlay、冻结全表producer bindings。
- 保留并解耦transport连接/订阅与book同步generation；不能删除旧snapshot失效检查，也不能改raw sender绕过原生生命周期保护。

共享使用的FIFO marker、execution/retirement事实接口不随名字含membership就盲删。批准后的第一组改动须建立调用图和引用归零清单：每个被删接口列最后caller、原事实功能、保留后原生路径。与execution scope绑定的现有接口必须拆解后才能删业务命名；不能先把对账边界放开。

### 6.5 不触碰NT锁机制的约束

- 不增加/替换NT Mutex/RwLock，不改变底层锁顺序，不给NT并发加仲裁器，不提高队列/超时掩盖问题。
- 通过减少调用、取消业务全局gate所在模块、移除重复状态与策略事件调度降低竞争。删除业务模块自有锁不同于重设计NT原生锁。
- metadata refresh事务锁、transport pool锁、Cache owner线程及原生sender FIFO原子性保留。
- 分批3只能限制订阅/HTTP同步突发，无法保证20个活跃行情流的总到达率低于消费能力。必须同时处理A10–A13的消费者热路径；禁止丢弃L2增量、第二盘口、旁路runner。

## 7. 热删、停机与持久化

1. 标的业务ready先false，阻止普通submit/modify；从待发/当前批移除，取消对应batch超时项。
2. 原生取消该策略owned订单并等待NT终态；未完成不得声称清理成功。
3. 只有最后消费者离开才释放data subscription/updater；DataEngine unsubscribe不自动evict Cache book（engine/mod.rs:3351、3675）。默认保留缓存历史，不擅自purge。
4. `cache.purge_instrument`（cache/mod.rs:4994）会连同book/quote/trade/索引清理，不能当普通热删操作。
5. 持仓继续由NT和reconciliation跟踪；正常stop保留仓位。不能把“报价universe已移除”升级为“订单/仓位/事实全部清除”。
6. 原生retirement的保护/零残留条件属于独立执行验收，不用ready bool替代。不得截断事件链或绕过quarantine。

## 8. 批准后的依赖顺序与验收门槛（本轮未执行）

1. 冻结本报告对应工作树输入，补接口删留引用表与同步事实事件contract；定义恢复/失效/旧事件测试。先审设计contract，不构建。
2. 按独占文件分组：Lattice单owner批次/ready；Bridge与PyO3瘦身；NT业务membership退役及原生事实事件接线；观测/控制热路径解阻。共享caller由父流程统一整合。
3. 源码自审与独立复核：无双账本/双ready owner，NT协议与锁机制不变，旧API无caller。关键测试覆盖实际失败机制，不以源字符串检查替代行为测试。
4. 所有源码/接口整合完成后冻结输入，统一一次native构建，按实际涉及NT接口决定wheel构建；若改NT则须构建安装NT wheel。分报source/build/install/fresh import，dirty也须manifest绑定。不得边修边盲目重建。
5. 先跑最小必要单元/集成门禁，再同一canonical `run.py --config config/sandbox.json`有界运行。永不启用Testnet。
6. Sandbox准入：20/20同时ready；日志无未解释ERROR/Fenced；记录batch≤3、原生同步事实、Cache内容、各iid持续事件。记录queue时间序列、入出速率/dispatch耗时/最大等待，不只最大len。验收窗口内没有持续上升且突发能回落；具体窗口/延迟预算在跑前写入验收contract，不事后挑选样本。
7. 达成准入后再完整最终源码/安装产物回归，披露fail/skip/filtered out；随后同canonical链热增第21及热删，验证原标的连续性、订单终态、共享订阅释放边界及剩余持仓管理。
8. Production readiness保持DEFERRED；Sandbox通过不升级Production。

分批机制通过不是Fenced修复验收；无Fenced也不自动证明同步正确。须同时验证legacy subscribe、membership退役后普通路径、reconnect、取消中snapshot晚返回、删除后晚callback、旧连接frame、snapshot/replay连续性及停止竞态。

## 9. 本轮交付与批准门禁

交付：本报告、完整逐文件扫描清单。只读审计和方案完成，运行问题尚未修复或验收。

等待用户明确回复“同意”后才实施本报告范围；在此之前不修改主干代码、不构建、不安装、不运行Sandbox。已存在dirty改动原样保留，不归因成本轮施工。
