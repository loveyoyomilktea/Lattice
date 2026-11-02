任务：L2 + 库存驱动单向持仓做市系统 · 完整施工方案（终版）

这是施工指令，不是讨论稿。按以下方案连续执行，不再发选择题，不再等确认。只有触发"无法在架构内解决、必须新建第二条链路或双重实现"的升级条件，才停下来报告。委派上限、工具拒绝、异步回执不解除，都不是升级条件或停止理由。

施工方式：按依赖关系组织，允许并行/串行自由组合，不强制规定死板的步骤顺序。能合并的改动合并到同一次构建。但任何模块的“验收指标”必须真实跑通，不能用接口存在或局部测试替代。源码完成、构建完成、安装完成、运行验证完成，四者分开报告，不伪装完成。构建必须等终态，不把"仍在跑"当完成。


一、系统定位与唯一链路

NT 骨架 + MMRS 外挂 + LATTICE 自研数量/层价子集 + SIM 只读归因。

唯一链路：
RuntimeUniverse → admission → NT DataClient → NT Cache（L2/Mark/Index/Trade）→ 策略 on_quote/on_trade → 桥（类型转换+原生调用）→ MMRS（GLFT 中轴、AdaptiveSpread、VPIN、RiskLimits、MultiUnderlyingManager、CorrelationMatrix+PortfolioRiskCalculator）+ LATTICE 自研引擎（Target Inventory、Fair Value、数量倾斜）→ NT OrderFactory.limit(post_only=true) → NT RiskEngine → ExecutionClient → Binance → NT Position/Portfolio → SIM（只读归因）→ 驱动 MMRS 校准器 → Redis（NT CacheConfig）→ reconciliation。

不允许旁路、第二套账本、第二个状态机、第二套判定、双重实现。

分工写死：
NT：行情、账户、订单、成交、净仓位、敞口事实、杠杆、执行、对账、停止、Redis 持久化。
MMRS：GLFT 中轴、AdaptiveSpread（OBI/OFI→δ_bid/δ_ask）、VPIN、RiskLimits、MultiUnderlyingManager、CorrelationMatrix + PortfolioRiskCalculator、参数校准器（κ、γ）。
LATTICE 自研：Target Inventory (q*) 计算、Fair Value、maker_inventory（弱侧加量）、maker_ladder、layer_prices、敞口预算分配器。
桥：只做类型转换、原生调用、开关配置。不写风险公式、不写状态机、不写清理逻辑、不写时间比较、不写门控映射。

标的集合（20 个）：SPYUSDT、QQQUSDT、IWMUSDT、AAPLUSDT、MSFTUSDT、NVDAUSDT、AMZNUSDT、GOOGLUSDT、METAUSDT、TSLAUSDT、JPMUSDT、HK0700USDT、SAMSUNGUSDT、EWJUSDT、SONYUSDT、STXXUSDT、ASMLUSDT、TSMUSDT、XAUUSDT、CLUSDT。

Python 层执行客户端配置类名是 BinanceExecClientConfig，Rust 结构体是 BinanceExecutionClientConfig，不要混用。


二、核心信号计算与 Target Inventory 框架

2.1 特征提取
- OBI（5-20s 窗口），计算滚动原始 Z-Score（不设硬性截断）。
- OFI（5-20s 窗口），计算滚动原始 Z-Score（不设硬性截断）。
- 短时溢价：premium = EMA(LastPrice - IndexPrice, 快速衰减周期)。
- 流动性门槛：实时监测盘口前 5 档深度，若深度枯竭，启用防御性 spread。

2.2 目标库存 q*（Target Inventory）
公式：q* = q_max × clip(β1 × Z_OBI + β2 × Z_OFI, -0.3, 0.3)
- 使用 clip 限制目标库存的绝对值，而不是限制 Z-Score 本身。
- 初始权重 β1 = β2 = 0.5。
- q_max 为该标的 capital_allocation 对应的名义数量。

2.3 有效库存
q_eff = q_current - q*

2.4 公平价与中轴
FairValue = MarkPrice + (α1 × Z_OBI) + (α2 × Z_OFI) + (α3 × premium)
- α1, α2 极小（建议 1e-4 量级）。
r = FairValue - (q_eff × γ_t × σ_t² × τ) + funding_bias
- γ_t：基础值 0.5。由 MMRS 校准器动态提供（见模块 E）。
- σ_t：5-15 分钟 EWMA 或 Parkinson 波动率。
- τ：库存半衰期，默认 5 分钟。
- funding_bias：≤ 1.5 bp。

2.5 动态 Half-Spread（手续费防线）
HS = base_spread + c1 × σ_t + c2 × |q_eff| + c3 × VPIN + min_spread_floor
- 单边手续费 2 bps，min_spread_floor 必须 ≥ 2.5 bps，base_spread 初始 3.0 bps。
- 若 HS < 2.5 bps，强制拉宽到 2.5 bps。

