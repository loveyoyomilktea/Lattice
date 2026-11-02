# Redis 服务器安装与 NT Cache 接入结果

evidence_class=HISTORICAL_ONLY
source_revision=not_recorded_in_original_document
worktree_revision=331d9357f305372c9fddc3909146620a58c72eba
runtime_verified=false
superseded_by=docs/CURRENT-PROJECT-STATUS-20261008.md

状态：REDIS_CONFIGURED / NT_SOURCE_WIRED / NT_RUNTIME_RECOVERY_BLOCKED。

服务器实测 Ubuntu 24.04.2 LTS、PID1 systemd、root。apt 安装 redis-server 7.0.15；redis-server.service active/enabled。redis.service 是发行版别名。

/etc/redis/redis.conf 已设置 bind 127.0.0.1、32 位随机字母数字密码、maxmemory 256mb、maxmemory-policy allkeys-lru、daemonize yes。systemd ExecStart 使用 --daemonize no 覆盖文件项以正确监督前台服务。额外开启 appendonly yes / appendfsync everysec 提供磁盘持久化。

秘密仅存服务器文件：/etc/redis/redis.conf（640）、项目 .env（600）、权威 config/testnet.json（600）；.env 与私有配置被 Git 忽略。用户名显式 null，使用 Redis 默认账户密码；连接 127.0.0.1:6379，SSL false，连接/响应超时均 5 秒。未配置 Redis MessageBus。未改 Production 凭证或配置。

验证实际读回：
- 认证 PING=PONG；未认证访问 NOAUTH。
- bind=127.0.0.1；ss 仅显示 IPv4 回环监听 6379。
- maxmemory=268435456；maxmemory-policy=allkeys-lru。
- appendonly=yes，appendfsync=everysec，aof_last_write_status=ok。
- 重启 Redis 后再次检查同样通过；service active/enabled。
- 32 位密码在受限文件一致，未输出密码或使用 redis-cli -a 命令行参数；验证以 REDISCLI_AUTH 子进程环境传递。

NT 当前加载 rc4 原生 LiveNode builder API，使用 RedisCacheConfig + with_cache_database_factory；不是用户示例中的 TradingNodeConfig/DatabaseConfig API。现有 canonical order caller 已改用 node.run()；原有 shutdown 前 per-symbol Cache 查询/cleanup coordination 移至 NT Clock timer，finally 保留 node.dispose。没有新 runner、第二进程或 Redis MessageBus。

静态检查：py_compile、git diff --check exit 0；这些不证明 NT lifecycle。

真实 canonical 启动命令：.venv-nt-wheel/bin/python app/lattice_live.py --run-order-lifecycle --config config/testnet.json。
实际结果 exit 1，ValueError: order_lifecycle must be explicit when trading_enabled=true。失败在 load_config、LiveNode 初始化和网络请求之前。因此 NT Redis Database 初始化及 NT 重启恢复订单/仓位均 NOT_RUN，不能宣称 PASS。没有填充临时 legacy lifecycle 或构造假订单/仓位规避门禁。

本任务安装、安全配置和 source wiring 完成；第四部分 NT 实际初始化/恢复验收仍依赖权威方案的配置与 canonical market-making lifecycle 改造。allkeys-lru 按用户要求保留，但达到内存上限会淘汰 Cache 数据；256 MiB 下无丢失的订单/仓位恢复尚无证据。
