# Lattice 目标库存驱动自适应交易系统：完整落地与交付方案

> **For Hermes:** 按任务逐项执行、规格审查和质量审查；适用时加载 subagent-driven-development。只有当前用户确认本方案后才开始实施。不得把委派目标收窄成反复审计以替代已批准的实现。

**Goal:** 在唯一 canonical Lattice 内，实现可连续运行的目标库存驱动系统：震荡交易、趋势条件下的回调建仓/分批兑现、假设失效退出和有界方向切换；真实资金实验与正式系统共用代码、路径和风险逻辑。

**Architecture:** NT唯一拥有行情、账户、订单和持仓事实；既有Rust风险/库存/生命周期owner拥有资金边界、数量和状态。新增一个Rust目标库存决策owner，输出带理由、版本和有效期的目标，而不是直接发单。GLFT仅为可选报价器，不作为最终策略定位的强制约束；不新增runner、账户状态或cleanup owner。

**Tech Stack:** NT、Rust/MMRS、PyO3、现有canonical Python Strategy、SIM原生归因、项目内Production配置和权威manifest。

## 0. 本方案地位和当前基线

只交付设计文档，不修改代码/配置/vendor、不构建、不提交、不发单。规划基线HEAD：180d181b946982302d893535d42f2c3644b54554，工作树dirty，不能认为当前所有文件已提交/验证。

本方案如获确认，取代“必须纯双边GLFT做市”的策略假设；不废弃原八块能力中的安全、唯一owner、配置、manifest和证据边界。不静默重编号旧Stage0–7或执行阶段0–9；本方案使用M0–M8独立里程碑并记录旧任务映射。

当前真实缺项：Cache mutation fence/全账户覆盖、最终dispatch、持久保护owner、canonical batch、Hedge close和terminal、动态signal wire、funding typed income/caller。历史测试与helper不等于这些项已闭合。新策略不能绕过它们。

## 1. 最终作品的行为合同

### 1.1 不是承诺盈利的自动网格

目标是安全、可解释、连续执行交易假设的完整作品，不是只展示盈利小单的演示。不能保证正收益；模型可信度与工程接通分别验收。正常entry为post-only maker，taker opening不在范围。获批停止/紧急减险才允许canonical reduce-only taker；绝不每fill立即flatten。

首个可执行闭环：有界偏多目标→回调被动买入→上涨被动减仓→假设失效停止加仓→退出→终态readback。闭环先包含真实安全执行，不等全部研究模块完成才允许后续授权的实证。

### 1.2 每标的一个目标库存owner

状态：RANGE、LONG_BIAS、SHORT_BIAS、TRANSITION、RISK_OFF。UNKNOWN/过期/缺失事实不能被当RANGE。

输出TargetInventoryIntentV1：symbol/instrument/account/strategy、member_epoch、intent_version、行情/账户证据引用、decision_time/valid_until、状态、signed_target_base、lower/upper_base、opening_buy/sell权限、reducing权限、失效理由/条件、所需风险预算与质量状态。金额/价格/数量采用现有exact Decimal/domain类型，不用float做风险边界。

库存事实保留long和short两个真实legs：净库存描述方向，gross及pending描述风险。对冲账户不能以净额为零忽略双边gross；close必须绑定exact PositionId。资金、杠杆和target不允许增加组合硬预算。

不允许只有target价格偏移而没有target库存合同；不允许只改receipt标签。

### 1.3 状态和策略

RANGE：围绕经批准的参考价值小幅库存摆动；参考失效停止开新风险。LONG_BIAS/SHORT_BIAS：允许保留有限方向库存与可交易余量，回调/反弹执行，不无限摊薄、不因浮亏自动加预算。

TRANSITION：停止旧方向加仓→撤销旧opening意图→保留未终态reservation→按真实成交更新旧库存→优先减旧仓→满足反向门槛才允许新方向。默认不同时开相反leg掩盖退出。

RISK_OFF：撤风险增加订单、禁止新风险；是否被动退出或紧急taker由已配置保护政策和canonical执行owner决定。

