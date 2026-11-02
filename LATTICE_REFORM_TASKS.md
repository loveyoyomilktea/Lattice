# LATTICE 整改任务清单

权威依据：用户最新《LATTICE 完整整改与交付方案（可执行版，含 Redis，可分步续接）》28项任务；服从长期《完整方案》。替代之前7项任务编号，历史提交不重编号或升级验收。

当前业务 HEAD / 本任务开始 HEAD：b98d2ddb40f136a7b9f856f7db28b07cbae5c91e。
当前实时 HEAD：使用 git rev-parse HEAD；本文件更新提交仅记录任务状态，不是任务1实现checkpoint。
当前权威方案：用户《LATTICE 完整整改方案》，任务0含6步、任务1..27；旧编号和历史记录保留为历史，不据此升级验收。
当前任务：任务2 NT Cache 仓位主读迁移，代码与 Testnet 零仓位双轨一致性已验证；非零仓位双轨覆盖仍待真实成交。下文旧任务0/1状态是历史记录，不代表当前状态。

## 当前 order-enabled E2E 裁决（2026-10-09）

- ETH 单标的真实 entry 提交、接受、取消及生命周期状态已验证；不升级为多标的完整 E2E。
- SOL 报价单位契约挂起，归属任务7-12 quote 段结构定义。任务7 schema必须明确 gamma、k、sigma 的绝对价格/相对价格/按标的校准单位语义。保留 d1bbcf3b 的可观测性与 docs/SOL-QUOTE-UNIT-AUDIT-20261009.md，不在任务2修复。
- 非零仓位 flatten 依赖真实成交，挂起；本次不强迫成交或重复下单。
- Redis instrument 反序列化错误未解决，仍为独立边界。
本步开始HEAD：7a453f1d2e76b7528760aaa91b1b05766f8fab3e；本项实现与状态记录同一独立提交。

## 任务0：彻底移除 order_lifecycle（六步当前清单）

整体状态：进行中；第四步 SOURCE_IMPLEMENTED / STARTUP_REACHED / BLOCKED_BY_TASK3_CLOCK_API。
1. load_config缺失门禁移除：已完成（配置加载范围），f39501a0bd9161f630c6441a5e0224c9aa30744b。
2. 数量consumer：已完成（用户指定源码/parser范围），1132c0c806e246682b2c040f7bf2589298b0da37；订单运行效果未验证。
3. quote consumer：已完成（用户指定源码/build范围），1d551c005a5e3d9761034b578a78ec1770098162；实时报价效果未验证，既有clippy失败保留。
4. 解除run_order_lifecycle启动强制：已重新应用并提交。只移除required中的order_lifecycle并改config.get("order_lifecycle", {})，未改任何衍生消费。canonical双标的运行不再报缺失检查，已到达策略注册/Starting/on_start；随后报Clock.set_timer(interval_ns=...) TypeError。该Clock问题按用户裁决归任务3，本步不修。
5. portfolio_risk consumer：挂起 / NOT IMPLEMENTED；七字段未接线，按用户裁决依赖任务4或任务12，当前不阻止子步六。
6. 逐项拆除衍生消费：进行中；entry_side移出任务0，依赖任务1或任务12的双边订单身份及生命周期迁移。expected_outcome、observation_mode、hold_after_flatten_secs已移除；entry_timeout_secs、flatten_timeout_secs、max_runtime_secs、cycles、reconnect_after_position保留，逐项确认后实施。

