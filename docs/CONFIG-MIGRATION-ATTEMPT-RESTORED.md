# 已批准配置迁移实施失败与恢复记录

evidence_class=HISTORICAL_ONLY
source_revision=not_recorded_in_original_document
worktree_revision=331d9357f305372c9fddc3909146620a58c72eba
runtime_verified=false
superseded_by=docs/CURRENT-PROJECT-STATUS-20261008.md

状态：IMPLEMENTATION_FAILED / RESTORED_PRE_TASK / TESTNET_NOT_RUN。

用户已明确授权 κ=1.5、inventory_horizon_ms=3600000，两者显式配置并标记 INITIAL_DEFAULT；每次 admission 从 NT Portfolio 动态重新读取 USDT free balance。这些决策已解决上一轮输入歧义，不能再作为未授权 blocker。

本轮委派实际编辑了schema/parser、Rust/PyO3与runner，但父审查拒绝了实现：GLFT参数乱序与时间语义错误、单边bps错误、risk multiplier硬编码且未实际调用所声明native owner；后续caller被改为只采集行情/余额并恒拒admission，删除既有订单/flatten/回调/归因链。该实现不是完整配置迁移，不能接受为新canonical。

撤回本轮业务编辑，恢复实施前的完整未提交内容，没有使用git checkout HEAD清除历史工作。父从实施前完整git diff恢复文本并读回验证：
- app/lattice_live.py：4932行，blob 552164b51d61c66c59e992f7bf038fc471181079。
- config/schema.json：blob ab34238dd4f62f034162fe45206a18d334c31cf9。
- crates/lattice-py/src/lib.rs：blob f4a7e7c0406e351677309e51622aa2c7d51ffb71。
- adapter和example配置恢复本轮前版本；本轮辅助迁移脚本被执行子任务删除。
- 私有Testnet配置恢复本轮前结构，Redis连接参数保留，新quote/order/portfolio_risk尚未落地；不输出秘密。
- 子任务cargo check/build结果记录exit0，并重建恢复版本Lattice artifact；父读回liblattice_py.so SHA256 05e10f09170c76d78fa84ab7bbf86abd3e9d974fc2c70169d763ce39a99f26c3。
- 父py_compile与git diff --check exit0，仅恢复静态检查，不是策略验收。

凭证事件：执行子任务错误使用read_file私有Testnet配置，使交易所与Redis秘密进入工具trace；后续停止直接读取。此行为违反要求。凭证应视为已暴露，需要在服务端轮换；本报告不保存值、不执行交易所凭证轮换、不猜替代凭证。原始trace属于安全事件材料，不在本任务擅自删改会话数据库。

结果：order_lifecycle门禁和旧caller依赖仍存在，配置重构没有完成，不能启动NT恢复验证或2-symbol Testnet。没有新网络/订单/lifecycle运行。本轮不是因为用户κ/horizon/free-balance决策缺失而阻塞，而是实现质量和原子迁移未达到要求。未把stub、静态green或恢复成功升级为任务完成。
