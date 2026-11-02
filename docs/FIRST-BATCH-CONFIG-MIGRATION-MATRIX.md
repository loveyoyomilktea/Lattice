# 第一批配置分层：字段—caller—native producer—验证矩阵

状态：PARTIAL；批准八项拍板和三项契约，实施范围仅第一批。无Stage0–5推进，无新增vendor/wire授权。

|字段/组|分类|caller→owner|producer与处理|验收|
|---|---|---|---|---|
|portfolio_risk四倍率|硬政策|app portfolio_risk_contract→Rust live_portfolio/maker_batch_risk|现有config值保留；真实equity计算gross/net/delta/per-symbol|native和loaded倍率测试|
|allocation_strategy/correlation_threshold/hedge_calculator_enabled|政策|portfolio_risk→MMRS manager/Rust portfolio|保留；动态returns不等于动态threshold|契约校验/owner测试|
|order.base_qty_per_symbol|库存归一化基线|base_quantity_contract→LiveGlftQuote|保留分母；旧执行量consumer后批迁移，不删字段|量纲/数量分离测试；后批未完成|
|quote.gamma/kappa及per_symbol/provenance|未校准启动基线|quote_calibration→LiveGlftQuote/MMRS GLFT|保留provenance；缺runtime更新/quality推广owner|启动基线可用；动态更新BLOCKED|
|quote horizon/terminal_penalty/model/dynamic_gamma|稳定模型政策|quote_contract→GLFTConfig|保留；未批准动态producer；dynamic_gamma保持false|已有配置验证|
|quote sampling_contract/unit_contract|版本化单位契约|quote_contract→LiveGlftQuote|保留非事实常量；V1不替换|native单位测试|
|quote min/max_spread|保护/稳定边界|quote_contract→LiveGlftQuote/LiveSignalState.apply|保留；5bps额外literal政策仍需确定不可随意删|缺硬边界政策决定|
|signals.ofi_window_ms|动态参数待迁移|LiveSignalState→OrderFlowAnalyzer|消费者已存在，动态窗口producer缺失，不删配置|BLOCKED_PRODUCER|
|signals.vpin_bucket_volume/vpin_num_buckets|动态参数待迁移|LiveSignalState→VPINConfig|动态producer缺失，不删配置|BLOCKED_PRODUCER|
|signals.vpin_toxicity_threshold|动态参数待迁移|VPINConfig|动态thresholdproducer缺失，不声称pause已接通|BLOCKED_PRODUCER|
|signals.midpoint_bps_per_signal/vpin_bps_per_unit|权重待动态化|LiveSignalState impact/apply|缺估计/校准producer，不新增公式|BLOCKED_PRODUCER|
|signals.max_midpoint_skew_bps/max_vpin_widening_bps|上界政策|LiveSignalState apply|输出动态不意味着保护上界动态；保留直到政策明确|政策归属待明确|
|sigma|运行事实|NT行情→LiveGlftQuote observation|已有native事实，不写配置|native/loaded观察测试|
|inventory/pending|权威运行事实|NT Cache/Portfolio→portfolio_cache_row→native admission|账户外部范围另验；不得静态固定|已有snapshot测试，完整融资后批|
|mid/venue规则|运行事实|NT Quote/Instrument/native loader→quote/venue admission|保持native权威|已有caller测试|
|实际执行量/预算分配|运行决策|native headroom/inventory/ladder|非配置入金量；后批真实接线验收|本地能力不升级Production|
|180/360实验常量|错误额外限制|production financing/helper|本轮移除固定裁剪；不搬为固定equity配置，保留融资failclosed|RED→GREEN；source/loaded待父验证|
|max_notional/CircuitBreaker/max_leverage|永久保护政策缺项|canonical owner待指定|数值scope不得由180/360推断，不新增空字段假装完成|BLOCKED_POLICY|
|A|稳定基线/更新缺项|当前GLFT未独立配置A|不能把kappa当A；owner/wire需清单申请|BLOCKED_CONTRACT|

## 按需wire缺失清单（未申请构建，未扩大）
1. 信号动态采样/桶/threshold/权重：需要明确业务估计器、输入窗口/质量/单位/输出及cold-start；现有MMRS消费者不是producer。须先确定native是否已有可复用owner，再申请adapter/PyO3范围，不能无数据硬造公式。
2. runtime γ/κ/A：需要native effective-state版本、quality/sample gates、canonical更新/审计/回退语义；当前仅启动快照。与后批SIM校准对接，第一批不得冒充完成。
3. 永久max_notional/熔断/最大杠杆政策：需具体数值作用域和owner；属于政策确认，不用实验资金默认。
4. live融资facts：缺fresh全账户IM/orders/reservation关联与incremental IM bound。仍保持当前blocked，不接暂停遗留producer、不擅扩vendor。

迁移顺序：发现每个consumer→确认真实producer/政策→RED→迁移caller→GREEN及loaded→逐项删旧字段→全量回归→独立提交。现阶段上述缺项使整体“配置分层收尾完成”不能PASS；保留配置不是半迁移，先删除才是。
