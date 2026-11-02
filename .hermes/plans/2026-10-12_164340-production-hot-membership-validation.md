# Production 热增删六场景验证设计

状态：DESIGN_COMPLETE；Production 六场景均 NOT_RUN。本文件是执行设计，不是运行证据。用户明确要求独立 commit，因此本轮提交仅包含本设计文档；不实施代码、不调用交易所、不启动策略、不创建定时任务。

## 目标和唯一链路

在真实资金账户逐项观察并验证 startup subset、hot-add、无仓 hot-remove、有仓被动退出、Redis 冷启动恢复、定时指标触发 hot-remove。唯一链路：Rust RuntimeUniverse → admission → 同一 canonical NT LiveNode/Data/Execution → reconciliation。控制客户端仅发送 Unix socket intent，无执行客户端。Production 唯一配置/凭证来源为 config/production.json；秘密不进入日志、命令参数或本文。

正常 entry 是 post-only maker-only；本次有仓移除要求 LIMIT、post-only、reduce-only 的被动退出，不允许自动 MARKET/taker 回退。γ/κ 保持 TARGET_SPREAD_INITIAL_UNCALIBRATED。所有运行控制、预算、观察窗口、阈值属于本验证协议/控制请求或受支持的 supervisor 接口，不加入交易配置运行控制字段。

## 当前代码审查：执行前必须消除的冲突

审查基线 HEAD 16c331ace67678b77c2d02b06da4f5a1ddfb7fd3；工作区含既有未提交更改，HEAD 不是完整源状态。以下为当前文件观察，不是永久能力判断；执行前对新 revision 重新检查。

| 能力 | 当前观察 | 执行门禁 |
|---|---|---|
| 启动部分 Active | app/lattice_live.py:2703 构建全部 symbols；2705 要求全部 admitted；未找到 initial_active/startup_paused 接线 | 必须在首个 entry 之前由 Rust 得到明确 Active/Paused 集合，不能启动后抢先 pause 冒充启动隔离 |
| 真正 hot-add | _hot_membership_command:3546；3592–3596 明确缺 metadata/WS/execution、ACK/barrier、persistence；已有 context 的 symbol 被拒绝 add | 必须取得 native readiness 并实际建立动态 context/router；不能用 resume 已预加载标的替代 |
| 完整 hot-remove | :3618–3621 明确缺 fresh clean、unsubscribe/barrier 和 confirmed persistence | Draining 或撤单不能代替 Removed；scope shrink 必须有 owner 验证 |
| 策略持久化 | _persist_runtime_universe_manifest:3188，:3221 返回 BLOCKED；全局 CAS helper 存在不代表方法已调用 | canonical caller 必须使用 CAS + 独立 backend readback，含 tombstone/epoch/history/intent |
| 冷启动恢复 | load_runtime_universe_manifest:985 只找到定义；startup_or_runtime origin 不可区分 | 必须证明启动 caller 读取恢复且 source origin 明确；不能靠手工读取 JSON 判定 |
| 持仓退出 | :4790 order_factory.market，reduce_only=True；构造设置 market_exit_reduce_only=True | 与被动退出要求冲突；在本轮不改代码范围下 S4 BLOCKED，不能以现有 MARKET 清理运行该场景 |
| 指标自动触发 | 未找到 hot-remove 性能监控 canonical caller 或阈值接线 | 必须确认既有 scheduler/metric consumer；没有则 S6 BLOCKED，不能临时另建 lifecycle owner |

Redis disposable 集成已验证（commit 16c331a，报告 evidence/Redis-Control-Snapshot-Integration-20261012.md）：CAS/read/version-key event 行为成立。RDB/AOF-off 测试没有证明 Production Redis durability、单 writer lease、策略调用或恢复。不能沿用为 S5 PASS。

若另有已完成 artifact/源码位置，应先记录其 provenance、真实 owner/caller 和当前 loaded hash，更新这张表；任何门禁未满足时，禁止启动对应 order-enabled 场景。本轮不修复这些缺口。

## 共用准备、隔离和判定

