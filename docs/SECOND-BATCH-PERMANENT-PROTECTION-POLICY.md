# 第二批前置：永久保护政策决策表

状态：决策清单已交付；缺失政策值待用户拍板。不是Production安全验收，不修改运行配置。

|字段|单位/作用域|已有值|批准状态|触发动作与owner|
|---|---|---|---|---|
|portfolio_risk.max_gross_exposure_multiplier|equity倍数，全组合gross包含pending|2.0|既有配置保留，风险由equity计算；不由实验金额确定|Rust maker_batch_risk/shared headroom缩量或拒绝|
|max_net_exposure_multiplier|equity倍数，全组合方向net|1.0|既有配置保留|同native admission方向场景约束|
|max_total_delta_multiplier|equity倍数，组合dollar delta|1.5|既有配置保留|native portfolio/admission；不得当杠杆乘数|
|per_symbol_max_position_multiplier|equity倍数，symbol风险|0.15|既有配置保留|Rust per-symbol admission/分配|
|max_notional（系统）|USDT；单单/标的/全组合须明确|未明确独立永久字段；risk={} |待批准字段scope、数值或是否由现有倍率完全覆盖|既有native风险owner；不能把venue maxNotional当系统政策|
|CircuitBreaker|亏损/回撤/维护率/错误次数等各指标单位、窗口、恢复规则须明确|risk={}，无获批值可推断|待批准具体trigger、阈值、持续时间、重置权限|独立trigger；动作canonical owner，禁止另cleanup实现|
|max_leverage|无量纲，账户政策及逐symbolvenue设置核验|用户确认初始10x；独立永久最大杠杆字段尚未明确|10x是启动目标，不自动当永久允许上限；待拍板上限及违反处理|NT native leverage facts→admission阻断，不扩风险预算|
|quote.max_spread_bps/min_spread_bps|bps，报价保护|由quote配置；caller还检查min>=5 literal|既有值保留；5bps额外固定政策待归属|quote_contract/LiveGlftQuote/LiveSignalState；不顺手删除|
|180/360|实验金额背景|代码额外限制已0d353de移除|不是永久政策，禁止重新加入|真实equity×配置倍率，不固定账户资金|

## 用户拍板所需信息

1. 系统max_notional是否独立需要；若需要，请分别确定单单/标的/账户作用域及数值/倍率。不要重复已有gross owner。
2. 熔断指标、单位、阈值、窗口、恢复/解锁权限；维护率依赖真实account owner，缺事实failclosed。
3. 永久最大杠杆是否就是10x或其他上限；10x启动设置不改变gross/net政策。
4. 5bps固定下限是否正式政策及配置归属，不从源码默认推断用户批准。

本地default-off Stage0–5接线可推进。任何缺失政策或真实facts使Production门禁保持关闭；禁止单纯改native_caller_available标志。政策数值不由agent决定。本表与已有配置一致性由tests/test_second_batch_policy_inventory.py核验，测试只证明source/config，非远端风险。
