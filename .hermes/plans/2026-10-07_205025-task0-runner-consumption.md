# 扩大任务0：移除旧 lifecycle 消费 Implementation Plan

evidence_class=HISTORICAL_ONLY
source_revision=b28ef8d2b8bfa0582ea09924eab865fe65b3c85e
worktree_revision=331d9357f305372c9fddc3909146620a58c72eba
runtime_verified=false
superseded_by=docs/CURRENT-PROJECT-STATUS-20261008.md

> For Hermes: 本轮仅计划，用户确认后执行；不修改业务源码或私有配置，不启动runner。

Goal：load_config、run_order_lifecycle及其嵌套策略/分类器不再读取order_lifecycle，保留真实订单提交/撤单/flatten/回调/归因/恢复链。
Architecture：同一canonical runner和NT LiveNode；NT订单/仓位事实owner，Rust/MMRS计算，Pythonwire。
基准HEAD：b28ef8d2b8bfa0582ea09924eab865fe65b3c85e；已有脏工作树必须全量保存后才编辑，不reset到HEAD擦除已有实现。

## 精确位置（当前源码行号）

app/lattice_live.py:run_order_lifecycle范围1429..3189。
- 1437 required包含order_lifecycle；1442 config[order_lifecycle]；1443/1444/1445交给stability/outcome/rejection contract。
- 1555 entry_side；1557 entry_qty；1595 ctx.reconnect_after_position；1960 on_start重连订阅开关。
- 1974 max_runtime_secs；2324 entry_timeout_secs；2564 flatten_timeout_secs。
- 1860 configured-cycle聚合；2409循环次数；2411/2415/2420固定hold。
- 1970 reduce-only无仓观察分支；2221正常entry开关；2251 crossing报价分支。
- 2946/2948终态验收的cycle/hold；2968 expected_outcome；2981 observation_mode；2988 stability分支；2989 rejection分支；2993 expected-no-fill分支；3000/3003配置cycle/hold分类。
- 3100/3102 receipt configured-cycles/hold；3110 expected_outcome；3114 observation_mode；3119旧rejection selector分类输出。
- entry_qty衍生变量消费：1565、2182、2191、2294、2304、2315、2384、2395、2437、2507、2658。
- entry_side衍生消费：1556、2250、2252、2303、2314；flatten_side：2181、2190。
其他读路径：load_config 496..516仍在有字段时读取并解析旧配置；辅助contract 59..72、136..148读取旧字典成员。全库Python精确搜索["order_lifecycle"]/.get("order_lifecycle")返回2处：497与1442。不能只消除2个直接下标而保留alias消费。
同名CLI --run-order-lifecycle、函数名、历史文档/receipt/schema字符串不等于字段读取，不用全库字符串零命中替代AST/调用链验收。测试旧fixture单独记录依赖，不运行mock或删除历史证据。

## 参数和语义替代

1. 数量：order.base_qty_per_symbol exact scope，正Decimal字符串，NT instrument精度/步长；flatten按NT实际仓位和closing side。不得全标的共用scalar，不默认数量。
2. 方向：双边LIMIT/post-only entry是固定做市语义，非默认BUY；按bid/ask分别路由订单身份，不能复用单entry覆盖。flatten由native仓位决定。
3. 报价：quote显式GLFT γ=.5 κ=1.5 horizon3600000 φ0 dynamic false min5 max50，INITIAL_DEFAULT来源进receipt。真实NT行情/库存+native波动率进入参数化MMRS；不能用researchfixture。
4. 风控：portfolio_risk原字段精确保留，每次admission重新Portfolio.account→USDT balance_free，不复用账户副本/初始资金；Rust动态阈值，挂单/仓位实际事实。缺输入failclosed。
5. entry/flatten timeout不迁移为30s默认；NT Clock调度native quote/risk评估，撤单由有效性/风险，flatten重试由真实库存与native订单终态/风险决定。
6. runtime/cycles：持续运行到人工停止/风险熔断，唯一supervisor协调；cycle只是实际统计，不是次数停止门禁。不能把inventory_horizon当运行时限。shutdown成功条件仍all-symbol终态和clean读回；不得因移除deadline而丢失错误清理机制。
7. reconnect固定native能力，断线状态驱动，恢复先对账；不能把原position后故意reconnect开关硬设true反复断线。
8. expected/observation：只记录真实NT events、数量、拒单原因；OBSERVATION_ONLY/PARTIAL，不使用预设分支。固定hold移除，必要cooldown来源真实risk状态，不hidden timer默认。
9. 基础endpoint/credentials/Redis/runtime账户模式保留，不读取秘密输出，不再单独要求无consumer的risk空字典阻挡新结构。

## 实施步骤

A 保存受影响文件、完整工作树差分、未跟踪文件和artifact身份；只一个writer。
B 新参数contract及native参数化consumer准备好；保留existing execution/cleanup/attribution。初个垂直slice review参数顺序/单位/时基/negativeinventory/qty/pending风险；禁止大段删旧runner换只读stub。
C 同步load_config、runner嵌套strategy、分类器/receipt，清除legacy alias/selector；私有权威配置只允许受控内存读取并allowlist非secret输出，显式参数不得在代码默认。
D 全库字段消费/AST核对；新参数缺失/非法failclosed；旧order_lifecycle如存在不消费、不归一化到新值。旧schema何时删除不在本范围自动扩展，报告兼容边界。
E 提交前compile/必要Rustbuild/diff检查；然后fresh canonical Testnet前置，启动同一runner证明策略初始化，不使用旁路空node/临时config/短时order验收。启动成功与订单完整生命周期证据分开报告，未完成后者不升级。
F 用户每一步报告确认：计划→实施→验证/提交；不在未完成扩大任务0前执行任务1。独立commit只stage本任务hunks，ledger同步，失败仅恢复本轮变更。

## 默认值边界

用户允许默认值，但不默认symbol/qty/方向/运行时限/结果选择器，也不默认行情/余额/风险事实。批准的κ1.5/horizon1h优先权威quote显式配置并标INITIAL_DEFAULT。NT框架已有非业务默认可保留并报告，不用新的隐藏控制默认伪造完成。

## 本轮交付

仅此计划文件。搜索结果和准确行号来自当前源码；无源码/配置/任务ledger编辑，无网络/订单验证。本任务扩大涉及真实consumer和生命周期迁移，不是删除一个required元素即可完成。