子步六本项：SOURCE_IMPLEMENTED / STARTUP_REACHED / BLOCKED_BY_TASK3_CLOCK_API。app/lattice_live.py移除hold_after_flatten_secs的contract读取、hold timer、hold分支、分类器依赖和receipt字段；稳定性分类仅保留实际cycles和生命周期结果。数量、native quote计算、portfolio_risk、entry_side及其余五项消费未改。canonical runner进入策略Starting/on_start后命中既有Clock.set_timer(interval_ns=...) TypeError，orders_submitted=0，未出现hold相关错误；不是完整Testnet生命周期PASS。
本项验证命令：PYTHONDONTWRITEBYTECODE=1 .venv-nt-wheel/bin/python app/lattice_live.py --run-order-lifecycle --config config/testnet.json。
本次输出：/tmp/lattice_task0_step6_observers.out。策略注册及Starting/on_start均出现，随后TypeError: Clock.set_timer() got an unexpected keyword argument 'interval_ns'；进程exit1，orders_submitted=0，两字段相关错误未出现。按用户裁决满足本项启动验收，不是完整Testnet生命周期PASS；独立远端readback未验证。运行使用开始HEAD加本项未提交源码差分，runner原有receipt的code_revision只记录开始HEAD，不能视为原版HEAD运行证据；其testnet=NOT_RUN与真实连接边界不一致，原字段保留，不升级验收。
本项独立提交包含app/lattice_live.py与本清单，提交hash使用git log -1 --format=%H -- app/lattice_live.py取得。未回滚；未改私有配置、NT子模块或11个未跟踪文件。entry_side缺口继续依赖任务1或任务12，Clock错误留给任务3；本项完成后等待用户确认。

第四步实际命令：PYTHONDONTWRITEBYTECODE=1 .venv-nt-wheel/bin/python app/lattice_live.py --run-order-lifecycle --config config/testnet.json。
实际证据：缺失order_lifecycle错误=False；策略注册=True；Starting=True；on_start失败=True，错误为TypeError: Clock.set_timer() got an unexpected keyword argument 'interval_ns'。NT Data/Execution与Redis连接、空Cache加载、startup reconciliation日志出现；orders_submitted=0，process exit1，independent_remote_readback=false。此结果满足本步“进入策略初始化”验收，不是完整生命周期、Redis非空恢复或Testnet通过。完整原始输出：/tmp/lattice_task0_step4.out；工具输出保留于/root/.hermes/cache/terminal-output/out-1791383408-272144-5210.log（第一次尝试）。
第四步提交仅包含app/lattice_live.py两行实现和本任务状态记录；未碰NT子模块或11个未跟踪文件。任务0最终验收需任务3完成后再确认。
依赖裁决：任务0最终验收依赖任务3及尚未迁移的consumer；entry_side依赖任务1或任务12，portfolio_risk依赖任务4或任务12，按最新裁决从任务0当前拆除范围移出，不能沿用“任务1必须等待任务0最终完成”形成循环。任务5依赖任务4，任务6依赖任务5。旧任务10由任务0取代，不单独执行。

## 历史：前两次consumer实施记录（旧小步编号）

第二小步起点：1132c0c806e246682b2c040f7bf2589298b0da37。新增显式quote_contract、逐symbol Rust LiveGlftQuote→MMRS GLFTStrategy/VolatilityEstimator、NT on_quote/Portfolio.net_position接线、tick与单边5..50bps检查、receipt参数来源。私有配置仅新增已批准quote并核对其他字段不变；无秘密输出/入Git。详细证据：docs/QUOTE-CONSUMER-STEP2.md。
cargo check --workspace、release build、artifact import/LiveGlftQuote export、py_compile/rustfmt/diff检查exit0。canonical lattice_py.so SHA256 0959f267c8e1e44eefdc36f1291d86598ae488568d0ad2f6b8f29cc3a6e1000d。
真实canonical入口exit1：missing required order lifecycle configuration: ['order_lifecycle']，NT/网络/订单未启动。SOURCE_WIRED / PARSER_CHECK_OK / RELEASE_BUILD_OK / RUNNER_INITIALIZATION_BLOCKED；不是Testnet通过。严格clippy -D warnings另返回exit101：原有lattice-py/src/lib.rs:79 facts tuple type_complexity，本步未修改该行，不宣称全质量门禁通过。
保留旧单边identity/timeout/cycles等；GLFT双边计算不证明双边lifecycle完成，OBI/OFI/AdaptiveSpread四层组合和schema能力完全统一仍未完成；CALIBRATED缺provenance consumer明确拒绝。扩大任务0未完成，下一小步等待确认。本段和源码同一独立提交。

