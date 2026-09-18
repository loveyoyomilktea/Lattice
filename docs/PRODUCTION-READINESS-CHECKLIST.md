# Project Lattice production readiness checklist

状态：NOT_READY

本清单是生产门禁，不是当前通过声明。所有条目必须有可复核 receipt。

## 已有阶段证据

- Rust/PyO3 核心边界与 A&S 报价：已完成阶段性验证
- NT rc4 native Data/Execution/LiveNode：已完成 bounded receipt
- maker-only entry / reduce-only flatten：已完成 bounded TESTNET 生命周期
- partial/full/no-fill：已完成 bounded mixed fixture
- market reconnect / startup reconciliation：已完成 bounded fixture
- 本地 Python/Rust 质量门禁：通过

## 必须完成的生产门禁

### 1. Binance API 安全
- [x] 429/418 fail-closed
- [x] Retry-After/retryAfter 解析
- [x] 进程间 cooldown lock
- [x] 手工 quarantine
- [x] 跨进程持久化 request weight governor（本地已验证）
- [x] 共享 ledger 损坏时 fail-closed
- [x] 正常路径不再额外调用旧的重复 request-slot 节流器
- [x] runner-owned cleanup receipt 可阻止 supervisor 无条件重复 cleanup
- [x] endpoint weight 与 Binance 官方限制逐项复核（官方文档 receipt：openOrders symbol=1/no-symbol=40，depth limit=20=2，account=5，positionRisk=5）
- [ ] 并发/故障注入后的 Testnet receipt
- [x] quarantine 后人工授权的低频 recovery preflight（2026-09-18 final bounded receipt）

### 2. 长时稳定性
- [x] 长时 Paper/Shadow soak（local receipt-only）
- [x] restart/supervisor（local receipt-only）
- [x] memory growth / RSS（local receipt-only）
- [x] callback latency distribution（local receipt-only）
- [x] reconnect and reconciliation recovery（local/fixture receipt-only）
- [x] no residual order/position after shutdown（local/Testnet bounded receipts）

### 3. Universe 与组合风控
- [x] 本地 atomic add/drain/remove
- [x] 本地 reconciliation gate
- [x] startup metadata reload（receipt-only）
- [x] runtime hot add/remove control-plane（receipt-only）
- [ ] 30-symbol Testnet universe metadata/precision/liquidity gate（当前结果：528 个 USDT perpetual 中 underlyingType=COIN 512、PREMARKET 14、INDEX 2；无股票/ETF TradFi perpetual）
- [ ] live venue runtime hot add/remove
- [ ] active order/position draining on venue
- [x] 组合 gross/net risk（local/native）
- [x] trading metrics：maker/taker、gross/net exposure、FIFO turnover/duration、refresh/cancel、request weight（local/native）
- [x] stationary GLFT-inspired overlay（local/native，默认关闭，research-only）
- [x] dynamic portfolio risk controller（local/native，permission/admission 已接线；venue/prod 未证明）

### 4. 策略经济性
- [x] A&S-only vs A&S+stationary-GLFT 可识别 Paper/Shadow cohort（local receipt-only；candidate不影响默认）
- [x] maker entry / execution deviation（local attribution contract）
- [x] adverse selection markout（local attribution contract）
- [x] flatten cost（local attribution contract）
- [x] fees（local attribution contract）
- [x] funding（local attribution contract）
- [x] realized net（local attribution contract）
- [x] baseline/candidate identifiable comparison（local cohort contract）
- [x] 默认逻辑不得因负样本被改变
- [ ] 足够 Testnet 分层样本

### 5. 性能容量
- [x] quote callback latency（local receipt-only）
- [ ] order submission latency（Testnet/venue：待验收）
- [x] event-loop stall/backpressure（local receipt-only）
- [x] multi-instrument capacity（local receipt-only）
- [x] Binance request budget（local governor/plan；Testnet receipt待验收）
- [x] Rust/PyO3 hot-path decision based on benchmark（local benchmark）

### 6. 生产运维
- [x] 本地生产配置隔离/kill-switch fail-closed guard
- [x] 本地账户/凭据路径/venue URL 隔离合同（仅本地声明）
- [x] 本地 least-privilege 权限合同（禁止 withdraw/transfer，提现显式禁用）
- [ ] 生产/Testnet/account 完全隔离（外部/IAM/主机 readback：BLOCKED）
- [ ] least-privilege API permissions 实际核验（provider/IAM：BLOCKED）
- [x] 本地 kill switch 文件合同
- [ ] 生产 kill switch 触发、撤单/flatten 与人工复核（外部：BLOCKED）
- [x] 本地 watchdog heartbeat/fail-closed receipt 合同
- [ ] remote watchdog、liveness、alerting（外部：BLOCKED）
- [x] 本地 Paper/restart metrics receipt contract
- [ ] 生产 metrics/dashboard/长期稳定性（外部：BLOCKED）
- [x] 本地 rollback 双 release/显式 receipt 前置条件
- [ ] deployment/rollback rehearsal（外部：BLOCKED）
- [x] 本地 release artifact SHA-256/lockfile/无凭据合同测试
- [x] pinned dependency/config versions 的 committed clean release baseline（commit 4a3fef1，已推送 GitHub）
- [x] committed/auditable release artifact（本地 manifest + commit baseline；生产主机加载和部署验收仍 BLOCKED）

### 7. Canary
- [ ] production read-only canary
- [ ] minimal risk budget
- [ ] restricted universe
- [ ] post-only enforcement
- [ ] explicit reduce-only flatten exception
- [ ] manual approval and rollback receipt

## Release rule

任何一项未完成都不能将状态改为 production PASS。小样本、Paper、Sandbox、TESTNET 和 receipt-only 不能替代生产证据。
