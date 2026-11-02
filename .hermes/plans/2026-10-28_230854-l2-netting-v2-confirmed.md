# L2库存NETTING重建：V2确认版施工、数字证明及自审

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task only after cross-check. 本轮最后明确要求“不直接施工”，故仅核查、计算和编写本文；不执行清理、业务改动、构建或启动。

**Goal:** 按V2重建唯一NT事实/执行→MMRS价格风险→LATTICE数量/层价→NT执行→SIM归因→NT Redis链路，20标的10000USDT持续NETTING Sandbox。

**Architecture:** V2所有已定owner/禁止项保持，本文确认项优先于V2旧未决项。桥仅typed转换/原生调用；层价只在quotes/layer_prices.py，数量倾斜与分配复用原Rust子集；NT唯一管理执行及保护动作生命周期。

**Tech Stack:** NT6165705c88f85d495c9d254179e6eb7743fedf5a，MMRS16299cf882bfa2dfc0464ad92661677023ab0147，SIM5791c7a7bfd9b0e485e68a55bb7c24d4123d4b7f，Rust1.98.0，Python3.12.3。

---

## 1. 文档范围与已确认决定

本文件与V2完整技术文档 `.hermes/plans/2026-10-28_224408-l2-netting-rebuild-v2.md`共同构成完整施工规格；发生冲突以本文及当前用户原文为准。上一版NT网格方案不再适用。本文覆盖新增四层数量链、动态分配、数字、清理和验收更新，不恢复历史HEDGE施工待办。

已确认、不再询问：
- γ0.5、horizon3600000ms、OFI window5000ms、κ10000作为原生运行时初始状态，全部source=APPROVED_PRIOR_UNCALIBRATED_BORROWED。τ/window另标PENDING_RUNTIME_ESTIMATION，不把prior称fit；fit失效回prior。业务JSON不写这些运行时值。原生启动状态必有明示初始化数据，不把常量隐去后声称动态估计。
- min_notional是发单门槛；预算/取整错误报告具体参数，不提高风险预算、不静默省略。
- 使用已实装MMRS分配；不自写RiskParity。
- managed stop仅撤单，持仓保留。极端动作只在批准硬线/手动指令及本次新增capital_allocation临界规则下走NT reduce-only。
- 获批施工后可清旧m0目录及旧归档等，保护canonical产物/源码/配置/NT基础，目标10GB不足报告。
- NT网格、几何公式、NT skew与MMRS scale_order_size均不迁入；线性价格r±Nδ归quotes。

“最后等交叉核对不施工”优先于段落中的“前置必须执行”。本轮实际删除=0字节；不能把允许删除误当已经删除。

## 2. 当前原生能力核查：MultiUnderlyingManager

### 已实装、Rust可调用
固定MMRS `src/multi_underlying/mod.rs:32–35`公开导出；`manager.rs`：
- new(total_capital):43；with_max_underlyings:66；add_underlying:98。
- update_price、update_greeks、update_position_value更新原生计算输入；set_correlation:173。
- reallocate_capital:353；get_state:151→UnderlyingState.allocated_capital。
- inverse_volatility_allocations_checked:421公开、checked错误传播，输入capital和vols。
- allocate_risk_parity:454调用倒数波动率函数，使用UnderlyingState.vega作为σ代理；不读correlations或position_value计算权重。
- 默认max_underlyings=10，必须显式20，否则第11个注册失败。
- allocate_volatility_weighted:474是按波动率正比，不是倒数，不能选错。

已有LATTICE `crates/lattice-adapter/src/live_portfolio.rs:191–224`真实构造manager、将volatility传vega、reallocate/read allocated_capital；`maker_batch_risk.rs:531`也调用原生checked倒数波动率。这证明源/API及旧caller存在，不证明重建运行态已接通。旧大风险层不整套迁入。