- 每个场景独立 run_id、进程、日志目录、signed preflight、控制 operation_id 和 receipt；S5 的两代进程归一个恢复场景。顺序 S1 → S2 → S3，前三者确认后再 S4，随后 S5、S6。前一轮终态未明确则阻断后续场景。
- 标的使用逻辑名 A/B/C/D，由执行前 fresh native metadata 选择真实可交易合约，不预设交易所状态或最小数量。A/B 是保留的 Active 基线，C 是预加载 Paused，D 是不在 startup manifest/context 的真新增标的。所有符号/quantity map 明确记录，数量按 fresh native price、venue min quantity/notional/step 和风险预算验证，不调 γ/κ 强迫成交。
- 每轮先独立 native signed readback 核对账户、LIVE endpoint、position mode、精确目标范围的 open orders/positions/inflight；外国订单或仓位明确阻塞，不自动清理。账户资金、真实 margin/leverage/headroom 与损失上限须可执行且填写具体值；未填写不得运行。不能把目标范围 clean 宣称为全账户 clean。
- 不改 config/production.json 内容。本验证要求的 cohort/初始集合若现有入口不支持，标记 BLOCKED，另立实现工作；不能生成临时配置或旁路 runner。Redis 使用稳定且批准的隔离 namespace/strategy identity，先验证无碰撞；不 FLUSHDB、不删除订单历史、不重置生产 manifest 来制造独立场景。S5 两代必须使用同一 namespace/strategy identity。
- 执行前记录 parent/vendor revision、dirty diff hash、caller hash、Lattice .so hash、NT wheel/native .so hash、配置非秘密摘要/hash、Redis namespace及实际持久化设置。源码/API、loaded artifact、Production runtime 分别列证据。
- 独立远端 readback 必须标明 client/连接身份、native API、signed provenance、请求/响应时间、目标集合和 query errors。若只有同一 LiveNode Cache 查询，仅标 LOCAL_SAME_NODE，不能替代独立远端证明。只读 observer 不创建第二个交易 runner，不使用手写 REST 签名。
- PASS：所有必要分支有当前 run 实际证据且终态确认；FAIL：违反边界、身份串扰、错误退役或风险扩大；PARTIAL：只完成部分链路或有限窗口未触发必要成交；BLOCKED：前置能力/证明不具备；NOT_RUN：尚未执行。无成交本身不定义 FAIL；也不证明有仓退出。
- 每轮只有一次 bounded 观察；控制重传仅允许相同 operation_id+相同完整 payload 查询/幂等恢复。超时后先 status/readback，不发新 ID 盲目重复。每轮结束恢复 entry 禁止，使用 canonical managed stop；独立核验目标终态和进程退出。外部 timeout/信号、cleanup 成功不能将失败运行升级 PASS。
- 429/418 或签名错误立即停止外部请求并保留 provider cooldown/error，不重试探测。凭证泄漏、未知归属、回调 barrier 不可信、risk/query 范围缩水且残量未清即 FAIL_CLOSED。

观察时间是设计初值，不是已实现定时器：ready 等待最多 120s，稳态窗口 180s，无仓移除最多 120s，有仓被动退出最多 900s；每轮总预算在 run protocol 明确。只有现有 canonical 控制/stop 机制可以执行这些界限，若其超时路径会自动 MARKET，相关场景禁止启动。fresh proof TTL 采用 native owner 的既有契约，不能扩大 TTL 迁就实验。

## S1：启动部分 Active

初始：startup catalogue/context 预加载 A/B/C；Rust 初始 permit A/B=Active、C=Paused，持久化/初始化在任何 entry 提交前完成。新建受支持的场景 namespace，不能修改已有 manifest。C 仍在 metadata/data/query 风险观察范围。

步骤：fresh preflight；启动唯一 canonical runner；保存 on_start universe snapshot；观察 180s；独立 readback 和 managed stop。

必须证据：A/B 各有行情、quote generation、admission、venue accepted maker order；C 有 metadata/context、订阅/预加载证据，entry admission 被拒，venue 不存在 C 新 entry。若 A/B 全部被 warmup/risk 阻断，PARTIAL，不能以 C 无订单判定全部通过。

PASS：精确初始集合，C 自第一笔订单前即禁止 entry；A/B 实际报价/订单且无身份串扰。运行后 pause C 只能证明运行时 pause，不能通过本场景。

当前：BLOCKED / NOT_RUN，初始部分 Active caller 未确认。

