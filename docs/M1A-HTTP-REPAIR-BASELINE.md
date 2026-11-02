# M1a HTTP 修复基线与验证边界

修复基线 HEAD：2b4341d45acf6da3f728435ca7501a4b4730c1cd。

已完成修复分离提交：
- aa2f271d1fc9d1660e88b67b661b9ff8d9113179：run_order_lifecycle 的持久 quarantine 初始化前门禁，以及定向回归。
- 2b4341d45acf6da3f728435ca7501a4b4730c1cd：方向历史 bootstrap/精确 BarType、后台融资刷新、Cache-only quote admission、dispatch proof/exposure 时序。只记录本地 caller 边界。

未完成内容以父/vendor 两份 stash 保存；两边 `git status --porcelain` 均空后记录基线，再用 `stash apply` 恢复施工；stash 未删除。完整文件/函数分类、stash OID、清理空间、原 wheel hash 见 `runtime/m1a-http-repair-baseline.json`。该 runtime JSON 不含凭证。

原始 diff/untracked 备份：`/root/lattice-recovery-backups/m1a-http-20261020-171041`。

清理仅 `uv cache clean`（2.8GiB）及 Lattice `target/debug`（文件大小合计 2218077879 bytes），可用空间由约2.9GiB升至7.5GiB。保留 canonical target/release、NT canonical target、历史 evidence、原 wheel 和原13项冻结 hash 记录。新增修复必然改变对应源码，原记录保持原样用于历史身份，不会伪称仍匹配。

旧 wheel SHA256：a6ef4913f75074e842931f58eaeab44e94ea4fc78c8094c33d2f11e24b88c83b。本轮不得覆盖该产物。

独立修复策略：
1. signed 凭证检查与 batch 序列化前移至 durable pending/预算扣减前，明确未发送错误不创建 pending；发送已开始或结果不明仍保留 pending。
2. 所有 hashed scope 先取得旧 base transport/budget 非阻塞锁；任何旧 base 或旧 pending（含损坏/不可读）阻断并要求显式离线迁移；guard 跨发送与响应提交保留锁。另用持久 scope binding 阻止 hash A 之后切换 hash B 获取全新预算。允许离线操作人员决策何时迁移，不提供自动清隔离路径。

验证计划：实际 Binance HTTP client + loopback server，覆盖429/418响应落盘锁失败、旧响应提交顺序、恢复reserve及scope阻断；测试使用本地fixture账户值，绝不读取账户配置凭证，不接触venue。native Cache 测试调用真实 PyCache JSON API，账户事件/ingress变化不可信时拒绝。

Production：trading_enabled=false，clearance=NOT_GRANTED，network_requests_permitted=false。历史远端 UNKNOWN 保持 UNKNOWN。所有本地验证不得升级为Production或M1a闭合。