2.6 VPIN 三级阶梯（实时毒性熔断）
- T1 轻度：两侧 vpin_scale ∈ (0.5, 1) 线性下降，不撤单不改价。
- T2 中度：vpin_scale 继续降 + δ_bid/δ_ask 对称 × (1 + vpin_widen)。
- T3 极端：暂停强侧挂单（不撤弱侧）；持续恶化再两侧全撤。
（VPIN 作为实时指标，直接驱动 spread 扩宽和撤单，不依赖 SIM 的 Markout 计算）。


三、数量倾斜规则

3.1 一致性判断（必须显著）
当且仅当 Z_OBI 或 Z_OFI 的绝对值 > 1.0，且预测方向与减仓方向一致时，consistency > 0。否则 consistency = 0。
（注：这里使用未截断的原始 Z-Score）。

3.2 基础预算与倾斜公式
强侧预算 = 基准预算 B
弱侧预算：
  若 consistency > 0（一致）：ask_size = B × (1 + κ × (|q_eff| / q_max))，bid_size = B × max(min_ratio, 1 - κ × (|q_eff| / q_max))
  若 consistency = 0（冲突或中性）：ask_size = bid_size = B（取消倾斜）

3.3 硬库存拦截
若 |q_current| > q_hard（建议 60%-70% 名义上限）：
强侧 size = 0，弱侧 size 转入纯 reduce-only 模式。

3.4 双门槛校验
所有 size 经 step_size 向下取整后，必须满足 min_notional 和 min_quantity。不满足则打印详细中间量并报错。


四、时间契约分离

三个时间轴各自独立单调性检查，不共享 last_market_ms：
1. 报价决策时间：策略 on_quote 触发时，使用 NT clock。
2. 成交事件时间：TradeTick 的 ts_event。
3. σ 采样 bucket 时间：每秒 bucket 第一条真实 QuoteTick 事件时间。
验收：真实 Trade 回调 backward market timestamp 错误归零；on_trade failed = 0；on_quote failed = 0。


五、Reconciliation 覆盖证明

四条件全满足才准入：
1. 20 标的逐个出现在 queried_instruments 中。
2. 每个标的 report 完整。
3. coverage_complete = true。
4. reports_complete = true。
状态字段 TRADING 不作为准入完成证据。


六、残留终态可信判定（路径 B）

已知残留：54、55。
- 原生 RedisCacheDatabase 读原始事件，落盘 payload、逐事件 hash、JSON envelope。
- 删除前二次读取验证与归档 hash 一致。
- 仅 delete_order 删除精确 54/55，未 FLUSHDB。
- 独立新连接读回，两单事件数 0。
- 55 标记 UNPROVEN_ACCEPTED_INFLIGHT_PROTECTIVE_PRESERVATION。


七、L2 Snapshot Readiness 与重复订阅修复

L2 prepare 必须等初始 L2 snapshot 成功。Prepared 状态在 snapshot 成功前不得视为可报价。
- 策略注册回调再次订阅 L2 时，Binance 原 adapter 在已有相同深度 L2 订阅时复用原 owner，不替换 snapshot buffer。
- 冲突深度明确报错。
- 不删除策略 L2 订阅注册。
验收：Fenced 失败记录归零或明确记录原因。


八、数量链路四层 + 风控三层 + 杠杆

8.1 数量链路四层
第一层基准 → 第二层弱侧加量 → 第三层组合缩减（u > 0.8 线性缩）→ 第四层临界 reduce-only（拆两个能力："准入关闭+撤单"、"减仓执行"）。

8.2 风控三层
1. 单笔下注门槛：min_notional / min_quantity / step_size。
2. 单标的上限：capital_allocation。u ≤ 0.8 不缩减；u > 0.8 线性缩减；临界触发 reduce-only。
3. 组合上限：MMRS 相关性风险。阈值 = NT equity × 0.05。

8.3 杠杆（固定 10x）
启动 20 标的 10x。热增新标的不假装自动覆盖。杠杆不放大 gross 上限。


九、Redis / SIM / Sink 与校准回环

Redis：NT 原生 CacheConfig + load_cache + ExecutionEngineConfig purge。
SIM：接受真实 fill 产出 markout 等指标。
Sink：ROLLING_RECENT，512 MiB × 3 份。补 enqueue_diagnostic 接口。
**回环通道**：SIM 统计出的近期 Markout 显著为负时，将归因结果喂给 MMRS 校准器，由校准器自动下调 κ 的基准值并放缩 γ_t，实现“毒性熔断”的平滑适应。


十、施工模块与依赖关系（自由串并行，不强制固定顺序）

模块 A：基础边界与时间契约
- CLI 装配、wrapper owner 比较、q 显式 account、min_quantity 拒绝、时间契约分离。
- 验收：CLI 独立启动；backward timestamp 归零；on_trade/on_quote failed = 0。

