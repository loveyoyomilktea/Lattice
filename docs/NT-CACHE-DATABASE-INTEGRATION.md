# NT CacheDatabase canonical 接线

evidence_class=HISTORICAL_ONLY
source_revision=not_recorded_in_original_document
worktree_revision=331d9357f305372c9fddc3909146620a58c72eba
runtime_verified=false
superseded_by=docs/CURRENT-PROJECT-STATUS-20261008.md

状态：SOURCE_WIRED / RUNTIME_NOT_VERIFIED / TESTNET_NOT_RUN。
本文件为实施记录，不是 Testnet 验证 receipt。

## 范围与改动

修改 app/lattice_live.py 和 config/schema.json。保留已有工作树和 vendor 修改；未改私有 config/testnet.json、凭证或旧 lifecycle 字段，未安装/启动数据库，未新增 runner 或进程。

- cache_database_parameters(runtime) 验证 runtime.cache_database 精确字段集合：host、port、username、password、ssl、connection_timeout、response_timeout；连接目标无默认值。port/timeout 为 1..65535 整数（排除 bool），host 不允许空白，username/password 显式 null 或非空字符串。
- load_config 验证已声明的持久化参数；trading_enabled=true 时要求参数存在。schema 同样通过条件 required 要求 cache_database。
- run_order_lifecycle 在 native imports、signed metadata 请求之前检查参数。
- 同一 canonical 订单 LiveNode 注册 NT RedisCacheConfig factory，number_of_retries=0；连接失败交给 NT 传播，未添加重试 owner。
- CacheConfig 显式 use_trader_prefix=true、use_instance_id=false、flush_on_start=false、persist_account_events=true、save_market_data=false。
- builder 显式 with_load_state(true)、with_save_state(true)，native LiveExecutionEngineConfig 使用 load_cache=true、snapshot_orders=true、snapshot_positions=true、reconciliation=true。
- 不把“数据库注册”“Cache 加载”认定为远端账户对账完成。尚未增加可证明的远端恢复完成 gate。

## Native 来源与执行次序

NT 源码 HEAD 9a34c92e8db532a0f463a76c0d65580ea8a4881a；vendor 有未提交改动。加载 .venv-nt-wheel 的接口 introspection 确认 RedisCacheConfig、CacheConfig 所用关键字、LiveExecutionEngineConfig snapshot/load/reconciliation 参数和 builder state/database 方法存在。

源码 LiveNode::prepare_cache 先 install_cache_database，再 load_cache；factory.create/load_cache 的错误传播。此源码核对不证明当前 wheel 实际运行恢复成功。

## 提交前检查（不作验收证据）

- .venv-nt-wheel/bin/python -m py_compile app/lattice_live.py：exit 0。
- schema JSON 解析：OK。
- native cache 和 snapshot 参数 signature 核对：true。
- git diff --check：exit 0。
- 未运行 pytest、mock、sandbox、backtest 或本地生命周期；用户 Testnet-only 验证规则优先于技能中的 Local RED/GREEN 指引。

## 未完成依赖

- 当前机器未发现 redis-server 可执行文件，6379 无监听；未据此推断不存在其他远端 Redis。
- 权威 config/testnet.json 缺 runtime.cache_database。不得猜目标、账户/TLS/超时参数、补 localhost 默认值或读取外部凭证。
- 当前订单 runner 仍依赖旧 order_lifecycle，现有配置缺该结构；不制造临时配置绕过。
- 实际 Testnet save/load/restart recovery 和远端 reconciliation 完成/coverage 证据尚未产出。
- 当前固定 trader ID 尚未证明 Testnet/Production 持久化 namespace 隔离；Production 上线前必须保证独立后端/命名空间和同代码参数化。

结论：完成 source caller 接线与声明式连接 contract；完整恢复门禁和 Testnet 验收未完成。第一部分保持 IN_PROGRESS，不升级 PASS、不启动短时旧 runner、不进入第三/第四部分。需要提供已选定的 Redis 服务连接参数；秘密只在服务端权威配置中填写，不在聊天中传送。
