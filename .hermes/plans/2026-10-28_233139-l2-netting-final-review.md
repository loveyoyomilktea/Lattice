# L2＋库存NETTING重建最终施工方案与自审

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task only AFTER cross-check approval. 本轮仅输出最终方案，不施工。

**Goal:** 固定版本下重建20标的10000USDT持续Sandbox；NT唯一事实执行骨架，MMRS唯一报价风险数学，LATTICE明确授权的价格层/数量层/敞口预算，SIM只读归因；删除旧重复owner。

**Architecture:** NT DataClient→Cache/Portfolio事实→NT Strategy→typed bridge→MMRS GLFT/AdaptiveSpread/VPIN/分配及相关风险→LATTICE数量预算/线性层价→NT订单执行→NT Position/Portfolio→SIM；持久化独立走NT Cache Redis，不把SIM串成订单持久化前置条件。

**Tech Stack:** NT6165705c88f85d495c9d254179e6eb7743fedf5a、MMRS16299cf882bfa2dfc0464ad92661677023ab0147、SIM5791c7a7bfd9b0e485e68a55bb7c24d4123d4b7f、Rust1.98.0、Python3.12.3、原生NETTING/Sandbox/Redis/PyO3。

---

## 1 需求权威与本轮边界

本文为独立最终版，取代此前方案冲突项；已确认五项不再提问。末尾“不直接施工”明确生效：本轮无清理/业务代码改动/配置改动/提交/构建/安装/启动。仅保存本方案。历史施工待办不自动恢复。

- NETTING为每instrument/account/strategy一净仓，不是20标的共一仓；反向成交原生减仓/翻仓，无HEDGE双腿owner。
- q唯一来自同账户NT Portfolio.net_position，同次观测送GLFT和maker_inventory；数量层q×同mid只是单位转换，无Target。
- NT负责事实、行情、订单执行、保证金账户、对账、停止和Redis生命周期。
- MMRS负责GLFT/OBI/tradeflow/VPIN/风险数学、inverse-vol分配及组合相关风险。
- LATTICE负责数量倾斜、数量分配、quotes线性层价、敞口预算线性缩减及策略比较/拒绝/保护触发。不复制MMRS数学或NT执行状态机。
- bridge仅typed转换/原生调用/配置开关；不得有订单/成交/持仓账本、协方差/风险公式、估计器或清理流程。
- SIM只读归因，不反馈改变γ或下注；此版本不把SIM变成决策owner。
- 不导入NT GridMarketMaker、几何网格、MMRS GridStrategy/scale_order_size。正常post_only=true，极端reduce-only仅批准条件。
- 10000USDT、20原标的、gross2/net1/dollar delta1.5/RiskParity0.15/inventory_risk_fraction0.05/utilization0.5保持预算原义；RiskParity字段不称协方差ERC。分配C、相关风险阈值、0.8缩减阈值、配置utilization0.5分别命名，不混用。
- venue cap NOT_APPLICABLE、Event Store NOT_ENABLED、Redis持久化仍启用；ROLLING_RECENT 512MiB/3份含active。

## 2 已核查的能力与风险契约

### 2.1 MultiUnderlyingManager
源：vendor/market-maker-rs/src/multi_underlying/manager.rs，mod.rs公开导出。
- 默认max_underlyings=10，创建完整manager时显式with_max_underlyings(20)。直接调用static checked函数没有“注册20”这一步，但必须验证完整20成员映射。
- inverse_volatility_allocations_checked(capital:&实际签名Decimal, volatilities:&[Decimal])->MMResult<Vec<Decimal>>，实际capital是Decimal值参数。直接复用，不自写分配公式。
- RiskParity实为inverse-vol，vega字段作σ代理；相关性和库存不进入该公式。VolatilityWeighted反而正比波动率，不能误选。
- 不用reallocate_capital内部错误保留旧分配路径。任何错误停止发布本次allocation版本，不用旧结果冒充新结果。
- 原生对非正σ有单位权fallback；重建入口先拒缺失/非正/过期σ，不能称fallback是市场估计。
- 既有live_portfolio.rs:191–224和maker_batch_risk.rs:531有实际source caller，但不整套迁旧风险层；这只是source/caller证据，未验证新安装runtime。

