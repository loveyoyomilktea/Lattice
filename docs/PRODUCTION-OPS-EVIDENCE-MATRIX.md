# Production operations evidence matrix

状态：`NOT_READY`

范围：仅本地文件、纯函数合同和 receipt 检查；本盘点未访问网络、Binance、Testnet、生产账户，也未修改 REST governor/cleanup。

| 控制 | 本地证据 | 本地结论 | 外部/运行时缺口 |
|---|---|---|---|
| 隔离 | `validate_account_isolation` + `evidence/LOCAL-ACCOUNT-API-IP-ISOLATION-latest.json` | `PASS_LOCAL`：账户命名空间、凭据路径、venue URL 要求显式且互异；凭据值不读取 | `BLOCKED_NOT_DEPLOYED`：本机仅发现 ACCOUNT-A Testnet 配置；无生产账户目录、无生产 deployment/current、无运行中 Lattice/Nautilus 服务 |
| Least privilege | `validate_least_privilege_contract` + 新增回归测试 | `PASS_LOCAL_CONTRACT`：权限声明非空、无 transfer/withdraw、提现显式禁用 | `BLOCKED`：交易所 key 权限页面/API 实际权限、组织 IAM 和 secret mount 尚未外部核验 |
| Kill switch | `validate_runtime_config` + `tests/test_production_guard.py` | `PASS_LOCAL`：必须是普通文件、内容精确为 `CLEAR`；缺失/软链 fail-closed | `BLOCKED_NOT_DEPLOYED`：生产 kill-switch 文件和生产服务不存在，未触发任何服务 |
| Watchdog | `validate_watchdog_contract` + `tests/test_local_watchdog_contract.py` | `PASS_LOCAL_RECEIPT_CONTRACT`：过期 heartbeat、未来时间、非安全 receipt 告警 | `BLOCKED_NOT_DEPLOYED`：无运行中 Lattice/Nautilus 服务和 remote supervisor；systemd 模板仅为 disabled Testnet 模板 |
| Metrics | `validate_metrics_contract` + `LOCAL-SUPERVISED-PAPER-METRICS-latest.json` | `PASS_LOCAL_RECEIPT_ONLY`：受控 Paper/restart 指标、零失败、零订单、未连接 venue | `BLOCKED_NOT_DEPLOYED`：无生产服务、生产 callback/order latency、长期 RSS、告警阈值和 dashboard 未验证 |
| Rollback | `validate_rollback_contract` + `LOCAL-RELEASE-ROLLBACK-PRECONDITION-latest.json` | `PASS_LOCAL_PRECONDITION`：当前/上一 release 必须存在且不同，receipt 必须为普通文件并含显式 marker | `BLOCKED_NOT_DEPLOYED`：`/opt/trading-prod/current` 和生产 venv 不存在，无法执行部署切换/回滚演练 |
| Release artifact | `validate_release_artifact_contract` + 新增回归测试 + `evidence/LOCAL-RELEASE-BASELINE-MANIFEST-2026-09-18.json` | `PASS_LOCAL_CONTRACT`：revision、SHA-256、`Cargo.lock`、普通 artifact、clean worktree、无内嵌凭据；baseline 已提交并推送 GitHub | `BLOCKED_NOT_DEPLOYED`：当前生产 deployment/current 和生产 venv 不存在，主机加载、签名/供应链验证和原子切换未验证 |

## 运行边界与当前阻塞

- 目标状态保持 `NOT_READY`；本地合同通过不等于生产授权。
- 本次环境的 `/usr/bin/python3` 没有安装 `pytest`，因此目标 pytest 命令实际返回 `No module named pytest`（`BLOCKED_TEST_DEPENDENCY`），未伪造测试通过结果。
- 可继续执行的本地验证仅限无依赖的源码编译/合同 smoke test；任何真实 venue、远程主机、IAM、告警、部署或 rollback rehearsal 都保留 `BLOCKED`。
- `evidence/LOCAL-PRODUCTION-OPS-INVENTORY-latest.json` 是本盘点的机器可读索引。