模块 B：RuntimeUniverse 持久化与全量就绪
- 保留原 Rust owner，解除 20 标的约束。
- 修复未就绪标的：解决 5 个 Recovery 和 JPMUSDT 行情为 0 的问题。
- 修复 Redis 报错：查清 PTBUSDT 进入持久化的原因，做容错处理。禁止 FLUSHDB。
- 验收：restore_status=PRESENT；20 成员全部准备成功且逐标的 Quote 计数 > 0；热增删闭环。

模块 C：L2 Readiness、Reconciliation 与杠杆同步
- L2 prepare 等 snapshot 成功；重复订阅修复实际运行。
- Reconciliation 四条件全满足才准入。
- 残留路径 B 验收收敛。
- 验收：snapshot 链；receipt 四字段；逐标的杠杆读回一致。

模块 D：核心信号计算与 Target Inventory
- 实现原始 Z-Score 计算，Fair Value，Target Inventory (q*)。
- 实现带 min_spread_floor = 2.5 bps 的 half_spread。
- 实现基于原始 Z-Score 的一致性判断，与硬库存撤强侧。
- 验收：q* 平滑；q_eff 驱动中轴单调；HS ≥ 2.5 bps；冲突时倾斜归零；q_hard 强侧=0。

模块 E：成交转发、SIM 归因与 MMRS 校准回环
- OrderAccepted/OrderFilled 完整转发到 MMRS 校准器和 SIM。
- 实现 SIM 产生真实 Markout 后的统计，并回喂 MMRS 校准器（TTL、样本量门禁生效后更新 κ 和 γ）。
- sink 补 enqueue_diagnostic。
- 验收：真实 fill 计数 > 0；SIM markout 正常输出；MMRS 校准器根据 Markout 更新参数的真实运行证据。

模块 F：旧 app 迁移删除
- 迁移控制工具、bounded sink、references。删除不相关旧代码。

模块 G：冻结、构建与全量回归
- 提交 patch，记录 hash，冻结后改源重计数。
- 构建次数分开记；完整回归（不跳过）。

模块 H：原 namespace 恢复与 Sandbox
- 恢复原 Redis，启动 20 标的持续做市。预算：gross 2.0, net 1.0, dollar delta 1.5。
- 验收：PID/session/socket；运行时长；订单/成交/SIM fill 数；κ fit 状态；杠杆 10x 逐标的读回；managed stop 终态；Cache 终态。


十一、约束（违反即打回）

1. 原生优先，先查再写。
2. 桥只做接线：调用原生、类型转换、开关配置。不写公式、状态机、时间比较。
3. 唯一权威路径：NT 管状态，MMRS 管公式与校准，SIM 管事后归因。
4. 严禁双重实现。熔断由 VPIN 实时处理，参数调整由 SIM+MMRS 校准器回环处理。
5. 价格和数量倾斜统一消费 q_eff。
6. min_notional 生命线：双门槛校验，min_quantity 缺失拒绝。
7. 价格倾斜 = 中轴偏移；价差调整 = AdaptiveSpread 扩宽；数量倾斜 = 弱侧加量。
8. 手续费红线：min_spread_floor ≥ 2.5 bps。
9. 杠杆固定 10x。
10. Redis 原生 CacheConfig，有 Redis 用 run()。
11. 构建按依赖合并，冻结后改源重计数。
12. 证据区分源码/构建/安装/运行验证，不伪装。
13. RuntimeUniverse 不塞杠杆、不塞 reduce-only 触发。
14. 局部测试通过不替代全量回归。


十二、Agent 自行决定事项（必须写入方案文档并报告依据）

1. Z-Score 的计算窗口长度。
2. α1, α2 的具体极小量级。
3. κ（Size 倾斜放大系数）的初始值。
4. q_hard 具体阈值。
5. 各标的 VPIN 的 T1/T2/T3 阈值标定。
6. 构建失败处理流程。
7. 磁盘清理执行顺序。


十三、最终报告要求

施工各模块结果、磁盘释放量、构建次数与产物 hash、完整回归 PASS/FAIL、reconciliation receipt 四字段 + queried 清单、残留处置证据与 hash、L2 修复真实运行证据、Sandbox 启动结果（PID/session、订单/成交/SIM fill、κ、杠杆读回、managed stop、Cache 终态）、已知限制、Production 仍 DEFERRED。


十四、收尾与策略思路评审（跑完所有模块并拿到数据后再执行）

如果所有模块已全部跑通，允许你提出关于报价和数量的更好思路。但必须遵循以下规则：
1. 不准直接改动当前的主干代码，只写一份《策略优化评审报告》。
2. 不准引入难以解释的黑盒模型。
3. 必须完全兼容现有的 Target Inventory q* 框架和 2 bps 手续费防线。
4. 需要回答：现有的线性 Size 倾斜和 Z-Score 截断是否过于僵硬？现有依赖 σ 和 VPIN 的 spread 保护是否足够灵敏？有无基于盘口深度或成交概率的动态优化空间？
5. 报告中必须明确标注：“以上为思路建议，未经批准，未改动主干源码。”