### 2.2 CorrelationMatrix与portfolio_volatility：已实装、可调用
固定源vendor/market-maker-rs/src/risk/portfolio.rs：
- CorrelationMatrix::new(Vec<AssetId>) :182；set_correlation:261；update_from_returns:308，原生计算Pearson，不在桥自写相关系数。
- PortfolioPosition::new:479；set_position(asset, position, annualized_volatility):490。
- PortfolioRiskCalculator::new(matrix):578；portfolio_variance:596；portfolio_volatility(&PortfolioPosition)->MMResult<Decimal>:634。
- portfolio_volatility按原生矩阵算方差再开方，不归一化positions。输入统一币种signed notional→输出同币种年化风险量；若输入equity归一化权重则输出年化比例。采用前者，比较阈值也必须同币种/年化单位，不拿base quantity跨资产相加。
- 调用链：NT逐标的事实及候选→typed PortfolioPosition；原生CorrelationMatrix→原生Calculator→risk Decimal；策略层只比较已批准阈值并拒绝/发保护意图。不得在bridge写矩阵、协方差、sqrt、风险贡献公式。
- 数据必须共同时间网格/长度/收益定义/年化与币种，unknown/stale不得默认identity。NT数据来源不等于任意插值/对齐政策已确定；无合法完整样本时显式阻止相关风险准入。
- 默认缺相关性可能回0，缺σ可能回0，非正方差portfolio_volatility返回0；不能把未校验矩阵的负方差当低风险PASS。需要原生完整性/一致性验证和必要PSD验证能力审查；若固定MMRS缺该检查，只在原风险owner补或拒该输入，不在桥写特征值算法。
- 相关风险不替代gross/net/delta/保证金/双侧pending；即便长短抵消使相关风险低，gross仍必须独立通过。
- 候选风险不能把买卖pending签名先净掉。至少计算真实NT订单及候选的同向成交压力情景；不能假称只算“全买/全卖”就覆盖任意带负相关的多标的混合子集。完整最坏情景如何由原生owner覆盖是实现审查门禁，不能桥里穷举/发明新公式。
- 策略相关风险上限不能凭空用0.15/0.5替代；先追溯这些既有配置原义，缺真实阈值来源则列配置门禁，不能只输出观测值称风险生效。

### 2.3 两模块关系
Manager输出capital_allocation，Calculator输出相关风险量，二者是并列计算owner，不是manager自动调用相关风险并改变权重。库存和相关性进入risk calculation及策略准入，不虚称inverse-vol是相关性ERP/ERC。
NT net_exposures返回按currency聚合Map，不是分配器；逐标的notional/gross仍来自NT仓位、价格及订单事实的typed投影。投影不可积累成另一持仓账本。

示例仅核对单位：两个同向notional各1000、σ均0.2、ρ0.5，原生公式输出约346.4101615货币单位年化风险，不是34.64%或1000U预算；该例是工具数学核算，非实际调用测试。

## 3 真实报价链及同q

已装Python Cache.order_book(instrument_id)→OrderBook.bids(depth)/asks(depth)，不使用不存在的Python bids_as_map。验证L2_MBP、BookLevel price/聚合size、序列/freshness，TradeTick aggressor和ns→ms，未知方向不猜。

MMRS GLFT真实API需要mid、inventory、GLFTConfig、volatility、current_time；用户概念签名不是binding签名。
- calculate_reservation_price返回r，q正时固定其他参数使r下降。
- calculate_optimal_spread产生全宽，κ参与此处，不参与r。
- AdaptiveSpread.base_spread接该全宽，原生输出非对称半宽δ_bid/δ_ask。
- 系统一律绝对价格/价格差；AdaptiveSpread字段文档中的decimal不能替代单位验证。quotes/layer_prices.py唯一生成r−Nδ_bid/r+Nδ_ask，N=1..L，bps只展示。
- 精度用NT instrument真实price/quantity规则；quotes处理粗tick同价层等批准策略，bridge不夹价/不改r；post-only穿价由NT拒绝而不是改普通taker。

