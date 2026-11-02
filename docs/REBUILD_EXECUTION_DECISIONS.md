# NETTING重建执行决定（当前施工，不是验收PASS）

最新连续施工指令取代历史等待确认，保留RuntimeUniverse原有热增删/成员epoch/admission，禁止把杠杆或reduce-only策略放入它。固定版本NT6165705c88f85d495c9d254179e6eb7743fedf5a、MMRS16299cf882bfa2dfc0464ad92661677023ab0147、SIM5791c7a7bfd9b0e485e68a55bb7c24d4123d4b7f；原生本地patch待提交及构建，旧产物不代表新能力。

## 风险政策与单位
- 批准初值原生运行时状态：gamma .5、horizon3600000ms、window5000ms、kappa10000，全部APPROVED_PRIOR_UNCALIBRATED_BORROWED。tau/window待运行时估计，不写业务JSON、不假称动态。
- 相关风险量为同一USDT signed notional+年化sigma的原生MMRS结果；准入年度风险量上限选为NT实际equity×inventory_risk_fraction(.05)，即初始10000时500USDT/年化风险量。此为agent获授权选择的保守工程风险上限，不是VaR、预期亏损或校准证明；Runtime equity更新即更新阈值，杠杆不乘预算。
- MMRS原owner补checked矩阵完整性、sample≥2、freshness与Decimal LDLᵀ PSD检查；零pivot要求其残差cross terms为零，非PSD拒绝。缺σ/相关性不默零，非正var仅真实零敞口可作为零风险。
- pending混合成交使用MMRS原owner保守上界：每asset由NT实际净仓与全buy/fullsell pending得到区间，取最大绝对端点，使用绝对协方差和计算风险上界。该上界覆盖全部混合子集但可能保守拒绝，不以只测全买/全卖冒充完整覆盖。桥不写该公式。
- gross/net/delta/单symbol allocation和保证金仍独立准入，不能被相关risk抵消；所有facts来自NT，禁止reservation第二账本。
- 安全回归线决定为0.8C（与缩减起点一致，提供20%迟到fill/价格波动缓冲，不是统计保证）。严格终止要求占用<0.8C。native quantity step向减少风险方向取整；若最小可执行reduce数量不足跨安全线，保持禁止opening并报告尘量，不反向开仓。q0只撤pending，不发reduce-only。
- 独立策略保护入口处理allocation临界/权益硬线/单symbol硬顶/用户明确指令；RuntimeUniverse只提供成员状态。NT原执行owner承担动作生命周期，桥不建cancel→flatten状态机。正常managed stop cancel-only，仓位保留，运行中PENDING。

## 杠杆与热增
- 启动20symbol目标10x，通过实际加载构造器支持的NT futures_leverages原字段；用户的Python BinanceExecClientConfig若当前绑定缺别名，只做原config导出别名，不造第二Config owner。
- 固定值，不保留用户手动set_leverage socket入口。Sandbox原生leverages默认10且热增在原ExecutionClient初始化新instrument leverage，不改RuntimeUniverse。
- Binance热增不依赖修改已连接Config字典。首先查原adapter按需初始化杠杆能力；若没有，在原ExecutionClient已有nativeHTTP owner内补按symbol确保10x及读回，热增admission等该证据，不造REST旁路。bracket拒绝则在同一owner按允许上限降低并显式回执。无法证实值时新成员暂停，不假装自动继承。

## sink及证据
保留bounded_event_sink当前writer内ROLLING_RECENT路径，只处理本会话未引用sealed段；512MiB/3份含active。删泛化跨session清理。SIM只metrics归因，不用其撮合/账本/数据回授决策。
旧失败大日志已无损gzip，完整解压SHA256校验后才移除原文件，视为证据保留，不截断；见runtime/evidence/rebuild/cleanup-cache-journal-compression.json。

## 构建门禁
清理尽量超过10GB，当前仍不足，禁止删NT增量基础。没有达到资源门禁前不启动昂贵native构建，继续不依赖产物的源码/测试/复核。统一提交冻结后构建，NTwheel与Latticerelease分别计实际次数；失败普通错误就地修、重新提交冻结如实加次数。最终安装fresh import及完整回归前不启动订单。