### 限制和接法
1. 该RiskParity是inverse-vol，不是协方差ERC；不得称相关性驱动RiskParity。使用用户允许的“波动率倒数”路径，输入真实MMRSσ，20个完整有序active成员；缺失/≤0σ在接线前明确拒绝，不使用native unit-weight fallback冒充真实σ。
2. manager.reallocate_capital返回()且内部if let Ok会保留旧分配而不报错，不能信任调用完成即成功。优先调用同owner公开checked接口返回错误；需要完整manager接口时在MMRS原owner增加checked公开方法并复用原函数，不在桥复制分配公式。
3. CorrelationMatrix/PortfolioRiskCalculator承担相关性风险；NT Portfolio/订单提供真实库存/占用。manager的state只能是计算输入投影，不当第二持仓账本。
4. capital_allocation的单位必须明确：manager分配的是传入总capital单位。默认用实际权益10000作资本池，则等σ每标的500；不能以gross2自动把capital写20000。若另输出名义敞口预算，字段必须区别，不乘杠杆扩大总风险。
5. 用户要求示例某标的1000可由不等σ得到：该标的σ=1，其余19标的σ=19/9，原生逆波动率结果1000，其余各9000/19≈473.6842，合计10000。单位σ为示例统一尺度，不是真实市场估计。相关性/库存只另做原生风险准入，不假称该allocation公式消费了它们。
6. NT Portfolio.net_exposures(venue, account_id?, target_currency?)存在（portfolio.rs:587），返回按currency聚合Map，不直接返回20标的分配，不可用USDT净额替代gross和逐标的检查。用于交叉验证，不自写RiskParity。
7. 需在最终安装产物验证完整调用/错误路径；本轮不编译不初始化交易客户端，无runtime PASS。

## 3. 四层数量链：正式规格

设每层venue门槛m_i（例子统一5U），层数L，基准倍数M_i≥1。所有notional为USDT，不把notional称base quantity。

### 第一层：基准
每层B0_i=M_i×m_i；side total为ΣB0_i。M_i是明示策略参数，经预算、step和所有层价可执行性校验，不是无限补量手段。总双侧pending最坏情况须进入唯一原生风险准入。

### 第二层：数量倾斜
复用maker_inventory原有线性tilt/weight数学，删除Target、HEDGE、gross/net headroom和第二pending事实。输入同一个NT q，单位转换同mid；中性参考q=0。
为给例子可复验，定义“库存偏多50%”为q×mid/数量倾斜尺度=+0.5，而不是50%账户净风险；倾斜尺度是已批准capital_allocation的派生尺度，不创造第二q。
用中性权重0.5的既有tilt等价归一化系数：buy=1−x，sell=1+x，x为旧tilt规则的规范化库存；实际实现复用原算式，不在Python写第二公式。减侧系数floor由m_i/B0_i=1/M_i得出，不拍固定floor。保留预算守恒是否由floor破坏须测试，floor导致的预算增长不得越分配上限，超限报错。

### 第三层：共享线性缩减
u=原生已占用名义/C。0.8为本次确认缩减阈值，不能和组合配置utilization0.5混成同一个量。
raw=1−max(0,u−0.8)/0.2。
为保持两侧**同一个系数**：min_scale=max_{所有启用side,level}(m_i/B_tilt_side_i)；k=max(min_scale,raw)，u<1时保证0<k≤1。分别取两侧不同k会破坏“两侧同比缩”。若任意tilted预算<m_i或k>1，报参数错误。
B_final_side_i=k×B_tilt_side_i。非均匀权重时按最终分层后的逐层预算求floor，不按side总额的5U门槛误算。

### 第四层：临界reduce-only
本次指令新增u达到1时触发，覆盖上一轮“cap触顶一律不flatten”的相应范围：仅**这个明确定义的capital_allocation临界保护**是新增授权，不扩展为所有cap自动flatten。
动作沿NT：阻止该标的新开仓→撤销该标的原生订单→确认终态及晚到fill→按最新NT净仓发reduce-only→直到已占用低于安全线。旧“网格挂单”在此解释为本策略线性多档，不引入网格。
安全线采用已给定缩减起点0.8C作为方案默认，并明确标记为设计推导，不称用户已单独批准具体回归线。reduce-only初始走被动，紧急是否允许taker、deadline/最大尝试等使用批准NT保护政策，不自行无限循环。既有持仓为0而pending使u≥1时只撤单，不能无仓位发减仓；allocation下降也应按同一规则评估。

风险计算的阈值/占用判定在MMRS或NT原生保护owner；撤单/等待/减仓生命周期在NT。不把第4层写成Python桥恢复状态机。原生若缺“allocation临界动作”需扩原owner并记录能力缺口，不迁旧自研router。

### step与min_notional的真实边界
预算≥5不代表floor之后名义≥5：例如P=101、step=.01，预算5→floorqty=.04→名义4.04，必须报错。不能上调至.05（5.05）却仍称预算守恒。
参数校验使用NT instrument真实价格/step/min_qty/min_notional；检查每个最终订单P_i×Q_i≥m_i且不超过本层预算。不足报告B0、M、q、tilt、k、m、P、step、Q、实际notional、C/u和层权重，停止该决策发单，修参数。不能证明任意市场价格及倍数都必定满足；只能证明合法参数域和每次发单前验证。