### 库存倾斜和价差偏移必须分开解释
固定δ，r由100降99：bid99/ask101变98/100，买卖一起降，符合库存偏多减买增卖。
如果之后δ_ask由1扩至1.5，ask变100.5，相对r更高，通常会降低被动卖出紧迫性。扩宽卖价不能无条件称“更想卖/更容易卖”。它是flow预期和库存压力的叠加，可能抵消库存造成的卖价降低；方向一致的验收只在固定OBI/OFI等其他输入时验证q边际作用。保留这一技术纠正，不机械继承错误因果描述。

## 4 参数运行时来源

- approved prior：γ0.5、horizon3600000ms、window5000ms、κ10000，source全为APPROVED_PRIOR_UNCALIBRATED_BORROWED，放原生运行时启动状态，不写业务JSON、不session审批。
- τ/window另status=PENDING_RUNTIME_ESTIMATION，固定值明确非动态；τ为terminal_time−current_time。连续运行horizon更新时间政策显式，不假装无限τ；同一approved horizon重建terminal的政策需测试，不写隐式估计器。
- σ由MMRS原生VolatilityEstimator真实数据估计；σ未就绪不能填零做有效波动率。
- κ为MMRS OrderIntensityEstimator唯一fit，真实maker fill、instrument/epoch隔离、样本/CI/质量/TTL门槛，失效回approved prior。
- γ若有批准的MMRS市场/NT历史校准则用原生fit，不能把SIM归因反馈γ违反“SIM只读不决策”；无校准时如实prior。
- 动态值带value/source/as_of/unit/quality/epoch/expiry；approved初值与fit分开。原生初始化有数字不等于“JSON写死”，也不能称数字凭空估计得到。

## 5 数量四层及合法域

定义B0_side,level=m×M，M≥1，m是真实venue门槛。数量倾斜规范化程度x用NT q×同mid/已声明尺度，q仍唯一，尺度不是第二库存信号。中性既有权重归一化为系数1/1；偏多50%示例为x=.5→.5/1.5，实际复用旧maker_inventory纯tilt算式，不Python再写。

### 5.1 过滤与floor顺序（避免继承上一轮错误）
1. 基准校验≥m。
2. 倾斜后某侧逐档基准<m，整侧DISABLED_BELOW_MIN_NOTIONAL，不报错、不补量、不参与公共min_scale。
3. 对仍启用的side/level计算公共min_scale=max(m_i/B_tilt_i)；raw=1−max(0,u−.8)/.2，k=max(min_scale,raw)。u<1且输入合格保证k≤1，所有仍启用侧用同k。
4. 公共floor严格覆盖每档且输入不变时，缩减后预算<m在精确数学上不会发生。用户所说“缩减后低于门槛侧不挂”保留为边界/数据变化重新过滤语义，不为实现该现象私自去掉floor。若allocation、预算、价格等变化，重新计算decision，不复用旧floor。
5. maker_ladder对启用侧按层权重和真实price换quantity、NT规则向下step；已启用任一层实际notional<m→整次分配错误并报告，不静默降层、不抬量。显式整侧禁用是正常策略，不能升级成算法错误。
6. 最终候选超过C/组合限额，策略拒绝该越限候选，不因另一侧已禁用就一并拒绝其余合法侧。若启用侧内部层取整失败，其原子候选无效；另一独立候选能否继续由明确batch粒度和风险事务校验，不能部分发送后假装整批原子。
7. 无订单风险允许不等于预算算法失败；最终风险拒绝不能回头偷偷缩单到门槛以下。

### 5.2 临界保护
u=NT已占用名义/C，其中持仓与pending定义必须由唯一事实转换契约明确，候选尚未提交不能算已占用；替换订单不得双记或过早释放旧承诺。cap2.0等普通触顶只拒绝，不自动flatten。
u≥1触发本次特指allocation临界保护：停新开→原生撤该symbol订单→等取消/晚fill→重读NT q/占用→仍超临界原生reduce-only→直到安全线下。q0只撤不减，pending取消即安全不额外减仓。allocation下降触发同一评估，不能以旧C逃避。
正常stop只cancel、持仓保留。权益硬线、单标的硬超顶、手动以及本次临界规则是不同reason，不混成所有cap flatten。
安全线0.8C当前仍明确标DERIVED_PENDING_CONFIRMATION；不能因缩减起点.8就称安全线已批准。最终跨核对确认前禁止把该未决值用于真实减仓。deadline、被动/紧急taker权限、原生退出条件也要在策略规格中显式，不能无限重试。
reduce-only触发由策略比较产生意图，撤单/减仓状态转换仅NT原生owner；若NT缺组合动作，在原执行owner扩展，不能bridge自建状态机。