较慢方向层产生目标方向/置信和失效条件；较快L1 OBI+Trade flow改善挂单时机/数量/价格；VPIN只给流量风险，不能独自识别方向或“知情交易”。完整L2 OFI不是现有能力，未经批准不增加。

### 1.4 最小算法合同

初版不使用不可解释模型或提前假定alpha。方向分数由经波动归一化的多尺度已完成区间收益和持续性构成；窗口、权重、阈值和更新时间显式配置，严禁使用未来数据。每个特征必须定义单位、数据源、样本、覆盖/最长gap和有效期。

进入门槛强于维持门槛；反向需持续确认/冷却，但紧急风险退出不能受冷却阻挡。全部窗口参数在M1冻结后才能实施；没有获批数值不藏默认。

target风险规模 = 已批准symbol风险容量 × 有界方向强度。以现价换算base quantity只在Rust owner执行。仓位band、time stop、回调区域和假设失效条件都独立于日损硬熔断；这些不是对亏损的保证。

第一版方向分数可只运行shadow；M3用明确标记的外部受控intent证明执行闭环，不能把此受控intent称作自动预测。M4才接真实自动决策，两者不构成两个执行owner。

### 1.5 订单和经济约束

顺序：真实equity/保证金→组合hardcaps→symbol budget→目标/band→inventory owner每侧容量→分档→step向下量化/minimum省略→共同pending-aware admission→最终重验→batch运输。

opening买侧最坏场景必须包含所有买pending；卖侧对称，gross包含各legs，不用买卖pending互相抵消解锁风险。减险数量考虑已有close reservation且至terminal才释放。fill只更新事实并重算，不重复下单。

网格不是等量加仓表，是预算内的多档执行计划。base_qty库存归一化分母不随下注变化。普通盈利退出考虑入场/退出各自maker费、funding及退出容量；硬退出不要求先覆盖成本。markout用于质量分析，不与已实现盈亏重复计损。

## 2. 只保留一套owner和路径

|能力|唯一owner|canonical调用|
|---|---|---|
|行情/订单/账户/position truth|NT Data/Cache/Execution/Portfolio|现有BoundedOrderLifecycleStrategy回调|
|风险政策、portfolio headroom|既有Rust maker_batch_risk/live_portfolio + MMRS原生能力|quote和最终dispatch同owner|
|方向状态/target intent|拟新增crates/lattice-adapter/src/target_inventory.rs|typed PyO3→同一Strategy|
|opening sizing|既有maker_inventory.rs|target/band约束后形成side预算|
|ladder|既有maker_ladder.rs|venue量化/admission之前|
|close permission/reservation|既有maker_close.rs|exactPositionId回调与terminal|
|订单slot/command|既有maker_quote_state.rs/QuoteSlots|唯一continuous command driver|
|transport|NT ExecutionClient，app helper仅编排|admission后运输，不旁路REST|
|保护trigger|持久MMRS CircuitBreaker，现有adapter|canonical admission及受控退出，不用demo每次new|
|归因|NT事实→SIM/MMRS已明确语义|原economics owner，Python仅serialize|
|membership/history|现有RuntimeUniverse/manifest/reference lookup|bootstrapPaused，有效manifest优先|

新增模块必须先核验native现有能力；存在则适配，不复制公式/状态机。Hedge未有loaded证明就不能发送venue禁止的reduceOnly参数。

## 3. 任务执行合同

每个实施任务：读取当前owner和工作树→一个行为的失败测试→记录真实RED→最小实现→focused GREEN→同一canonical caller测试→独立规格/质量审查→源码冻结→必要artifact一次build→实际导入路径/hash→回归→精确stage独立commit。

禁止所有测试先堆完再造helper；每个阶段必须纵向接通。子代理分配精确文件owner，禁止多人写app/lattice_live.py；父唯一安装artifact和提交者。超时worker不重派同一泛审计，父读取部分结果后直接解决最小slice。审查与测试不能替代实现。未经证实的额外问题只入后续清单，不顺手扩大。

每条能力记录五层：source/API、typed wire、canonical caller、loaded artifact、runtime evidence。缺第五层总状态PARTIAL；本地完成可推进下一安全门，不循环要求先有实盘证据才能允许受控实盘产生证据。任何新账户/orderrun都须独立明确授权。