### 省略冲突处理
当前请求同时保留“低于门槛层省略”又最后要求“任何层低于门槛报错、不静默省略”。按更严格约束：数量模块可返回不可执行层的typed failure，但策略将整次预算决策判错并记录参数，不静默少发几层。仅明确配置未启用的层可省略；已启用三档不得把3变2伪称通过。此为一致性解释，不重新询问已确认五项。

## 4. 完整数字例子（Decimal工具实际计算，非市场证据）

假设：10000权益，20标的；每层m=5，L=3，等层权重1/3，M=4，所以每侧每层基准20U，每侧60U。倍数4为**示例选择**，不是批准上线配置。示例先在notional域计算；可执行数量另使用真实price/step。

### 4.1 中性首轮
x=0，buy/sell系数1/1，u<0.8，k=1。
- 买每档20U，卖每档20U。
- 每标的买60U、卖60U；20标的共2400U pending候选。
- 若等σ、资本池10000，则C=500，不是1000；上述挂单仍须逐标的/组合风险检查，不因总额小就直接PASS。

### 4.2 库存偏多50%
x=0.5，buy=.5，sell=1.5，逐档倾斜后10U/30U。
- 每档买10、卖30；每侧总30/90；合计仍120。
- 系数floor=5/20=.25，.5合法。偏空对称交换。

### 4.3 C=1000、已占用850
C=1000可由第2节不等σ分配得到，不假装10000/20=1000。
u=.85，raw=.75。
- 中性：min_scale=.25，k=.75；逐档15/15，买卖side各45。
- 偏多50%：min_scale=max(5/10,5/30)=.5，k=.75；逐档买7.5、卖22.5，买侧22.5、卖侧67.5，总90。
- 若850仅包含持仓，增加两侧全部90作为保守候选后940<C；若850已含本轮替换订单，必须NT按实际撤换状态计算，不能重复加或自行净掉。

### 4.4 已占用950的floor例子
u=.95，raw=.25。
- 中性k=.25：逐档5/5，side15/15。
- 偏多50%公共k=.5：逐档5/15，side15/45；不是两侧分别k=.5/.25。
- 但950+60=1010，证明**min_notional floor并不保证敞口安全**。原生最终准入必须拒绝增加敞口；不可为满足最小量突破C，也不能静默缩到5以下。若实际占用仍<1000，不冒称已触发“达到1000”保护；先撤/拒增加敞口、报告不可行预算。该例是必须覆盖的失败测试。

### 4.5 达到1000
u=1，raw=0，但不能按floor继续新挂单。第4层优先：撤原挂单，待NT确认，再只对实际净仓reduce-only；按默认0.8C安全线执行到严格小于800需考虑step，不能声称恰好减200就“低于800”。数量、价位、费用和实际成交后重新读NT占用。若取消pending后已安全，不额外减持仓。无q就不发reduce-only。

### 4.6 maker_ladder与真实quantity例子
收到side总22.5/67.5，等权三层→7.5/22.5每档。为给出可执行例子，假设各层price恰为100、step=.001、min_qty≤.001：买Q=.075，卖Q=.225，名义恰7.5/22.5≥5。
实际层价不同要逐层计算。例如买价99.9、预算7.5、step.001→Q=.075，名义7.4925≥5且≤7.5，剩余预算保留不补量。三层逐一检查。
相反M=1、偏多50%未加floor时买2.5直接失败；P101/step.01/预算5取整4.04失败。这些反例必须留在验收，不许以例子合法就宣称全域安全。

## 5. 报价、数量、风险与模块边界

- quotes/layer_prices.py唯一拥有bid_N=r−Nδ_bid、ask_N=r+Nδ_ask，不用幂、NTGrid、MMRSGrid、不叠skew。
- bridge仅NT typed输入/原生输出转换，不写上述预算、缩减或reduce-only生命周期。
- inventory/maker_inventory.py和maker_ladder.py薄导出既有Rust白名单，数量逻辑不重复写Python。
- 线性缩减按本次明确授权加入既有数量owner，不调用MMRS scale_order_size。临界判定归MMRS/NT保护owner，执行归NT。
- MMRS MultiUnderlyingManager分配只产生计算结果，不成为持仓/账户来源；NT q和实际订单始终权威。
- maker_inventory旧gross/net/hard clipping删除；硬风险仍MMRS/NT单一准入。不把这些硬限额误删成无风控。
- maker_ladder删除原价格生成和强制mid中心条件；数量下取整优先NTinstrument规则，避免两种step算法。
- sink只留当前会话内部未引用sealed segment轮转，512MiB、3份含active；删除泛化外部清理，sink不触发flatten。
- 旧κ曝光只保留无重叠观测，否则删除；自研KappaFit、session审批、Target、HEDGE腿、自研清理runner、旧报价合成和订单镜像不迁。