数量consumer checkpoint基线：6d7ce25081d23e4172b9386228a9cb6e5e85c6b6（保存已有未提交runner/Redis/Rust及测试，非验收）。本步新增base_quantity_contract：exact symbol scope、正Decimal字符串、无fallback；逐symbol NT Quantity用于entry提交/admission/成交比较/target/reset；真实flatten继续来自NT残仓。NT步长/精度不兼容提交前拒绝，不截断。只改数量，保留timeout/cycles/expected等其他旧消费。
权威私有配置新增批准ETHUSDT 0.01/SOLUSDT 0.1映射；其他参数/秘密保留，不输出、不进Git。
验证：parser映射正确；AST runner scalar entry_qty引用0；py_compile/diff exit0。真实canonical入口exit1，missing required order lifecycle configuration: ['order_lifecycle']；未出现entry_qty错误，但策略/NT/网络未启动。SOURCE_IMPLEMENTED，PARSER_CHECK_OK，RUNNER_INITIALIZATION_BLOCKED，不升级Testnet通过。
本步commit与本记录同一提交，可git log -1 --format=%H -- LATTICE_REFORM_TASKS.md取得；第二步仅确认后执行。

历史映射：旧“任务1：schema”提交 b98d2ddb40f136a7b9f856f7db28b07cbae5c91e 对应本方案任务7的schema静态成果，任务7仍待按新方案重新核对，不能标记整个任务已验收。

任务1实际启动检查：.venv-nt-wheel/bin/python app/lattice_live.py --run-order-lifecycle --config config/testnet.json，exit1，ValueError: order_lifecycle must be explicit when trading_enabled=true。发生于load_config、NT创建/网络前。未读取私有配置凭证值或输出秘密，未创建临时order_lifecycle，未执行任务10。订单事件/双轨一致性 Testnet NOT_RUN。
任务1没有业务代码修改，因此没有代码需要回滚；业务状态保持任务开始前。已有脏工作树与Redis接线全部保留，禁止git reset --hard清除这些前序修改。状态文件单独提交不代表实现成功。

当前依赖冲突：任务1/5/6要求NT真实启动，现有配置门禁待任务10才移除；若不允许临时配置/提前门禁迁移，任务1的真实启动验收无法先完成。不能用源码/Local/mock或研究caller替代。等待用户决定，不自动跳任务。

## 调整后的前置任务 0：移除 order_lifecycle 门禁

状态：原范围已完成；扩大范围本轮已回滚，未完成。
扩大范围起点：b28ef8d2b8bfa0582ea09924eab865fe65b3c85e。
本轮新增parser/参数化Rust consumer与runner迁移未达到完整验收：native首slice实际编译，但six_layer_risk_ready=false/orders_enabled=false，缺CircuitBreaker/Drawdown/VPIN实时owner输入，不能升级为可交易替代。未启动NT/交易所。本轮6份源码/ledger按.evidence-local/task0-start manifest恢复，私有配置受控恢复，前序parser门禁移除保留；新增consumer文件撤回。重建恢复PyO3 exit0，SHA256 05e10f09170c76d78fa84ab7bbf86abd3e9d974fc2c70169d763ce39a99f26c3。py_compile/diff检查exit0仅恢复检查。runner仍读取旧order_lifecycle；扩大任务0未完成，不进入任务1。
任务开始HEAD：6805722ffdd41a5bea945ad6264fbd9b546a9bc7。
commit hash：与本任务记录同一提交；git log -1 --format=%H -- LATTICE_REFORM_TASKS.md 可取得。
改动：仅load_config检查；缺少order_lifecycle不再拒绝，有该字段时仍要求对象并校验旧参数。不填默认或临时lifecycle。
验证：权威config/testnet.json通过load_config(allow_orders=True)，trading_enabled=True、order_lifecycle_present=False；未输出凭证。py_compile/diff检查exit0；未启动runner/NT/交易所。
边界：run_order_lifecycle仍依赖旧order_lifecycle，此提交不声称真实启动问题完全解决。
顺序：最新任务0前置授权覆盖上文历史依赖裁决。旧任务10（相同parser门禁）由任务0取代；旧1..9对应新1..9，旧11..28对应新10..27。下文保留旧28项编号作为历史映射，不静默改验收状态。