## 4. M0：冻结范围与交付基线

文件：本计划；新docs/TARGET-INVENTORY-OWNER-MAP.md、docs/TARGET-INVENTORY-ACCEPTANCE.md（实施时创建）；当前dirty源码归属。

步骤：记录实际mtime/HEAD/source revisions/import/hash；逐文件区分已有dirty与本轮；旧5批逐项映射为复用/仍阻塞/研究后置，不能删除未做项；冻结本次v1行为和M1参数表。不得清理旧源码/evidence/Redis。

验收：每个需求都能落到一个caller、owner、test及阶段；工作树残留无不明纳入；一份权威队列不重复编号。M0只安排必要审计，不再提交同一缺失清单作为进展。

## 5. M1：先修好承载策略的安全底座

### M1a 真实snapshot与最终admission

定位：vendor/nautilus-trader/crates/common/src/cache/mod.rs及Python Cache wrapper（按实际源声明定位），app/maker_readback.py、app/maker_command_admission.py、app/lattice_live.py。

缺失清单须先交：覆盖order/position/inflight/reset/adoption等相关mutation的owner fence，或owner内一致detach snapshot；账户/策略身份、scope、raw完整signed rows与request times。不得伪造Python计数、hash或refreshID当generation。必须定义生成范围和持有/序列化时的一致性，不能只加getter名称。

测试：更新/填单/取消请求/position/reset间插入mutation必须检测，外部symbol风险不遗漏，正常owned open状态不被误拒，reservation按nativeID去重。新增tests/test_target_inventory_dispatch_snapshot.py；复用test_final_dispatch_revalidation.py。

验收：同一canonical dispatch使用真实producer；stale/missing/mismatch拒绝，无净零冒充gross零。

### M1b 持久保护与动作

定位：maker protection_permission、MMRS CircuitBreaker、PyO3、Strategy on_start/on_timer/on_order/on_position/canonical admission及既有停止owner。

从config读批准政策：gross/net倍数、日损fraction、annualσ、连续亏损、快速回撤窗口、max leverage。明确日界/基准equity/入出金调整、closed PnL计数及rollingdrawdown单位；真实accountfacts缺失拒绝新风险。native owner在策略生命周期内持久，非vendor demo。

测试：触发前allow→各事件触发后deny→取消risk-increasingdesired→允许已核验减险→真实ownerreset权限；独立kill trigger不依赖行情持续到达；shutdown race保持原逻辑。新tests/test_target_inventory_protection_chain.py。kill不能自动恢复交易。

验收：policy→persistentowner→admission→既有canonical cancel/reduce→reconciliation/readback局部链通；远端动作实证留M6，未发生不报PASS。

### M1c Hedge close/terminal

定位：maker_close.rs、crates/lattice-py/src/maker_close.rs、app/maker_close_wire.py和Strategy真实callbacks。

测试exact LONG/SHORT identity、不对leg、overclose、duplicatefill、latefill、reject/deny/cancel/expired/filled顺序，reservation只按原owner终态释放；先登记后同步callback。source构造请求离线probe证明positionSide/flags后，loaded执行同codepath；不新造mock路由owner。

验收：不会把opening SELL当close LONG；终态幂等；未知状态继续quarantine。

### M1d canonical transport

定位：app/maker_transport_wire.py、drive_maker_slot_commands及现有NTbatchclient。

全部候选同批共享headroom→prepare/register→batch。取消、改单、提交先后严格定义，不改变停止竞态。cancel_order_list缺失不等于无batchcancel，先核验原生cancel_orders。请求weight和order-count绑定真实endpoint/config governor，不靠组数代替计量。

测试：synchronousack、partialresult、limit、failure、stalecommand，native testserver截获序列化HTTP使用同一client，可作为本地transport证据但不是BinanceProduction证据。实际venue请求M6授权后验证。

## 6. M2：目标库存决策契约和政策

拟增target_inventory.rs、PyO3 target_inventory.rs、tests/target_inventory.rs、tests/test_target_inventory_binding.py；修改既有maker_inventory输入适配。接口变更先列缺失清单并获批，不新增第二sizing。