## S2：hot-add 真正未选中 D

独立初始 A/B Active、C Paused预加载，D 不在 startup成员/context/router。预加载 C 的启用属于 resume，不作为此测试。

步骤：先记录 A/B 三分钟稳定基线；读取 fresh universe/scope版本；用既有 owner-only socket 发 add(D, explicit base_qty, expected_version, unique operation_id)；读取 accepted和status；跟踪 Cold → Warming → Active；观察 D 实际报价及 accepted maker order；核对 A/B继续运行；结束全轮。

已有控制模板（变量必须来自本轮真实 snapshot，不是固定值）：
```sh
.venv-nt-wheel/bin/python tools/runtime_universe_command.py --socket "$SOCKET" add "$D" --operation-id "$OP" --expected-version "$VERSION" --base-qty "$QTY"
.venv-nt-wheel/bin/python tools/runtime_universe_command.py --socket "$SOCKET" status --operation-id "$OP"
```

必须证据：fresh catalogue generation、Data parser与Execution metadata就绪、真实 subscribe ACK(request_id/connection_epoch)、context quantity/risk状态、router symbol/member_epoch/order身份、versioned scope扩张、account scope reconciliation、CAS/backend readback、warmup、fresh PRE_ENTRY；Active 之前不得提交。accepted intent不是 completed。

A/B影响检查：同一进程/LiveNode，permit保持Active，持续quote计数增加，无无关cancel/drain/identity变化；数据间隔异常超过本轮行情freshness阈值必须记录并归因，不能要求订单数量完全恒定。

PASS：D完整就绪并取得真实报价/accepted订单，A/B连续运行。仅Cold/订阅或者无订单为PARTIAL/BLOCKED。

当前：BLOCKED / NOT_RUN，caller显式缺readiness/barrier/persistence。

## S3：无持仓 hot-remove Active A

独立初始 A/B Active；A必须有已accepted的被动挂单且 fresh account-scope signed positions为零。

步骤：fresh签名确认A无仓；发remove；Rust Draining先关闭新entry admission；cancel A owned订单，记录terminal；重复fresh target readback覆盖撤单竞态；若此时发生fill，将本场景标PARTIAL（无仓前提失效），保持Draining，不冒充S4且不自动MARKET；只在本轮被动退出安全机制已证明且授权时处理残量，否则人工incident gate。

真正无仓链路：remote orders/positions=0 + local orders_open/positions_open/orders_inflight=0 → unsubscribe真实ACK → 下游callback barrier consumed → scope shrink owner CAS → durable Removed tombstone confirmed。每步版本/epoch关联，同一operation。

Draining之后新admission/submit必须为0；已在途submit/迟到fill单独归类并由owner处理。不能以ACK代表callback停止。历史订单/position/route身份保留，Removed不能复活。

PASS：真实撤单终态、fresh零态、barrier、scope/durable退役，B继续报价和订单。只Draining/canceled而未Removed为PARTIAL。120s未完成留Draining，scope/risk覆盖保留。

当前：BLOCKED / NOT_RUN，完整退役proof/barrier缺失。

## S4：有持仓 hot-remove A，被动reduce-only退出

必须先通过S1–S3且确认当前artifact绝不会自动MARKET回退。独立启动A/B；只观察正常maker产生的真实filled/position事件，不人为交叉价格或另建仓位。限定180s观察未获得仓位则NOT_EXERCISED/PARTIAL，不能追加试单强迫满足分支。

步骤：对实际非零A仓位记录side/position_id/member_epoch/native残量及fresh signed hedge各腿；发remove；Draining停止普通双边entry，取消已有entry并等terminal；仍保留A行情/context/router/risk/readback和执行能力。

等待期间只允许降低该实际仓位的LIMIT+post-only+reduce-only报价：数量不大于fresh residual，方向与position side对应；只按原生tick/step和现有定价语义生成，无跨spread追单、无base_qty替代残量。每次fill/partial fill先更新NT Cache，再重算剩余量；存在close inflight时不能重复超量挂单。日志区分普通entry quote（禁止）和reduce-only close quote（允许）。B保持运行。

最大被动等待900s从Draining单调时间计时；状态查询每5s、独立远端检查建议最多每30s且尊重统一限流，quote更新仍由WS/canonical模型驱动。30s作为审计观察间隔，不擅自修改order TTL。现有close order TTL/replace规则必须在执行前从owner记录；缺失即BLOCKED。