## 第一部分：用回 NT 原生

### 任务 1：替换订单状态机为 NT 事件回调
状态：BLOCKED / NOT_RUN（重试启动前置失败；没有业务编辑，不是本次实现回滚）
本次任务开始 HEAD：f39501a0bd9161f630c6441a5e0224c9aa30744b。
commit hash：仅本记录提交，无任务1实现checkpoint。
备注：NT回调已有接线，策略终态布尔/协调逻辑待替换；真实一致性未验证。
本次真实canonical入口检查exit1：ValueError: missing required order lifecycle configuration: ['order_lifecycle']，app/lattice_live.py:run_order_lifecycle；任务0 parser加载通过后，runner required检查仍拒绝，且后续直接消费legacy数量/timeout/cycle。策略尚未创建，NT/网络/订单/回调/双轨一致性均NOT_RUN。只改策略无法消除runner前置；未填临时配置、未迁移后续任务、未直接读取私有凭证。app blob169f41fe68648f2fbb0f6cb93bf7ed17669a4b19在本次检查前后保持一致。保留任务0与前序工作，暂停等用户裁决。

### 任务 2：替换仓位副本为 NT Cache 查询
状态：CACHE_PRIMARY_WIRED / PASS_TESTNET_ZERO_POSITION_DUAL_TRACK；NONZERO_POSITION_NOT_EXERCISED。
代码 commit hash：5f6e8f12c81530f90e107f912f3616bcbb8c1dd5。
备注：Cache positions_open(instrument_id, strategy_id) 为主读；旧 position_id/active_position_seen 保留为事件 shadow，仅比较和记录，不控制 socket recovery 或 flatten 目标。仓位数量/残量原有 Cache 查询保留。250 Python tests passed，任务2专项3 passed；Local 不替代 Testnet。
真实验证：现有 canonical --run-order-lifecycle --verify-zero-position-termination，使用唯一 config/testnet.json 且不写配置。单次观测 exit0，ETH/SOL 各2次比较、0偏差、0订单；独立readback exit0，signed terminal remote_zero_verified=true。两次均绑定上述代码revision。原始输出位于 runtime/task2-position-cache-20261009/{observation,independent-readback}.{stdout,stderr}.log。
边界：仅零仓位 Testnet 双轨一致性已验证；非零仓位/真实成交/flatten未覆盖，不声称完整生命周期PASS。stderr仍有Redis反序列化错误。旧未提交 evidence、私有配置、NT wheel与Lattice产物hash均保持不变；没有构建或回滚产物。

### 任务 3：替换固定 timeout 为 NT Clock
状态：待处理
commit hash：
备注：

### 任务 4：关闭 RiskEngine bypass
状态：EXPLICIT_BYPASS_FALSE / LOCAL_REGRESSION_PASS / ETH_ONLY_TESTNET_BLOCKED。
commit hash：本项独立提交，使用 git log -1 --format=%H -- app/lattice_live.py 获取；本项开始 HEAD 45881cfdbabfd23a61a18508a47e90137a78ef0f。
备注：三个 LiveNode builder 显式设置 LiveRiskEngineConfig(bypass=False)。加载运行时此前默认值已为False，因此不是本次才开启检查。NT Strategy submit -> send_risk_command -> RiskEngine.handle_submit_order -> check_order/check_orders_risk -> execution_gateway 为源码预检查链路；不把源码路由证据升级为本次Testnet预检查执行证据。
验证：显式配置回归RED（0处显式False）后GREEN；Python全套250 passed，exit0。未改Task2仓位逻辑、vendor、wheel、私有配置或旧未提交evidence；未构建/回滚产物。
真实验证边界：canonical CLI无ETH-only过滤，唯一config/testnet.json为ETH/SOL双标的；不改私有配置或扩大runner修改范围无法执行严格ETH-only验收。向用户请求选择保持双标的只验收ETH、挂起或授权过滤参数，未收到选择；本次Testnet NOT_RUN，零新增订单。ETH entry和RiskEngine实际预检查运行验收未完成。SOL单位契约与Redis错误仍挂起；不进入任务5/6。