### 5.3 合法参数域
- m/M/C/price/step正且有限、完整20成员、合法σ和相关性、预算总量不越权益/风险政策、启用层权重正且和一致。
- 每个启用候选的实际NT rounded price×quantity≥venue m且≤该层预算；min_qty/max_qty/tick/status也通过。
- side被倾斜禁用不报错；启用层floor后不合法必须报参数错误。日志含symbol/side/level/q/C/u/B0/tilt/k/weight/m/price/step/qty/notional。
- 最低M=1不是保证任意price/step可执行，校验失败明确不发，不抬预算补门槛。

## 6 数字例子（工具计算，非运行证据）

共同：E10000、20标的、m5、每侧3等权档。等σ时资本池10000→C500；不能说每标的1000。C1000例可通过该symbolσ1、另19symbolσ19/9的原生inverse-vol得到：该symbol1000，其余9000/19，合计10000。

### A 冷启动M1：体现允许禁用少侧
| 情景 | buy逐档倾斜 | sell逐档倾斜 | active | raw/k | 最终逐档 | side totals |
|---|---:|---:|---|---|---|---|
| 中性u0 |5|5|买卖|1/1|5/5|15/15|
| 偏多50%u0 |2.5|7.5|仅卖|1/1|买不挂/卖7.5|0/22.5|
| 偏多50%u.85,C1000 |2.5|7.5|仅卖|.75/.75|买不挂/卖5.625|0/16.875|

最后行min_scale只对卖算5/7.5=2/3；不能让已禁用买侧2.5产生floor2导致放大预算。中性20symbol两侧合计600U候选，仍须逐标的/组合准入。

### B M4：保留指定950反例
| 情景 | 公共k | buy每档 | sell每档 | buy侧总 | sell侧总 |
|---|---:|---:|---:|---:|---:|
| 中性u0 |1|20|20|60|60|
| 偏多50%u0 |1|10|30|30|90|
| 偏多50%，占850/C1000 |.75|7.5|22.5|22.5|67.5|
| 偏多50%，占950/C1000 |.5|5|15|15|45|

850：raw=.75，minscale=max(5/10,5/30)=.5；两侧共90，若850不含新候选则保守940，仍要真实final risk判断。
950：raw=.25但公共floor=.5，合计60→保守1010；必须拒超C候选，不能为了min_notional越预算；不把u=.95说成已经达到1触发真实临界。

C1000已占1000：不按floor继续新挂，进入NT撤单/重读/必要reduce-only。取消pending后低于批准安全线则无额外减仓；若q为0禁止减仓。恰好减200后到800不叫严格低于800，必须考虑实际step和新读回。

maker_ladder例：side22.5/67.5，三档权重1/3→每档7.5/22.5；price100、step.001→quantity .075/.225，notional恰7.5/22.5。不同层价逐层换算，不能拿mid算所有档。
必留失败：price101、step.01、budget5→qty.04→4.04<5，报错，不上调.05、不静默省略。此失败发生在启用层执行精度，而非合法的倾斜侧禁用。

## 7 文件级复用/删除与目标结构

- run.py唯一NT构造和run入口；strategies/l2_inventory_mm.py只NT订阅/回调及策略比较准入，不记第二事实。
- bridge/nt_to_mmrs.py、mmrs_to_nt.py仅typed转换/调用；RiskPosition输入是一次NT事实投影，不自己累计更新成交。
- quotes/layer_prices.py唯一线性层价，不NTGrid/几何。
- inventory/maker_inventory.py、maker_ladder.py薄导出既有Rust纯子集；不两种语言各实现一份。
- 新LATTICE敞口预算分配器置于策略/数量policy模块，如inventory/exposure_budget.py，负责已批准缩减和阈值比较，不计算协方差、不执行撤单循环；若与Rust数量owner同功能，应同处Rust实现并仅导出，不两个模块重复数学。
- docs/BASELINE.md、DESIGN.md、ACCEPTANCE.md分别锁基线、契约、实测门禁。

