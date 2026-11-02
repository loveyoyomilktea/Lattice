# 报价参数实时化设计与连续施工方案

> For Hermes: 本文件仅为设计；用户已暂停施工。未经新的施工授权，不写代码、不构建、不启动，不执行以下命令。

**Goal:** 在 NT 唯一市场/账户/执行事实链上，让可观测的市场参数按因果数据更新；不把风险政策伪装成市场估计，不把缺样本伪装成实时拟合。

**Architecture:** NT Cache/Portfolio/Execution 保持事实唯一 owner。MMRS 负责市场估计和模型数学，Lattice Rust 负责组合、版本及参数快照，SIM 保持 markout 事实 owner，Python 只传 canonical 事件/快照。LiveSignalState 中保留一份权威动态报价快照；GLFT 按调用消费它，不新增参数数据库、fill ledger、book 或风险 owner。

**Stack:** NT + MMRS + SIM + Lattice Rust/PyO3 + Python orchestration。

基线：c03d1b7bf8bc5d0ccb6c0436d500c1c731d17a94。只读发现：既有 MakerExposureLedger 支持 exposure distance bins，但 canonical constructor 未启用；SIM bridge 无信号分桶及客户订单/决策强关联；NT 已有 on_book_deltas 与 subscribe_book_deltas Python API；CryptoPerpetual instrument 非日均成交量事实来源。

## 1. 逐项设计

### 1 κ：曝光归一化强度拟合，而非最近N笔fill单独拟合

来源：NT已应用订单Accepted/partial fill/terminal事件；既有maker_exposure.rs及maker_exposure_bins.rs按mid变动切分有效曝光。禁止由市场TradeTick冒充自己的fill。

按symbol/side/purpose/距离桶j统计有效order-seconds T_j、fill-arrival count n_j；距离d=abs(order_price-mid)/mid，单位relative，非bps。主要拟合使用每笔订单首次maker fill的cause-specific hazard，首次fill后该订单退出该风险集合；partial后重复fill不当独立订单到达。原有order tracker扩展统计，不建第二fill registry。CancelPending在确认terminal前继续计有效曝光；未知/断流中止可观测曝光并保留删失，不能当零成交。多档订单重叠相关，用时间块评估不确定性。size/queue/purpose的混杂需分层或最小量样本一致性标记。

Poisson working model: lambda_j=A exp(-κ d_j)，n_j~Poisson(T_j lambda_j)。最大化 sum[n_j(log A-κd_j)-T_j A exp(-κd_j)]，κ>=0。每个κ候选A=sum n/sum(T exp(-κd))，用有界一维优化；边界最优、零fill、距离覆盖不足、置信区间过宽都不可标FITTED。

现有bins仅累计，需补滚动时间块/首次fill统计/角色/版本/有效区间，复用既有有限内存owner。按新块或样本阈值更新，不逐tick优化。N/EW decay、最小样本/距离覆盖、置信界、TTL、更新幅度为显式估计政策，不宣称市场能推导唯一正确值。

冷启动：已有未校准κ只能明确标APPROVED_PRIOR_UNCALIBRATED，且需授权作为opening先验；本方案不默认为新先验获批。无有效已批准先验且无可识别数据，则opening不可就绪，close/cancel沿既有安全路径。允许从NT历史真实订单/曝光恢复，但仅有最近N笔成交而无零成交曝光不能拟合κ。市场trade穿价代理可作标PROXY的诊断，不自动替代execution κ。

传入：LiveSignalState参数快照有效κ→LiveGlftQuote.plan参数，不再从静态target half width反推。保持relative unit；spread中(2/γ)ln(1+γ/κ)随κ增大收窄，κ不会不经bounds直接决定最终订单。买卖分别估计时须明确单κ消费者：首版用联合共享斜率、side-specific intercept，避免新建非对称GLFT公式。

### 2 γ：政策参数，不强行市场化

保留gamma为独立风险偏好，明确版本/来源；实时σ、equity、e已经使风险效应动态。若将来使用风险约束驱动γ，必须由既有protection/risk政策提供函数，不引入另一个风险判定。当前不把波动上涨再次映射γ造成重复σ放大。γ与κ不可仅从同一组fill联合自由识别。保留动态γ关闭，不保留虚假“实时已校准”的标签。

### 3 加权OBI