## 第二部分：Redis 接线验证

### 任务 5：验证 NT Redis Cache Database 初始化
状态：PASS_TESTNET_REDIS_CACHE_INITIALIZATION
commit hash：使用 git log -1 --format=%H -- evidence/Redis-Task5-Initialization.json 获取本项独立提交。
备注：exercised HEAD d563284735ab72f18e89e5540fe34d359fa873fc；canonical order runner 的只读 zero-position 模式，Redis PING=PONG，NT 日志 Connected to redis v7.0.15、Cache database adapter set、Loaded cache in 20ms。exit0、stderr空、零订单、native signed terminal readback zero。证据 evidence/Redis-Task5-Initialization.json；源码/配置/产物/旧evidence hash未变。任务6和Production未运行。

### 任务 6：验证重启后订单和仓位恢复
状态：PASS_ORDER_STATE_RESTORE / OPEN_ORDER_RECOVERY_NOT_EXERCISED / POSITION_PENDING_REAL_FILL
commit hash：使用 git log -1 --format=%H -- evidence/Redis-Task6-Order-Restoration.json 获取本项独立提交。
备注：exercised HEAD 51849713c427456ebd2a293560f2dd4908bc1cb9。单次canonical ETH/SOL观察产生ETH订单O-20261010-030846-001-001-1，accepted后canceled，零成交；SOL未终结，180秒timeout SIGINT，process exit124 / receipt exit1，生命周期FAIL_CLOSED，未升级PASS。Redis原生load_all读回新订单CANCELED；fresh-process canonical只读重启exit0、stderr空，Strategy.on_start体执行前只读observer核验self.cache.orders()恢复同ID/状态/数量，共6笔；orders_open()=[]符合全部canceled，不证明open-order恢复。两轮native signed terminal readback均remote zero。仓位恢复挂起，依赖真实成交和非零仓位。证据evidence/Redis-Task6-Order-Restoration.json；源码/配置/产物/旧evidence hash未变。未修SOL、停止逻辑或Redis契约，未重复下单，Production未运行。

## 第三部分：配置层重构

### 任务 7：定义配置层 schema
状态：SCHEMA_UNIT_CONTRACT_DEFINED / RUNTIME_NOT_MIGRATED / SOL_GATE_BLOCKED
commit hash：使用 git log -1 --format=%H -- docs/QUOTE-UNIT-CONTRACT-20261010.md 获取本项独立提交。
备注：开始HEAD 048c8d8345dd2d686ed2c57a8bf1b56aa2d77526。quote.unit_contract显式RELATIVE_MID_V1，gamma/k为逆相对价格，sigma为年化log-return，tau为years，R为observed mid，Q为NT base数量，模型q=Q/L且L显式来自order.base_qty_per_symbol。完整公式、绝对/相对坐标等价、provenance与限制见docs/QUOTE-UNIT-CONTRACT-20261010.md。order.base_qty_per_symbol与portfolio_risk原有schema保留，不把静态字段当作caller接线完成。专项RED为缺失unit_contract；GREEN及完整Python回归完成。旧gamma=0.5/k=1.5不能静默改解释，归一化固定项5753.641449bps/side不满足50bps。源码依据为pinned MMRS GLFT/Volatility owner，未调参/放宽gate。当前七参数PyO3 API缺version/数量基准输入，任务9的显式consumer需先裁决wire边界。私有配置不改，后续strict parser可能明确拒绝旧配置；本项不是SOL运行PASS或Testnet证据。