## 6. 施工任务、文件、测试、提交、构建

### A 前置清理/固定版本
文件：docs/BASELINE.md、docs/DESIGN.md、docs/ACCEPTANCE.md、精确旧代码删除diff。
- 先查进程/FD/maps、Git未提交未推送、cron/systemd与外部引用。
- 可删/root/lattice-m0-release-source但不能以目录已获批为由忽略未保存源代码；先提交保全必要dirty修改/核对引用，然后删除批准旧内容。
- 掃历史evidence/log/event/build/wheel/backup/cache/非canonical target；保护当前/最近证据、canonical release/source/config/NT target/wheel/lock/toolchain/cache。
- 每项记录实际df增量/allocated/hash/原因，目标≥10000000000字节。若不足列缺口和扩容，不清NT基础、不硬跑。
- 当前本轮释放0；free4649533440，缺5350466560，旧m0仍存在。删除后数字必须重测。

### B 原生骨架及数量任务（按依赖）
1. 新建run.py、strategies/l2_inventory_mm.py；NETTING NT Strategy原生订阅/订单/仓位/Redis，run()，无第二runner。
2. bridge/nt_to_mmrs.py：真实OrderBook.bids/asks、TradeTick时间/方向及同q；测试真实类型/gap/未知aggressor。
3. 原生参数owner：初始化批准prior provenance，fit质量及失效回退。window/τ待运行时估计状态显式，JSON移除数值但保留模型政策标识。
4. MMRS GLFT→AdaptiveSpread，quotes线性层价和单位/粗tick/重复层测试。
5. 修改crates/lattice-adapter/src/maker_inventory.rs、maker_ladder.rs：精确保留子集，四层数量的数量部分唯一实现；风险保护原生化。
6. MMRS manager checked分配调用、20注册、动态σ/相关性/库存输入与分配新旧版本；no-data及溢出显式失败。
7. NT原生allocation临界保护动作，旧Python恢复不迁；cancel-only stop保留净仓。
8. 杠杆启动/手动共享owner、#3420及bracket只读、SIM真实on_fill签名、Redis原namespace恢复与purge。
9. sink/status/evidence白名单提取；删除全部旧caller、配置和无关运行入口，旧证据保持历史不改PASS。

各任务先查NT/MMRS/SIM/GitHub固定能力→真实红测→最小实现→绿测→独立review→提交。引用缺口必须记录准确原生API为何不够，不许写源码注释空话。共享入口/绑定由父集成，子代精确文件独占。

### C 集成与次数
阶段本地同owner测试可串行验证骨架→价格→数量→预算保护→manager→杠杆/SIM/Redis，不启动残缺20标的系统。NT骨架阶段Redis已参与，第9步是恢复故障闭合，不在最后才启用。
全源review通过、按依赖提交vendor patch和父repo pointer、freeze commit+hash后，一次协调构建活动：必要NT wheel1次、Lattice release1次分别记账。最终产物安装fresh import/hash/接口核实；一次完整Python/Rust/真实Redis/MMRS/SIM回归活动，失败重跑如实计数，不用旧2106项结果套新wheel。
最终canonical run.py一次启动，同进程先原生恢复原namespace残留，全部门禁满足才20标的放行；持续无截止。stop标PENDING直到用户结束/保护，正常撤单保留仓位。新启动命令须按实际run.py --help固定，不能提前声称旧lattice_live命令仍canonical。

## 7. Sandbox测试与验收报告（待执行，不伪造结果）

原V2测试矩阵继续，新增强制case：
- MMRS源/API/caller/binding/runtime分层；20注册而非默认10；σ1和19/9的1000/9000分配；顺序重排、allocation合计、σ变化、相关性仅风险而非allocation、checked错误不能静默旧权重。
- 中性、偏多/空50%、u=.79/.8/.85/.95/1、双侧公共scale、非等层权重、M=1、step最小量反例；预算越C时拒绝，绝不补下限突破风险。
- 1000临界只撤实际订单、晚到fill、无仓位、allocation下降、跳变超限、重复保护事件、严格安全线、reduce-only不反向开仓、stop仓位保留。
- 参数prior标签/τwindow待估计/fit接管及失效回退、无session审批、不跨instrument/epoch、不降min fills。
- NETTING一净仓、q一致；L2真实类型、NS→MS、unknown aggressor；r/fullwidth/半宽绝对单位；SIM真实fill/horizon无数据则N/A。
- NT原Redis原namespace事件重建、精确归属、open/inflight终态、positions保留但事实一致；正常stop不再要求positions0。启动旧残留持仓是否受保护另以NT reconciliation证明，不假设所有positions必须0。
- sink最大3×512MiB、保护满不flatten；Event Store关闭不误关CacheRedis；purge不截活动订单链。
- 杠杆source/request/模拟实际/交易所读回分栏；#3420真实margin回归、手动命令幂等、flat及预提交限制；无真实MMR不报最大逆向波动。