NT book投影(price,size)，NT仍唯一book。统一m=(bid+ask)/2，距离x=abs(p-m)/m；权重w=exp(-x/ell)，ell=max(tick/m,成熟报价预测周期内绝对log-return的显式分位尺度)。分位阶/retention/可观测区间为估计政策，不填未经批准数值。

OBI_w=(sum bid_size*w-sum ask_size*w)/(sum bid_size*w+sum ask_size*w)。共享参考价/长度，不按单侧各自归一化。ell无足够历史时标WARMUP，不能默默回全深度等权。修改MMRS既有calculate_weighted_orderbook_imbalance作为唯一weighted算法，新增尺度输入替代其固定距离系数；不在Python重写。LiveSignalState消费一个NT版本的投影，不缓存另一book。输出ell、effective depth、book epoch。

### 4 book OFI

首版选完整观测的BBO-event OFI，不冒充多档delta OFI。对连续NT book callback记录四个旧BBO标量及序列/epoch，无第二book：
 e_n=1[b_n>=b_prev]q_b,n -1[b_n<=b_prev]q_b,prev -1[a_n<=a_prev]q_a,n +1[a_n>=a_prev]q_a,prev。
 P_b=I[b_n>=b_prev]q_b,n-I[b_n<=b_prev]q_b,prev；P_a=I[a_n<=a_prev]q_a,n-I[a_n>=a_prev]q_a,prev；归一化flow=sum(P_b-P_a)/sum(abs(P_b)+abs(P_a))，零分母为0并报告无活动，所有窗口使用event-time。

NT已有vendor/.../trading/src/python/strategy.rs:701,1158,2489 callback/subscribe能力。须核实native book事件顺序及snapshot合并频率，订阅复用原DataEngine而非第二WS。若每批/快照仅看到前后BBO，称BATCHED_BBO_OFI或SNAPSHOT_BBO_PRESSURE，不声称逐delta值；snapshot/reset/gap使baseline重置，禁止跨epoch求差。

当前tradeflow保留真实名TRADE_VOLUME_IMBALANCE作为不同特征，不把它无痕改成book OFI。本轮采用BBO及原tradeflow特征，不承诺多档逐deltaOFI；若后者必须读取每个delta前的price-level quantity，只有NT owner可提供。缺该seam即另记限制，不Python维护price-size map。

### 5 VPIN volume尺度

NT instrument供tick/lot/fees，并非ADV。来源使用同一NT TradeTick滚动有效市场成交量和事件时长，或已确认单位的NT历史bar/trade；当前单有instrument不能给ADV。计算非缺失时间块volume rate v_hat（EWMA/稳健统计，单位base/s）；V_bucket=v_hat*H_vpin/K，其中H_vpin为毒性观察时长政策、K桶数政策。不可用实际缺流零量拉低v_hat。支持trade历史则暖启动，不为此加外部REST源。

修复MMRS VPIN add_trade：一笔trade按剩余volume连续拆到等量桶，跨桶保留side/timestamp。bucket target在一个配置epoch冻结，变化达到政策重置条件后新cohort重新warmup，不混合不同桶大小。避免逐tick换volume造成永不ready。零量/历史不足标WARMUP；显式保留normal open与close安全语义。

widening不再独立硬编码0.1：VPIN作为toxicity特征参加第7项模型，边际非负毒性成本由交叉时间块验证输出；不足样本时无已校准toxicity溢价，标不可用而非伪造零毒性。toxicity_threshold若无明确消费者就删除，不保留配置装饰字段。

### 6 删除硬编码base_spread

在LiveGlftQuote返回raw reservation center C与经过min/venue被动化的基础bid/ask，显式记录两种中心。MMRS AdaptiveSpread base接收相对全宽B=(ask-bid)/C（经济宽由GLFT确定），返回相对两侧距离，Lattice直接乘C，不再除以人为base/2后二次乘GLFT half。

维持一个清晰组合：GLFT reservation为inventory中心；信号有符号预测均值alpha移动中心C'=C exp(alpha)，毒性不确定性cost只加宽half；不再把强方向一律变成扩大总宽。AdaptiveSpread现有owner改公式/接口并删除退役倍率、Python4/3/1/1与废弃midpoint字段；若为向后兼容保留旧API，canonical不得再使用旧路径且不能成为第二交易实现。新路径最终要求 d_b,d_a>0、bid<ask、tick、maker-only/已有距离上限，不从无限alpha造crossing。