精确源边界：
1. maker_inventory.rs::decide保留tilt/权重/预算乘权重；删target_notional/actual-target、hard/gross/net裁剪；decide_with_pending不得保留第二pending账本；plan_passive_closes/reprice_close_capacity/CloseLeg不迁。
2. maker_ladder.rs::build_ladder保留层权重、预算守恒、价格→quantity、step floor；删base_bid/base_ask/extra_distance_bps价格生成、固定mid中心限制；启用层不足门槛改typed error。
3. live_signals.rs只提取实际MMRS调用；旧compose_market/Target/无关alpha/SIM驱动gamma/κ自研和session审批不迁。
4. maker_exposure.rs/bins独有只读观测才可能保留；重复NT fill状态/自研拟合无caller则删。
5. app/lattice_live.py不迁巨型入口、router/QuoteSlots执行状态、reservation/identity事实镜像、Python恢复状态机。保留schema和只读监控字段需要逐段审计。
6. manual_leverage/execution_leverage仅手动原生调用和Config映射；不移植manager/自动调节，不改detached clone。
7. bounded_event_sink仅当前会话内部未引用sealed segment轮转和必要writer；删除旧泛化/外部清理，观测引用不能变订单终态判定。
8. NT未提交patch逐项独立审查/测试后决定留；不可把旧补丁整套promote；不修改无关上游公共API仅为删词。

## 8 清理与固定版本

本轮23:31只读free=4,648,775,680字节，10GB缺5,351,224,320；本轮释放0。不使用旧4.65估值冒充清理后结果。
批准后第一步：Git dirty/unpushed保全、进程/FD/maps/cron/systemd引用检查；精确保护canonical release/source/config/NT target/wheel/lock/toolchain/incremental及当前/最近运行证据。/root/lattice-m0-release-source可删，但先保全必要未提交源码；旧event/log/evidence归档/build/wheel/backup/cache/非canonical target可删。
每项记录path/hash/allocated与实际df增量、引用检查、理由及保护复验；禁止删NTrelease/deps试图硬达10GB。候选不足报告差额与扩容/额外授权，不硬跑。旧源码删函数/文件按批准清单和可恢复commit，不按kappa/grid关键词整仓删除。
固定版本记录上游HEAD+本地patch commit、父repo commit、Cargo.lock/toolchain/Python/deps/profile/target/输入hash和实际加载hash，不中途升级。

## 9 依赖施工及构建纪律

P0：本文审核/交叉核对，本轮终点。
P1：清理≥10GB、保全dirty源码、固定版本/精确删除映射；资源门禁不满足不构建。
P2：NT骨架NETTING本地测试，真实OrderFactory/Portfolio/L2/Redis；stop订单归零仓位保留。
P3：MMRS价格同q/绝对单位→AdaptiveSpread；报价/数量/风险分离测试。
P4：原数量纯子集、quotes、side禁用和启用层错误、缩减及临界策略；先查原生等价，必要自研只在授权policy位置。
P5：checked inverse-vol＋CorrelationMatrix/Calculator＋策略比较/拒绝；完整20、共同币种/时间/σ、阈值来源和pending情景门禁。
P6：杠杆/SIM/原Redis恢复/sink；Redis从P2已参与，P6闭合恢复对账/故障，不最后才开持久化。
P7：独立规格与质量review、源码提交/vendor patch及pointer提交、冻结commit+全部输入hash。
P8：一次协调native构建活动。NT wheel和必要Lattice release分别记录次数；不因小改动单跑wheel。错误修源重新提交冻结、如实加次数，不承诺零失败。
P9：安装fresh import路径/hash/API/Config、最终产物完整Python/Rust/MMRS/SIM/真实Redis回归；旧测试数不贴新产物。
P10：唯一canonical进程原namespace恢复后20symbol持续报价，无截止。不能用空Cache/新namespace隐藏旧XAU残留，不另建清理runner。