### 任务 8：更新 parser
状态：PASS_LOCAL_PARSER_NEW_AND_LEGACY / STRATEGY_CONSUMER_NOT_MIGRATED
commit hash：使用 git log -1 --format=%H -- app/lattice_live.py 获取本项独立提交。
备注：开始HEAD cd9c1062a933bc01283522847515e8d6dbeb10f4。仅扩展load_config调用的quote_contract：unit_contract可选，存在时严格校验RELATIVE_MID_V1九字段和值；不存在时保留旧字段解析，不补默认、不转换gamma/k/库存、不改策略caller或wire。新旧非私有配置fixture均通过实际load_config且返回值完整相等；覆盖缺字段、额外字段、不支持值、错误类型。RED新契约被旧精确字段检查拒绝；GREEN专项2 passed，全套254 passed，exit0。私有配置、旧未提交evidence、NT/Lattice产物hash未变，vendor clean，无build/回滚、无网络/订单运行。此项仅parser验收，SOL仍BLOCKED；未进入任务9。

### 任务 9：策略层读取新字段
状态：PASS_NATIVE_RELATIVE_UNIT_CONSUMER / PASS_LEGACY_DUAL_TRACK / SOL_GATE_STILL_BLOCKED
commit hash：使用 git log -1 --format=%H -- crates/lattice-adapter/src/live_quote.rs 获取本项独立提交。
备注：开始HEAD e70a263d4258fc841549c4a23abe0d3298a2c5e1。Lattice Rust唯一quote owner新增RELATIVE_MID_V1显式构造，严格校验9字段和值及正base_quantity；contract与quantity必须成对提供，不完整/未知值不能fallback。相对路径向MMRS传入model_mid=1、model_inventory=Q/L，使用年化log-return sigma，输出按observed mid回算；旧七参数构造保留原absolute调用和原价差门禁。PyO3支持关键字unit_contract/base_quantity，unit_contract() getter和动态model_price_unit/diagnostics。canonical BoundedOrderLifecycleStrategy从quote_parameters.unit_contract读取，并按symbol传入entry base quantity；无契约走旧路径。focused Rust 6 passed（2 diagnostics + 4 units），Python全套257 passed，exit0；cargo build -p lattice-py --release exit0，artifact target/release/liblattice_py.so及lattice_py.so hash均886f7dd0c639f5abcccccb3c6e327863cc2fb65cb7cf7c0f4eea1ce031a54d87。旧gamma/k仍以测试证明50bps拒绝，未调参/放宽gate；未改NT vendor/wheel、caller时序、Redis、私有配置，未运行Testnet，SOL不升级PASS。

### 任务 10：移除 order_lifecycle 门禁
状态：待处理
commit hash：
备注：

### 任务 11：移除旧字段
状态：PASS_CANONICAL_LEGACY_CONFIG_REMOVAL / DATA_ONLY_RUNTIME_CONTROL_RETAINED
commit hash：使用 git log -1 --format=%H -- docs/TASK11-LEGACY-FIELD-AUDIT.md 获取本项独立提交。
备注：开始HEAD 7b96b8ed2667393bf23ec68fab503879db8a8d30。删除schema整个order_lifecycle定义及其4个残留字段，删除load_config旧分支、runner无用config.get读取、仅测试调用的lifecycle_stability_contract及旧fixture变量。其他列举旧字段已无canonical配置读取。私有Testnet仅核对key路径：无order_lifecycle/子字段；runtime.max_runtime_secs仍用于data-only运行，不改私有配置或data-only时序，明确保留，不能宣称全仓同名字符串清零。CLI/function/receipt生命周期标签、observed cycles分类、负向回归测试及历史evidence/docs/plans保留并分类。逐文件清单docs/TASK11-LEGACY-FIELD-AUDIT.md；RED为schema残留，GREEN全套258 passed，exit0。未改任务9/native/NT/Redis/wire或编译产物，不运行Testnet，不进入任务12。