逐个RED→GREEN：neutral target；long/short band；under/over target；pending双侧最坏场景；hardcap裁剪；旧epoch/expiredintent拒绝；target切换不能撤销尚未terminal风险。

政策只存声明式参数。真实target、regime、mid、sigma、quality不写配置。风险绝对值不能来自180/360实验金额。Hedge净目标与grossbudget分别建模。

验收：一个intent能被既有inventory→ladder→risk→slot消费；base_qty与执行量分离；无方向信号时保持paused而非默认中性交易。

## 7. M3：第一个完整纵向作品切片

一symbol、有界多头intent→回调entry postonly→partial/fullfill→Portfolio更新→分批被动close→假设失效撤旧entry→退出→terminal→独立readback。

文件：app/lattice_live.py现有Strategy、target wire、maker_inventory、close/slot/dispatch原owner；tests/test_target_inventory_canonical_cycle.py。

先真实NT对象/loaded测试，明示本地scenario；再canonical realmarket零订单验证。受控intent只测试执行，不假装自动alpha。首次真实订单必须M1 safety prerequisites通过并由用户授权；不能把“实现作品”当任意Production资金/交易授权。

验收：不只返回计划；same Strategy实际收到events并改变同一nativeowner；正常fill不马上flatten；持仓/预算/费用可对账；有正确超时和停止行为。

## 8. M4：自动市场状态与微结构接入

先实施透明baseline方向模型，非GLFT换名。明确窗口/权重/进入维持/失效/冷却/validity，M1冻结政策和units。测试no-lookahead、timestamp乱序、不同symbol隔离、缺数据不反转、快速风险退出不受冷却限制。

修复dynamic signals午夜问题：观测session在真实开始注册，并以覆盖/断流边界确认完整统计日；重连缺失区间不得视作完整；不能要求恰好午夜成交，也不能对不完整日外推成真实全天volume。owner/epoch注册和mutatingobserve属于需明确批准的statefulwire，先清单后实施。

weights区分启动基线与真实校准。baseline可工程可用但标UNCALIBRATED，真实权重推广需要walk-forward/heldout和成本后质量，不用fixture拟合。VPIN数据不足pause/widen/reduce须实际传到唯一执行permission，不止receipt字样。

验收：自动intent真实callback驱动M3完整链；任何改善盈利的主张另验，不以工程测试证明预测力。

## 9. M5：震荡/空头/方向切换与组合

先复用M3补short对称，再RANGE，最后long→transition→short和反向。旧pending和close未terminal前，不能以新target释放额度。采用固定数量的bounded slots而非无限开grid；按minimum省略。

组合预算共用现有owner；相关性压力不把net抵消当gross下降，不把其他symbol预计盈利当止损预算。funding/fee包含在账本，不用于扩大未知风险。

测试：trendreversal、whipsaw、单边持续、部分成交后切换、多个symbol同时触发、外部持仓影响、未知订单、restartintent/manifest一致性。tests/test_target_inventory_transition.py、tests/test_target_inventory_multisymbol.py。

验收：samepath实际同时隔离状态，风险没有双重owner；不能用单标的helper通过声称多标的完成。

## 10. M6：真实环境有界验收

与现有五批第三批对齐。先M1–M5本地闭环和canonical零订单。随后用户明确批准symbol、duration、风险配置、freshpreflight与读回范围，再运行唯一Productioncanonicalpath。当前无Testnet，历史Testnet技能示例不改变本项目授权。

记录：quotes/events、真实submission/ACK/partial/cancel/close/reject、owner/exactposition、risktrigger及实际动作、serialized endpoint/requestweight/ordercount、fundingcashflow、独立signedreadback及rawtimestamps。full/no/partialfill只是观察；未发生事件标NOT_EXERCISED/PARTIAL，不强迫成交。保护本地闭合后才运行venue订单证据，runtime结束先报告等确认，不自动升第三批或扩大。

取证失败preserveartifact/receipt，bounded修复重试需fresh条件；418/429不绕quarantine、不无限重试。Production与localreceipt分开保存。

## 11. M7：账本、funding、统计及性能

