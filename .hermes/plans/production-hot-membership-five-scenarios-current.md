# Production 热增删：五场景当前裁决与实施门禁

本文件依据用户最新裁决，覆盖 af5edc6d 中六场景设计的冲突部分；原文保留为历史。场景六取消，不做 scheduler/指标 consumer。有仓退出保持 canonical reduce-only MARKET，不实施被动挂单等待或900s被动退出预算。正常 entry 继续 post-only maker-only。

## 保留的五个场景

1. 初始部分Active：配置多个标的并预加载；首个entry前Rust permit明确Active/Paused；只有Active报价/订单，Paused保留metadata/context/query范围。启动后pause不替代启动隔离。
2. 真hot-add：未在启动成员/context中的标的经Cold、fresh metadata/Data/Execution readiness、真实subscribe ACK、context/router、risk/scope、CAS/event/backend readback、warmup及fresh pre-entry转Active；其他标的继续运行。
3. 无仓hot-remove：Active→Draining，拒绝新entry；canonical cancel终态、fresh account范围远端/本地orders/positions/inflight零态、unsubscribe ACK、owner consumed callback barrier、scope shrink、CAS/event确认Removed；历史身份和tombstone保留。撤单竞态fill另记，不能冒充无仓覆盖。
4. 有仓hot-remove：取得真实maker fill和position；Draining取消entry，按fresh NT residual、position_id/side通过canonical reduce-only MARKET平仓；记录submit/accepted/partial或full fill、残量、position closed；每个hedge腿归零且orders/inflight零、ACK/barrier/scope/persistence完成后Removed。若MARKET拒绝/超时/残量不清则FAIL/PARTIAL并保留覆盖，不回滚产物，不REST清理，不重复试单强迫通过。
5. hot-add冷启动恢复：G1新增标的经CAS+event确认；G1完整stop后G2同一稳定namespace/strategy/account启动；loader在entry前读取Redis，Rust恢复为Recovery；保留startup/runtime_add origin、member epoch、历史router/order身份、Removed tombstone；fresh metadata/subscription/context/risk/scope/reconciliation后Active。旧entry proof不可复用，配置不能union复活Removed。

逐场独立run_id、日志与preflight/readback；先1/2/3再4，5独立两代恢复。Production尚未执行，全部NOT_RUN。原设计的共用日志字段、独立signed readback、source/API/artifact/runtime分层、失败保留、凭证与唯一canonical链路规则继续有效；被动退出和S6全部失效。

## 本轮源码审查与局部实现

基线HEAD af5edc6ddeced4edc5b93b078bd41f789a551c4d，大量既有dirty caller/vendor源码。当前loaded `nautilus_trader.common.Cache`没有persist_control_snapshot/read_control_snapshot导出。native源码已存在这两个API，但loaded artifact尚无证明。

策略 `_persist_runtime_universe_manifest()` 的局部修改已在工作区实现：调用既有CAS helper；expected_version取最后backend确认版本；精确独立readback确认后才推进该版本。新canonical Strategy测试先RED（backend_confirmed=False），修改后相关14测试GREEN（0.72s）。这仅证明方法调用接线，不证明生命周期自动调用、完整manifest/epoch历史、Production Redis或启动恢复已完成。

该caller方法本身是此前未提交功能；从pre-task差异生成的窄patch向HEAD index预检失败：`patch failed app/lattice_live.py:3216`。因此没有提交整个dirty caller来夹带既有实现。源码小项暂未提交；测试保留工作区；代码和产物未回滚。需要明确授权将相关既有caller/依赖作为 reviewed baseline独立提交后，再提交本轮接线，或使用已提交对应baseline。不能给出虚假实现commit。

## 必须确认的native范围

只在确认后修改以下owner/interfaces，不建立第二执行链路：
- Binance Futures Data/WS：subscription generation和connection epoch，真实ACK/error、所有producer fence、DataEvent同FIFO barrier marker；common/data/live owner在DataEngine与strategy callback消费后完成receipt。`streams/retirement.rs`当前ACK后仍固定OwnerConsumptionUnavailable。
- LiveNode Data/Execution readiness：在同一owner调用native metadata refresh、验证共享Cache和execution parser，公开真实generation和scoped receipts到Python caller。transport ACK不能替代callback quiescence。
- LiveNode retirement/scope owner：admission命令fence、execution ingress barrier、activity revision、membership epoch验证、applicable clients/account/provenance/expiry、manager pending work零；query/apply同一owner turn安全发布scope。`complete_retirement_query()`当前仅处理查询与cache观察，不发布完整退役。
- NT Cache PyO3已有CAS/readback导出与canonical NT wheel构建加载验证：只补所需接口和产物，不修改Redis生产数据。
- 仅确有缺口时补Lattice Rust/PyO3接口，维持Rust成员owner；Python仅wire/orchestration。本轮不改变quote、γ/κ、配置runtime字段或现有MARKET退出/停止调用顺序。

当前状态：S1 BLOCKED（初始subset）；S2 BLOCKED（native readiness和caller）；S3 BLOCKED（barrier及安全scope shrink）；S4 MARKET冲突已撤销但退役链仍BLOCKED；S5 BLOCKED（完整manifest、loader启动、Recovery接线）。本文件为最新五场景设计和阻塞记录，不是实现/Production PASS。