公式示意：h=GLFT_total_width/2；C'=C exp(alpha)；h'=max(h+toxicity_uncertainty_cost, normal_maker_cost_floor/2)；bid=floor_tick(min(C'-h',bestbid))，ask=ceil_tick(max(C'+h',bestask))。最终若center relative distance违反既有max则拒绝，不隐式放宽风险。不将信号预测收益无界抵扣费用或惩罚e。

### 7 权重：成熟market markout的预测回归＋fill markout交叉验证

不能只用fill样本拟合全部市场信号：有选择偏差且零fill冷启动死锁。扩SIM既有MicrostructureTracker/SimAttributionBridge增加market-observation标签，按固定event-time采样/变化采样记录预先可见特征X=(weightedOBI,bookOFI,trade-volume imbalance,VPIN等)，到H后由同一SIM horizon resolver得到y=ln(m_H/m_t)，再扩既有signal-bucket统计与在线加权矩。无另一midpoint缓存/markout实现。fill继续来自NT canonical已应用事件，不复制fill账本；增加opaque decision_id/feature epoch与order id关联，保留maker entry/close/flatten角色。

基于先前已成熟块做带截距ridge beta=(X'WX+lambda I)^-1 X'Wy；标准化/截距使用过去样本，lambda/半衰期/更新间隔为显式政策或仅用过去块选择。按时间块forward验证，重叠H标签采用分块/有效样本量，不把每tick当独立样本。beta归入alpha，残差/条件负向markout归入非负toxicity半宽；避免同一VPIN再加一个未经校准固定项重复收费。输出beta/尺度/n_eff/误差/TTL/预测截断理由。

maker-fill signed markout（BUY正mid上涨、SELL正mid下跌）用于验证实际adverse-selection/conditional effect，不把市场回报预测等同成交后收益。仅缺fill时仍可形成market-derived alpha，但不能标execution-calibrated。无有效市场预测样本则alpha=中性且明确WARMUP；风险/cost边界仍有效，不能以warmup降低风险限额。

### 8 requote：最终可执行tick变更＋持久性/队列成本

不再按所有符号统一3bps和0.1触发。先由同一native plan产出candidate ticks，以working intent为参照；风险、身份、Target、quantity/fees有效性变化仍强制重新admission，超限/陈旧立即撤权，不等待persist。

经济价格阈值tau_p=max(one_tick,执行延迟tau内中间价移动的过去分位数,保留队列的机会成本估计换算价格)。没有可靠queue收益估计时使用前两项并标UNAVAILABLE，绝不声称L2知道FIFO。最终ticks未变则无price replace；changed ticks持续超过事件时间条件才普通cancel/recreate。tau来自NT submit→ACK/cancel→terminal已测延迟统计，不固定假定延迟；持久性要求在过去成熟预测证明有效的尺度内设置，并限制最大等待，静默不当作持续支持信号。

特征阈值如需诊断可从敏感度推导：|Δalpha|对应最少tau_p/C，单特征大致epsilon_i=tau_p/(C*|beta_i|)，beta接近0则该特征不单独触发；实际以联合candidate tick比较避免独立阈值多次重复计算。固定3bps/.1删除。slot/generation/terminal→replacement原语不变。

### 9 正常费用floor

仅使用canonical instrument/account-bound maker rate；Production仍require_canonical_commission，missing max age/remote事实不靠本方案修复或绕过。

full width floor相对单位：F=max(0,f_m,buy)+max(0,f_m,sell)；同费率即2max(f_m,0)。无批准rebate补贴政策不以负费缩窄。若费用币种需汇率，用既有NT估值事实，无新价格源。floor只为成本边界，不是盈利保证；toxicity及风险项另计并可审计。

taker fee不进入常规maker报价floor。紧急reduce-only退出的taker成本由现有protection/flatten费用与执行偏差归因，gross/opening headroom及保证金释放仍按NT真实事实，不新增taker预算账本或另一个risk owner。删除独立4bps硬floor，保留明确配置的安全距离/max bounds与tick，不暗中复活固定宽度。

## 2. 改动分类与构建范围

- Python caller：app/lattice_live.py（数据wire、单快照、decision id、删除硬编码、新参数消费）、app/quote_calibration.py、config/schema.json和实际目标配置迁移（只输出白名单）；不是Python实现拟合/风险。
- Lattice Rust：crates/lattice-adapter/src/live_signals.rs、live_quote.rs、maker_exposure.rs、maker_exposure_bins.rs、lib.rs的SIM bridge；在这些现有owner内部加estimators/统计，不新建账本。现有maker_quote_state.rs仅改candidate经济变更/节流判据，不改ownership。
- MMRS：vendor/market-maker-rs/src/strategy/adaptive_spread.rs与analytics/vpin.rs；必要新增统计helper归现有市场估计模块，不保留两套canonical公式。GLFT接受生效κ的调用入口更新，原数学集中MMRS。
- SIM：vendor/microstructure-sim/metrics/src/microstructure.rs，扩同horizon resolver的market标签/feature关联和有界已成熟输出；不能复制markout计算。
- PyO3：crates/lattice-py/src/lib.rs，把snapshot/market stats/κ/Adaptive新签名一次接上。
- 新数据采集全部来自现有NT market/execution路径；活跃有限状态归现有Rust owner，事件证据归既有bounded observation sink，磁盘快照只读证据不成为参数热读源。
- 按所选BBO-event OFI设计，NT wheel无需改；所有Rust/MMRS/SIM内容编入同一个Lattice native，需一次Lattice build。若检查发现缺必要NT顺序/字段，必须在冻结前列明；真正修改NT就必需一次NT wheel构建加一次Lattice构建，不能把两个产物谎称一个，也不能用影子book规避。

## 3. 连续施工顺序（不设阶段/中途报告）

1. 重新读取HEAD/dirty状态和baseline，核验现有暴露、SIM、NT book callback字段、事件顺序与可恢复历史；冻结职责/单位/公式和估计政策显式清单，明确冷启动先验权限。这里是依赖核验，不切环境/检查点。
2. 先写数据合同与反例测试：distance relative单位、first-fill hazard/删失、book reset、VPIN超量拆桶、成熟时间、snapshot identity、无未来泄漏及冷启动。
3. 原位扩MakerExposure统计，补native id/role/generation关联；κ只读其充分统计，不重复处理NT fill事实。
4. 原位扩SIM resolver生成market成熟标签、signal bins及fill feature关联；market与fill标签明确分开。补NT已应用event到两owner各自职责的单次handoff测试。
5. 原位实现加权OBI、BBO-event OFI、trade-volume命名及成交量rate；reuse原DataEngine callback，只有旧BBO标量，不建book。
6. 修正MMRS VPIN等量拆桶并接volume尺度/cohort；实现成熟market回归与κ有界更新/quality flags，禁用不可识别输出。
7. 在LiveSignalState形成唯一versioned参数snapshot；修改LiveGlftQuote调用消费κ，固定γ仍由policy提供，sigma仍由既有quote owner；实现无重复base的MMRS合成及正常maker费用floor。
8. 修改native经济requote判据和caller接线，保留risk强制失效/cancel/terminal fences；opening与close共用同一plan与snapshot，不建close专用runner/parameter store。
9. 一次完成配置/schema迁移、旧硬编码/退役字段/目标spreadκ静态canonical入口删除；仅显式批准的冷启动prior保留来源，不把旧prior标FITTED。
10. 完成所有Python wire/static fixtures、Rust/MMRS/SIM测试源码、observation schema及文档；review并冻结native源码后才统一编译。无编译前的native测试运行，不伪称RED/GREEN已实证；可编译后的测试回放证明旧断点及新行为。
11. 统一native owner测试/构建/加载门禁，源码无变化时只构建一次Lattice生产扩展；随后full regression及真实canonical数据运行依授权执行，先前授权不因本设计自动续期。
12. 从同一canonical输出核对每个version实际消费、filled/close/gross/O/1s markout及终态；诊断修复仍原位，所有变更/失败集中最终交付，不设阶段报告。

## 4. 一次构建策略

可先完成而不native构建：逐文件diff review、API签名/单位/owner静态核验、Python AST/纯Pythonwire测试、schema验证、已有数据覆盖率离线只读统计、测试用例与数学预期值、fmt及source manifest。不得用旧so跑新逻辑并报PASS。本轮设计不执行这些施工验证。

所有MMRS/SIM/native/PyO3签名冻结后，按canonical target进行一次增量release生产扩展构建。cargo test会编译test targets，不可声称“一次编译器调用”；用户关心的昂贵生产制品仅一次promotion。可在同一冻结源码/build session先owner tests，后一次扩展build，复用target。

冻结：git revision/dirty patch hash、tracked/untracked必要源码、Cargo.lock及path vendors、features/toolchain、Python ABI、构建脚本、配置policy（credentials排除）、NT已安装路径/hash/wheel receipt、所有native输入SHA256。禁止只沿用旧75文件数而漏新增文件；按新依赖图重列完整清单。

构建后核对：canonical target/release alias真实路径、so SHA256、fresh interpreter实际import路径/hash、API/signature/schema版本、native manifest逐项一致、NT so保持不变；wheel如涉及NT改动再核member与installed一致。更新LATTICE_BUILD_BASELINE而非覆盖旧证据。

失败：保留完整exit/log，按模块及首次compiler error定位数据合同/API、保留incremental target；只修失败依赖与tests，不全量回滚/不cargo clean。若必须改冻结源码，生成新manifest并重新构建受影响产物，诚实记录这是第二次尝试。不能同时保证一次成功与修复任何编译错误仍不重建。

## 5. 验证清单

静态/不依赖新native：唯一数据owner/caller图；配置/单位/来源及quality状态；无第二book/fill/risk/parameter store；Python不拟合；无旧4/3/1/1、旧requote阈值或未标priorκ入口；是否传播sequence/epoch/decision id；原始TradeTick price进入观测而非仅size。

构建后owner测试：κ已知率仿真恢复/零fill不可识别/取消删失/重复事件/多档相关；weightedOBI远档扰动/两侧对称；OFI同价增减/升降价/重置断档/批次命名；VPIN拆分守恒与cohort；SIM不提前成熟/缺quote unavailable/无未来标签；ridge正则/时间块/稀疏/NaN；Adaptive中性退化/alpha符号/e与risk bounds/两次rounding去重；maker费用负费/缺authenticated/不同side；candidate tick不变不撤/风险变化立即撤/terminal不提前替换。

构建后caller：新参数版本真正进入GLFT与Adaptive；equity/mid/e与policy原子一致；close position/purpose/generation/commitments/leaves不变；final dispatch完整scope/reservations、maker-only及stop reduce-only不退化；全量Python/Rust/MMRS/SIM对应受影响测试真实exit。

运行观察（需另授权）：先验/暖机/拟合/过期明确；kappa T_j/n_j及置信区间；gamma政策来源；OBI尺度、OFI合同、volume bucket、beta与有效样本；raw reservation/full spread、alpha/toxicity、费用floor/tick/ladder分解与decision→order关联；订单曝光/queue loss/成交/adverse selection；NT gross/net/O、单侧close、终态与readback。零fill不得标κ校准或gross PASS，十分钟不得升级Production组合风险PASS。

## 6. 已通链路影响

报价所有层受影响，必须重验raw→Adaptive→ladder→final dispatch全链。数量算法与风险限额不新增政策，但市场参数改变价格/估值/量化及参与率，opening/close同一e与scope门禁须重新验。执行ownership、reservation生命周期、maker-only、terminal→replacement不主动改语义，但requote变化触碰撤单调度必须全量caller回归。NT transport/账户proof/Production account-cut不因本方案转PASS；commission_max_age_ns仍须获批，不能默填。

仅观测字段/统计导出可定向测试，但其handoff若在执行callback抛错/拖延，必须覆盖failure与bounded resource门禁，不能因为“只观测”免于集成测试。

## 7. 实时限制及最小可行方案

κ必须有曝光+fill、多个距离的可识别数据；零fill只能给上界/不可识别，N笔fill不足。MVP沿existing exposure bins定时更新，显式prior或opening待就绪。
γ是policy不是行情事实。预测权重和毒性价格依赖未来H成熟标签，最早H后更新，无零延迟真实校准。MVP使用market标签拟合、fill标签验证，两者质量分开。
OBI可逐book更新；OFI首版BBO/batch可观测合同，不冒充逐level增量。ADV并非instrument可得；VPIN用已有NT市场流量rate，暖机不足拒绝虚构。VPIN target变更要cohort切换，不每tick重置。手续费从native认证账户事实得，无法仅用行情推导；缺事实保持Production阻断。

所有估计仍需窗口/正则/置信/过期/截断等policy，实时化不可能等于“没有任何固定政策”。本方案不给未经批准的最优数值；设计权衡以可识别性、因果性、单位和已有owner为依据。