900s仍有残量：记录PASSIVE_DRAIN_TIMEOUT/PARTIAL；拒绝Removed，保留风险/query范围，关闭新entry，不自动MARKET、不盲目重试。由运行前明确的人工值守接管，或已验证的canonical安全退出机制取消剩余close orders后保持受监管仓位；不能直接kill进程或断开无人监控仓位。若现有managed stop强制MARKET，场景不得启动。

零仓后仍必须等待所有close order terminal + fresh signed每个positionSide=0 + local triple zero + unsubscribe/barrier/scope CAS/persistence，才能Removed。无净额为零冒充LONG/SHORT各腿为零。PASS要求实际被动reduce-only成交与关闭，不以无仓/无成交通过。

当前：BLOCKED / NOT_RUN，源码现有MARKET退出违反此场景。

## S5：hot-add 后两代冷启动恢复

独立generation G1：A/B为startup origin；D按S2新增并完成Active，记录origin=runtime_add、operation_id、member_epoch、universe_version、显式quantity、scope、snapshot/event keys、CAS确认和独立readback。尽量选择fresh无仓窗口，停止时maker全部cancel/clean。managed stop不能把D成员改为Removed，否则不能测试Active membership恢复。

记录停止前后manifest，验证停机未篡改D membership；G1退出并释放同一writer lease后才启动G2。G2必须沿用相同稳定Redis namespace/strategy/account/environment binding；session改变；不能把instance UUID当唯一manifest键导致丢失；不能union config复活tombstone。配置不新增D。

G2：native backend加载manifest → Rust恢复Active/Warming为Recovery并拒绝entry → fresh metadata/WS/execution/context/router历史identity、risk/scope/reconciliation重新建立 → durable恢复完成 → Active。旧PRE_ENTRY不能复用；新entry取得fresh证明。记录G1/G2 pid/session、版本、epoch、origin和hist order ID对应。

PASS：D从Redis恢复，config未含D且未人工重发add；A/B startup与D runtime_add来源可明确区分；历史route/Removed tombstone保留；G2恢复授权前零submit，完成后D真实quote/accepted maker order。仅Redis GET存在或Rust snapshot单测不通过本场景。

检查Production Redis AOF/RDB/fsync策略只读并记录；优雅两代重启证据不宣称crash/power-loss durability。本场景不SIGKILL、不删除Redis数据、不改Redis设置。

当前：BLOCKED / NOT_RUN，startup恢复caller/origin与策略持久化缺口。

## S6：定时性能检查触发 remove

独立A/B运行，仅既有只读metric evaluator作为控制请求发起者；Rust/canonical lifecycle仍是唯一owner。先确认实际scheduler（NT Clock或已有受支持任务）和source caller。调度每30s一次，统计窗口300s，连续3次有效窗口命中任一指标触发；同一member_epoch只提交一次remove intent，重启/重入必须operation_id幂等。不创建本轮cron/新执行runner。

提出以下未校准验证阈值V1，执行前写入run protocol并确认风险预算可支持，不写交易配置。它们不是盈利模型校准或既有实现事实：
- 浮亏：使用NT position和fresh mark/native price；按symbol求loss=max(0,-unrealized_pnl)，当loss达到该symbol批准loss_budget的50%。loss_budget必须是实际金额并以账户可承受损失定义；缺失禁止运行。
- 库存漂移：abs(actual signed inventory notional-target signed inventory notional)/approved symbol inventory cap ≥0.50；hedge各腿gross cap单独硬风险检查，不能净额抵消；目标来自原生GLFT inventory contract，不能替换为venue floor。
- Markout：1s/5s/30s成熟样本，主触发使用5s value_bps均值 ≤-5bps；至少20个真实fill样本。buy用(mid(t+5s)-fill_price)/fill_price，sell用(fill_price-mid(t+5s))/fill_price，乘10000；是否fees另列，markout与maker price deviation分开。未来quote缺失不插值。
- 成交率：已terminal且accepted的正常entry订单中有fill的订单数 / 全部terminal accepted entry订单数 ≤5%；至少20笔且窗口覆盖300s。reject/deny单列，reduce-only退出单列，open订单右删失不进分母；不得频繁撤挂制造低成交率。