可并行：独占文件的NT原生补丁、MMRS调用接口、数量/quotes、SIM/sink/schema；共享caller/PyO3/配置由父流程集成。串行依赖：事实单位→价格/数量→风险候选→执行→恢复/停止证明。分步采用本地同owner测试，不先启动残缺版再边跑边接。
一次最终持续启动中managed stop/PID仍存活阶段为PENDING；本地stop测试不冒充同一最终进程实证。如要求最终进程停后再运行，必须诚实计额外启动而非隐瞒。

## 10 外围能力与故障闭合

- 杠杆5–10x启动映射，Sandbox native leverages只影响模拟；Binance futures_leverages不等于实际接受，须bracket/position readback，拒绝就fail closed。#3420固定Rust parser真实MarginAccount测试，不把maintenance1当MMR。
- manual set_leverage只明确用户命令，真实共享NT账户mutation/fresh read。无原生重算时有position/open/inflight/预提交承诺拒绝；同步不覆盖手动值。不为Binance runtime缺接口造REST旁路。
- SIM实际metrics::on_fill/on_fill_with_signal/resolve_markouts，不假定存在Fill对象；不重算markout。SIM不改变交易决策；真实费用/余额/仓位来自NT，markout需要真实时序行情。
- CacheConfig Redis、真实load/reconciliation/purge；run()不是恢复证明。Sandbox matching core/mass-status能力和Binance不同，缺项只扩NT原owner；原namespace事件重建/精确归属/真实取消/独立三类读回，不用writer ack/manifest替代。
- 正常stop open/inflight订单0，仓位保留且NT/Redis一致；不能继续要求positions0。历史陌生持仓须对账，不当作启动一定全平。
- purge仅闭合对象retention，不能截活动或待恢复事件；EventStore关闭不关闭Redis Cache。
- sink3×512MiB含active，只本会话sealed未引用可轮转；引用全满写暂停/撤单保护，不flatten；errno/外调超时分类日志不泄密。

## 11 Sandbox测试与验收报告

本节是待执行规格，不造PASS数量。每case含owner/API/caller、commit/hash、实际command/collection/执行数、exit/artifact、证据级别。

测试组：
T01 NETTING与真实NT q/OrderBook：一净仓、partial/反向减仓翻仓、q缺失、L2gap/过期、真实BookLevel/aggressor/time转换。
T02 报价：GLFT r与κ全宽作用；固定flow测q边际；独立flow扩大ask半宽测试；r±Nδ绝对单位/粗tick/重复价/负价，零NTGrid调用。
T03 prior：四初值provenance、τwindow待估计、真实fit接管/失效回prior，instrument/epoch隔离、min fills/质量不降。
T04 数量：M1中性、偏多/偏空侧禁用不报错；M4数字、公共floor活跃侧排除；权重不等/取整反例typed error、守恒、不补量。
T05 风险：950+60越C拒绝、allocation下降、不同候选/旧pending不双计、gross不能用净额代替、相关风险阈值同单位；缺相关/σ/非PSD/负方差不假低风险。
T06 manager：20 vs默认10、checked错误不保旧结果、顺序映射、1000/9000示例、allocation和10000、σ动态变化；ρ变化不假称分配变化。
T07 相关风险：真实MMRS方法，不mock公式；ρ0/±1、同/反向notional、货币/比例单位、共同时间/数据质量、pending混合情景边界。
T08 临界：u1优先停新/撤单/晚fill/重读/必要reduce-only；q0不发、pending取消即安全不额外减仓；0.8C确认状态和止动/重入/重连/超时不无限重试。
T09 杠杆：#3420真实parsed instrument、manual shared owner、exposure拒绝、同步不覆盖、bracket/mock不冒充签名读回。
T10 SIM：真实NTfill/行情推进horizon、字段单位/fee、样本0为N/A；不得从SIM派生γ/下注决策。
T11 Redis：真实配置原namespaceload、重建订单/归属/终态，writer失败/poison/WouldBlock/reset/超时，purge正确保留，对账持仓保留；不空CachePASS。
T12 sink/managed stop：轮转边界/全部保护、stop→ShuttingDown→Stopped，订单0/position保留、fault重入、保护reason不扩大为普通cap flatten。
T13 完整装载：fresh import路径/hash匹配wheel，Python/Rust/MMRS/SIM/Redis全回归实际计数，无零匹配冒充通过。
T14 持续20symbol：PID/session/socket、20状态/参数有效数/真实fill/账户风险/SIM样本/资源/Redis/控制回执；正在运行stop PENDING。