fundingseam已获批准：vendor独立typed /fapi/v1/income→losslessincome/asset/tranId/time/incomeType→account/product/environmentprovenance→现有FundingCashflow owner。pagination/completeness与dedup独立，不以FundingRate或余额差替代；交易ID缺失或冲突拒绝。先官方serde/clienttests→独立patch→freeze→canonicalNTwheel→loaded→canonicalcaller→真实readback；不能把批准任务再收窄为仅审计。

SIM不直接调参；MMRS校准quality门后canonical更新。输出总equity、realized/unrealized、fees、funding、持仓年龄、gross/net、markout、换向成本和尾部loss；严格防止归因重复扣损。γ/κ未校准可为工程交付终态，不自动拦底座运行；自动校准推广是单独能力。

性能：callback→decision→command、ACK、queue、p50/p95/p99、CPU/RSS、取消率和每symbol隔离。无提前宣称HFT。

## 12. M8：恢复、演练与最终交付

restart采用现有manifest（bootstrapPaused）、持仓/订单恢复和intent新鲜度。旧intent默认不可复活；策略参数baseline与生效版本可审计。kill独立、动作唯一、终态readback；维护/休市/换日/断流/队列满/构建失败均有门禁。一周观察实际经过，不自动宣布稳定。

最终交付含：可重复启动/停止命令、配置说明无凭证、五层矩阵、独立提交/provenance/artifacthash、功能与收益两类报告、精确未覆盖事件和后续清单。工作树既有未纳入源码清楚隔离，不伪报clean。禁止只交系统“已启动”。

## 13. 工具与测试基线

Python：/root/lattice-native-integration/.venv-nt-wheel/bin/python -m pytest tests/... -q；完整pytest tests/ -q。Rust：flock runtime/native-build.lock env CARGO_BUILD_JOBS=1 cargo +1.98.0 test --release -p lattice-adapter -p lattice-runtime -p lattice-py；对应clippy、显式项目文件rustfmt及compileall/diffcheck。本地结果记录真实exit和日志，不预填passcount。

NTvendor仅canonical runtime/nt-source-p9/target，buildprofile/packaging以LATTICE_BUILD_BASELINE.md当前有效段和实际manifest核对，禁止换错误python/新venv绕过；sourcefreeze集中一次构建。项目lattice_py.so原子install，不覆盖映射inode；新解释器确认导出/path/hash。官方cargo失败不能用抽取代码harness替代。

## 14. 权限与待确认参数

方案确认不自动授权真实订单。新增wire先交具体字段/API/owner/caller/为何现有不足/是否vendor/build/测试边界。已批准funding直接实施必要seam；其他跨模块control/vendor修改以当前明确授权为准，不将getter授权无限推广，也不把已批准当前技术任务反复挡回。

M1/M2实施前冻结参数表：方向窗口、波动归一化口径、状态门槛/持久性、target强度、band、entry回调区、策略失效/最长持仓、下单rate/预算、普通退出和紧急退出边界。先提出可解释baseline供确认，不需要用户懂模型才能填所有数字；未知值不能藏在Rust默认。已有批准风险政策保留，新策略不自行放宽。

后续项：维护保证金率与强平距离account-data owner；完整L2 OFI；高级统计去噪；实证权重/校准；更复杂组合模型。除明确总纲必需的能力外，未覆盖问题只一句话记模块，不顺手做。

## 15. 完成与退出标准

工程完成：M0–M8有对应成果且每项证据边界明确，canonical主循环无未披露组件阻塞；未发生runtime事件仍PARTIAL，不假PASS。第一份端到端成果必须在M3交付，不能拖到所有高级模块结束。

策略验证：收益单独评估，费用后净权益、回撤、持仓尾部和成交质量；不保证盈利、不以历史开发时长决定继续投入。若最小安全闭环不能完成，必须指明缺的owner/API及可执行解决路径，不继续泛审计；若工程通而策略无优势，保留底座但停止该策略，不扩symbol/杠杆掩盖。

本计划承诺的是可检验的执行方法与交付边界，不承诺未知网络/venue/数据条件下的完成日期、所有门禁PASS或投资回报。