共同质量门禁：源timestamp fresh，价格/position/identity完整，denominator足够，metric schema/version和native owner明确。缺数=INSUFFICIENT_DATA，不以0填充触发。硬风险limit继续由原有risk owner负责，不能等三窗检查。

实盘验证：先shadow三窗保存判定；满足真实指标后canonical scheduler自动提交remove；跟踪完整S3或S4链路，B继续运行。没有真实阈值命中则NOT_TRIGGERED/PARTIAL，不算触发PASS。不可伪造亏损/markout或主动制造差表现。若要验证调度和触发链，可另经确认使用明确标记的低风险验证阈值使已有真实窗口自然命中；其证据只证明机制，不证明上述V1经济阈值。

PASS分开列：metric derivation、threshold evaluation、timer callback、自动intent、dedupe、remote remove终态。若命中有仓，只有S4被动退出已可用才允许自动remove；否则S6 BLOCKED，不能通过现有MARKET路径。

当前：BLOCKED / NOT_RUN，scheduler及指标阈值consumer未确认。

## 完整日志、receipt与每场景摘要

新目录 evidence/production-hot-membership/<run_id>/s01…s06，每场独立raw stdout/stderr，JSONL quote/data/order/lifecycle，controls.jsonl，preflight.json，remote-readback.jsonl，manifest-before/after.json，receipt.json，hashes.json。保护文件权限，脱敏headers/query签名及account敏感字段；不修改旧evidence。

共同字段：scenario_id/run_id、environment LIVE/Production、caller/source/artifact hash、pid/session/node/client/account redacted identity、symbol/instrument_id、origin/member_epoch、universe/scope版本、operation_id、event seq、ts_event/receive/monotonic、quote age、permit、admission reason、client_order_id/venue_order_id/position_id、side/positionSide/order_type/post_only/reduce_only、qty/fill/residual、fee、markout maturity/sample_count、error、native receipt/query scope和provenance。

日志摘要分别输出：
- S1：初始Active/Paused精确集合，各symbol data/quote/submit/accepted/fill计数，Paused entry=0证据。
- S2：每个readiness阶段时间/generation/epoch，D first quote/accepted时间，A/B连续性计数，CAS及scope完成。
- S3：Draining时点，最后entry admission/inflight归属，cancel/terminal、每次zero readback、ACK/barrier、Removed时点和B连续性。
- S4：真实初始仓位、每笔被动close submit/partial fill/residual，等待/超时、最大时间、MARKET/taker count=0，最终每腿零态及退役；风险事件单列。
- S5：G1/G2 namespace/session/origin、snapshot version/hash、恢复阶段、fresh证明、首次新quote/order和历史identity。
- S6：每次tick四指标value/unit/window/count/quality，连续命中计数、reason/threshold_version、自动operation_id、去重次数、remote终态。

receipt必须有每场独立status、gate_status、expected/observed target set、必要branch NOT_EXERCISED、errors、remote clean scope、supervisor exit/signal、runner exit、logs路径/hash。聚合六场时不能丢场景，PARTIAL/FAIL不得升级PASS。本轮没有这些运行日志，日志摘要统一NOT_RUN，仅source audit可用。

## 执行交接与独立提交

1. 复核当前revision和artifact，核对所有BLOCKED项；在不改vendor/caller/wire/stop边界下不能满足的能力，单独报告，不现场绕过。
2. 填写真实A/B/C/D、venue rules/fresh quantities、账户损失/库存/总运行预算、现有close TTL、操作者接管方式，确认canonical CLI支持初始subset及bounded控制。
3. 只读fresh Production preflight；获得对应bounded order/被动退出执行范围确认后逐场运行。不能把本文设计提交视为立即交易命令。
4. 按顺序每场一次，逐场保存实际结果并终态核验；遇BLOCKED/未知残留停止，不混跑，不强迫成交。
5. 实际验证结束后另作evidence-only独立commit；记录受测source revision与后续证据commit区别，报告结果、每场验证、commit hash、每场日志摘要。

本设计交付commit仅allowlist此文件，保留全部既有dirty源码和vendor变化。设计完成不代表六场Production验收通过。