交付报告表：源码完成／构建完成／安装完成／运行验证分别给PASS/FAIL/BLOCKED/PENDING；commit/diff/vendor patch/锁hash/build次数/exit/加载hash；磁盘每项实际释放/free；原残留终态；20symbol C/σ/q/ρ质量/相关风险/阈值、启用侧/档、预算/tilt/raw/minscale/k/qty/notional、风险拒绝；κprior和fit有效数；杠杆模拟/交易所分栏；SIM真实样本/horizon；Redis namespace/回放/对账/purge；sink/CPU/RSS/延迟/空间；managed stop最终订单0/仓位保留证据。

## 12 自审逐项回答15问

1. portfolio_volatility已实装公开，PortfolioPosition含signed共同币种notional与年化σ，calculator持CorrelationMatrix，输出同币种年化风险Decimal；与manager独立，非自动相关性分配。默认缺项/非正方差隐患已列门禁。
2. manager默认10须显式20；static checked可用、不走吞错reallocate路径，真实Rust caller已存在但新runtime未证。
3. 本轮释放0，free4648775680，缺5351224320；不施工不伪报清理，执行先清理不足扩容。
4. M1和M4完整数字见6节，明确少侧2.5不挂、850时5.625卖档；1000走NT保护，安全线待确认。
5. inventory只纯tilt/批准缩减，ladder仅启用侧分配/floor；side禁用正常和启用层floor错误区分。
6. 设计同一次NT q；旧actual-target不合格，删除而非默迁，本轮未改源不说已接通。
7. 分开实现/测试；库存r下降买卖一起降。ask扩宽会降低卖出急迫性，不无条件称和库存卖出同向，保留技术纠正。
8. 四prior是运行时状态非JSON估计值，τ/window仍待估计；不宣称全动态，fit失效回prior。
9. Pythonbids(depth)/asks(depth)为实际API；真实BookLevel聚合size需测试，无bids_as_map假接口。
10. r和δ统一绝对价差，quotes生成r±Nδ，κ只基础全宽；无重复bps换算。
11. 源码可并行独占，事实/集成/冻结/构建/回归/启动串行；同活动不同产物分别计数，失败如实。
12. 指标覆盖事实/经济/资源/风险/版本和真实生命周期；零fill、持续未stop不能冒PASS。
13. 风险公式只MMRS，阈值比较策略层，数量预算自研授权模块，执行状态NT；桥只转换调用，无保护/清理状态机。
14. 所有旧HEDGE/Target/grid/scaledsize/κ拟合/session/订单镜像/复合报价/重复清理不迁；完整白名单审核后删。不宣称全仓静态审计已完成。
15. SIM只读、Redis/massstatus差异、balance/funding/cross模式、manual杠杆、sink/EventStore、版本patch、失败证据、reduce-only权限/stop cancel-only、合法域和0.8C确认全部列入。

## 13 最终审核意见

**方案已整合最新确认；源码/清理/构建/安装/运行未执行。交叉核对后才施工。**
已确认五项不重问。仍需交叉核对的不是重复确认，而是以下工程门禁：
- 0.8C安全回归线仍标待确认，不能擅自升级批准。
- 小侧禁用先于公共floor；公共floor下不存在精确数学上的再次缩穿门槛，step后失败属于启用层错误。
- MMRS风险阈值真实来源、相关矩阵质量/PSD及pending混合情景覆盖必须闭合，不能只调用portfolio_volatility就称组合风控完成。
- 扩ask不等于更容易卖出；以q边际固定其余因素验收方向。
- 10GB目前不足，严格资源门禁；最终持续进程stop证据只能事后给。

本轮仅创建本文，不修改业务或配置，不清理，不构建，不安装，不启动。等待交叉核对。