报告字段：源码commit/diff、vendor patch、输入hash、构建次数/exit、安装路径hash、测试collection实际计数/失败、PID/session/socket、20标的状态、报价/accept/cancel/fill、κprior/fit有效数、每档参数/预算/step、C/u/raw/min_scale/k、保护原因/订单终态、NT权益和gross/net/delta、IM/MM、SIM horizon样本、Redis namespace/回放/对账、sink/CPU/RSS/磁盘/延迟、stop PENDING或真实终态。持续运行不是全生命周期PASS，零fill不能声称校准和归因贯通。

## 8. 自审：用户13问

1. **MultiUnderlyingManager已实装**，Rust可调用且旧caller存在；是inverse-vol proxy不是协方差RiskParity，默认10须显式20。checked接口、相关性/库存责任已说明。不需要自研RiskParity fallback；NTnet_exposures非逐标的allocation。
2. **清理未执行**，本轮释放0，free4649533440，缺5350466560；此为遵守本轮不施工。执行阶段目标/候选/保护和扩容门禁明确。
3. **完整数字见第4节**，20U基准、10/30倾斜、850时.75缩减得7.5/22.5；1000临界优先保护。明确反例证明不能无条件保证任意参数安全，非法域必须报错。
4. **inventory只倾斜和数量缩减；ladder只分配及floor**，side22.5/67.5→三档7.5/22.5→真实NTprice/step检查；不含价格生成/Target/HEDGE。
5. **q设计同源，现旧源不是**。删除actual-target，统一Portfolio实际q，数量仅同mid单位变换；本轮未改源不称已接通。
6. **不是全部已动态**。批准prior在原生运行时、τ/window待估计，γ/κfit回退；不写JSON值、不伪装估计。
7. **L2实际Python bids/asks匹配**；typed BookLevel聚合size和L2_MBP需真实测试；无bids_as_map假API。
8. **单位绝对价格差统一**；quotes r±Nδ，不乘mid/10000，不NT网格，bps只展示。
9. **构建可合并**，源码并行独占、集成串行；一次冻结活动含不同native产物，失败次数如实。分步现场启动不混进“一次启动”。
10. **指标覆盖**价格数量风险、分配prior/fit、真实fill、Redis恢复、杠杆、资源、stop和reduce-only；验收模板不是实际PASS。
11. **桥高风险点已显式移出**：缩减数学inventory，层价quotes，临界判定原生risk，撤单减仓原生NT。无新Python保护/恢复状态机。
12. **双实现清单明确**：旧Target/HEDGE/gross剪裁/订单镜像/KappaFit/session/compose/grid/scaledsize/外部清理不迁。原生policy projections不是独立账户事实源，MMRSmanager不当第二持仓账本。
13. **补齐遗漏**：SIM真实接口、Redis/massstatus Sandbox差异、账户费用funding/cross模式、manual leverage、sink/EventStore、固定patch、真实证据、临界reduce-only与stop cancel-only明确区分。

## 9. 审核结论

五项确认均已落实到设计，不再重新提问。以下是仍需交叉核对的**技术不一致/未指定细节**，不是重问确认项：
- 原生分配是inverse-vol，相关性/库存不直接改变allocation；必须正确命名。
- 四层预算floor不保证step后门槛，也不保证近C时还有足够风险空间；参数错误拒绝，不能保证所有输入都通过。
- 已启用层不足门槛“省略”与“报错不省略”冲突，采取严格报错；不静默降层。
- “cap不触发flatten”与新增allocation临界保护存在覆盖关系，只将后者视为新批准例外。
- 安全回归线默认推导0.8C，极端taker权限/动作期限应记录批准政策；临界处理不能写桥状态机。
- 当前磁盘不足，方案能列可删项但没有实际删除结果；批准执行后清理，不足扩容、不动NT基础。

当前状态：**方案及数字自审完成，等待交叉核对；源码/清理/构建/安装/运行均未在本轮实施。**
