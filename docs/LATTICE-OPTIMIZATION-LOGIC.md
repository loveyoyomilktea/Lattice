# Lattice Optimization Logic

状态：已批准，作为后续开发硬约束。

## 1. 模型分工

- A&S 是默认报价核心，不移除、不与 GLFT 二选一。
- GLFT 不是独立策略；永续合约使用不依赖人为终端 T 的 stationary/GLFT-inspired 库存风险增强层。
- GLFT 默认关闭，未有充分 fee-adjusted、分层证据前保持 `RESEARCH_ONLY`。
- 原始 finite-horizon GLFT 的 terminal penalty 不直接作为永续默认逻辑。

## 2. 报价与信号

```text
microprice + OBI fair-value shift + A&S inventory shift
    -> reservation center

A&S risk/adverse-selection/volatility spread
+ maker fee + flatten/funding/liquidity buffers
    -> spread/admission

stationary GLFT-inspired inventory penalty
    -> optional reservation/risk overlay
```

- microprice/OBI 是当前市场公允价估计，应进入 reservation center，不只是危险时扩宽 spread。
- volatility 主要调 spread。
- inventory 同时调 reservation center、尺寸和暴露。
- OFI、signed trade flow、queue proxy 先 shadow；只有实证改善后才允许影响 reservation/spread/size/permission/admission。
- 系统不做未来方向预测；所有指标服务于扣除费用、逆向选择、flatten/funding 成本后的正期望。

## 3. 组合级“无形手”

实时管理：

- per-symbol net/gross exposure；
- portfolio gross/net exposure；
- pending order exposure；
- volatility-adjusted exposure；
- correlation/sector concentration；
- inventory utilization；
- dynamic risk budget；
- projected post-fill exposure。

硬规则：gross exposure 不能被多空对冲抵消；net exposure 可以被对冲抵消。动态单品种上限必须受流动性、波动率、组合预算、集中度和保证金共同约束。

## 4. 订单语义

- 正常 entry：`post_only=true`、`reduce_only=false`、maker-only；
- 停止/紧急清理：显式 reduce-only taker exception；
- maker entry、adverse selection、entry/flatten execution deviation、maker/flatten fee、funding、flatten cost、realized net 必须独立统计；
- quote refresh/cancel/request weight 必须纳入指标和全局 governor；
- lifecycle owner、远端 reconciliation、无残余订单/仓位是硬门禁。

## 5. 证据晋级规则

按 instrument、horizon、volatility、inventory、direction、reconnect 分层。小样本只能是 observation/calibration receipt，不得改变默认 A&S、GLFT、queue 或库存参数。HL 钱包只作为多品种、被动为主、组合中性、主动清理辅助的行为基准，不复制其参数或把公开 PnL 当作盈利证明。

## 6. 推进顺序

1. stationary GLFT-inspired overlay；
2. 动态组合库存上限、gross/net/pending/correlation 风控；
3. quote permission/admission/sizing 接线；
4. A&S-only vs A&S+stationary-GLFT 可识别 Paper/Shadow cohort；
5. fee/funding/adverse-selection/realized-net 分层验证；
6. Testnet 长周期与 venue drain；
7. 同机 production isolation、deployment、watchdog、read-only canary；
8. 只有所有外部证据通过后才允许极小风险 maker-only production canary。

任何未证明模块保持 `RESEARCH_ONLY`/`SHADOW_ONLY`，生产状态保持 `NOT_READY`。