### 任务 12：runner 多标的改造
状态：MULTISYMBOL_CALLER_PRESENT / PARTIAL_TESTNET_ISOLATION_OBSERVATION / SOL_FINAL_WARMUP_BLOCKED
commit hash：使用 git log -1 --format=%H -- evidence/Task12-Multisymbol-Isolation.json 获取本项独立提交。
备注：开始HEAD e7b9e52eaeeb8a13cc144268c72a4ccb718dc72c。当前已无single-symbol guard，逐symbol context/native router、NT Cache/Portfolio scope、全scope subscriptions/DataTester/reconciliation已存在；不重建重复owner。新增只读隔离分类和逐symbol quote计数/block reason，不修改原lifecycle classifier、终态/停止时序、quote/native wire。负向RED证明warmup不能当spread拒绝；全套259 passed。一次fresh signed readonly preflight exit0、远端全symbol zero、零订单；唯一order观察ETH订单O-20261010-043800-001-001-1 accepted/canceled无成交独立terminal，SOL零提交，12次spread拒绝且有warmup/零波动/时间戳拒绝；最终VOLATILITY_WARMUP。无routing errors，ETH709/SOL576 quote updates，signed terminal全scope零订单零仓位。180秒外部SIGINT process exit124 / receipt exit1，FAIL_CLOSED，isolation INCOMPLETE，不能升级完整PASS。证据evidence/Task12-Multisymbol-Isolation.json绑定base revision+实际diff hash；原始runtime/task12-isolation。私有配置/旧evidence/native产物hash不变；无repeat、无build/回滚，无任务13-16。

### 任务 13：配置层本地验证
状态：待处理
commit hash：
备注：宪法禁止Local验证；此任务名称与宪法冲突，届时须先明确，仅静态提交检查不算交易验收。

## 第四部分：归因链路

### 任务 14：fee 从 NT OrderFilled.commission 读
状态：待处理
commit hash：
备注：

### 任务 15：realized_net 从 NT Position.realized_pnl 读
状态：待处理
commit hash：
备注：

### 任务 16：execution_deviation 从 NT 原生数据推导
状态：待处理
commit hash：
备注：

### 任务 17：markout 从 SIM metrics-engine 读
状态：待处理
commit hash：
备注：

## 第五部分：Testnet 多标的验证

### 任务 18：Testnet 小规模验证
状态：待处理
commit hash：
备注：

### 任务 19：Testnet 扩展验证
状态：待处理
commit hash：
备注：

### 任务 20：Testnet 全量长时间运行
状态：待处理
commit hash：
备注：

## 第六部分：Production 切换

### 任务 21：Production 凭证配置
状态：待处理
commit hash：
备注：

### 任务 22：Production 上线开关
状态：待处理
commit hash：
备注：

### 任务 23：Production 首次启动
状态：待处理
commit hash：
备注：

## 第七部分：生产级运维

### 任务 24：监控看板
状态：待处理
commit hash：
备注：

### 任务 25：告警系统
状态：待处理
commit hash：
备注：

### 任务 26：应急机制
状态：待处理
commit hash：
备注：

### 任务 27：高可用
状态：待处理
commit hash：
备注：

### 任务 28：Production 就绪评估
状态：待处理
commit hash：
备注：

## 续接规则

新会话先读本文件，报告实时HEAD、当前任务与状态，等待确认；每次只做一个任务，独立提交/checkpoint/回滚。每任务开始前保存HEAD及已有未提交工作边界；失败只恢复本任务，不影响旧工作。失败后停止，不执行下一任务。

宪法优先：仅Testnet/Production，同一个canonical runner、单进程、Rust核心/Pythonwire、NT/MMRS/SIM唯一owner。动态TRADING主流标的，数量配置驱动；排除BTC/稳定币/封装资产/隐私币/Meme。不以30秒/单轮/单标的代替验收，不使用Local/Mock/Sandbox/Backtest。任务列表“已完成能力”是用户规划上下文，source/API、caller与实际runtime证据仍分别记录。

Redis必须实际证明NT初始化与非空订单/仓位重启恢复，PONG/空Cache不替代；allkeys-lru生产风险在Production评估处理。Production部署/账户操作需其阶段授权。
凭证按用户最新指令不轮换；不直接读取私有配置凭证值，禁止secret进入工具输出、代码、日志或聊天。
