# 第二批前置：动态信号producer最小能力/接口缺失清单

状态：清单交付；新计算逻辑待批准。无新wire/vendor/生产代码修改。子代理审计因HTTP524超时未交付，父直接复核live_signals.rs:174–303；超时不计证据。

当前owner：MMRS OrderFlowAnalyzer/VPINCalculator/AdaptiveSpreadCalculator；Lattice LiveSignalState组织输入，canonical on_quote/on_trade消费。实际信号是L1 OBI+Trade flow，不是完整L2 OFI。现有new(config)只消费参数，impact/apply计算信号，不生产动态参数。

|所需能力/字段|现有API为何不够|owner/caller与单位/freshness|自动判断|
|---|---|---|---|
|自适应OFI窗口及quality/as_of|OrderFlowAnalyzer以配置window_ms构造，无动态窗口估计器|拟复用MMRS原生估计owner先核验；LiveSignalState消费；ms窗口，Trade.timestamp单位须对齐原caller，event/local时间和max_age显式|新计算+控制，待批准|
|VPIN bucket_volume/num_buckets|VPINConfig配置量与整数桶数；add_trade计算VPIN不计算动态桶政策|volume与trade.size同单位，禁止假定USDT；完成桶样本数、覆盖时间、as_of/age质量契约|新计算+重建状态，待批准|
|toxicity_threshold|现有threshold是consumer参数，无质量门驱动阈值估计|无量纲VPIN阈值，参考窗口/置信度/as_of需要契约|新计算，待批准|
|midpoint_bps_per_signal/vpin_bps_per_unit|现有impact乘配置权重，不是权重校准|bps/无量纲signal或VPIN；采样/置信度/有界更新；canonical consumer|新计算及写入，待批准|
|输入质量/统计只读getter|现有impact已有ready与optional值；更细raw stats若当前consumer确需且native已有才扩|限当前模块已有数据，无新估计、无跨模块/签名改变，明确units/as_of|本轮无必需getter缺失证明，不预防性扩展|

最小producer契约（不是新增实现）：输入行情/Trade原生事件；输出参数值、version/source、units、sample_count/coverage、observed/received时间、quality；cold-start/stale不能奖励风险，旧参数保留至caller迁移通过。动态参数更新会改变估计状态，必须确定warmup/reinitialization语义后批准，不绕过VPIN gate。

影响仅计划中的MMRS采样/估计owner、LiveSignalState和canonical消费者；实现跨模块，按本轮自动规则明确待批准。不新建Python估计器，不把getter叫producer。γ/κ/A校准不在本清单，不扩大SIM或vendor。

现有本地Stage0–5无依赖块可验证，动态信号迁移仍PARTIAL。测试tests/test_signal_producer_gap_contract.py通过真实loaded LiveSignalState确认coldstart failclosed，不证明新producer或Production。
