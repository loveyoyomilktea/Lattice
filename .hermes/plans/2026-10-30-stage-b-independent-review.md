# Stage B 独立复核恢复报告（只读）

## 证据边界

本次只读指定日志 `/root/.hermes/cache/delegation/live/deleg_09699e5e/task-0.log` 和当前 diff/对应源码；只写本报告，未修改生产代码，未构建、运行测试或操作交易系统。

**无法逐字恢复原问题 2、3，也无法证实其原编号对应关系。** 指定日志第 79 行仅记录“发现 3 项具体问题”，第 80 行的最终输出在问题 1 内就已被持久化截断为 `…(+99 chars)`；中间工具结果也多为摘要。以下问题 2、3 是沿原日志检查范围对当前源码重新核实的具体发现，不能冒称丢失原文。原审查 NT diff SHA256 为 `6f595942498463b55f55b43313d8a0ca9832f02225a8b43a881ef80eb5549ed2`（日志第 68 行）；本次读取 NT HEAD 为 `3fc1808c70fd091851434ee7145fee7ceef00c33`，当前全量工作区 diff SHA256 为 `fffca964c867ae63f1da8d6e8f76e632b9612cc823a474e505eaf0f4cea2c39c`。两次 diff 不同，且存在并行修改，不构成最终验收。

以下源码路径均相对 `/root/lattice-native-integration/vendor/nautilus-trader/`，行号为本次读取时位置。

## 问题 1：P1 remove → re-add 后执行 retirement fence 无恢复入口

沿用已确认问题，仅保留目录完整性。用户已派其他子代修复，本次未重复修复或开展该项验收。

## 问题 2：P1 producer generation 的生产生命周期未接回，旧 callback 无法因退订/重订而失效

**路径与函数：**

- `crates/adapters/binance/src/futures/producer.rs:42`，`ProducerRegistry::start`；`:78`，`snapshot`；`:99`，`send`；`:199`，`fence`。
- `crates/adapters/binance/src/futures/data.rs:1792` 附近，`DataClient::connect` 仅调用两个 WS client 的 `bind_callback_owner`。diff 删除了 `start_callback_generation`、`fence_callback_generation` 及其业务 prepare/fence 调用链。
- `crates/adapters/binance/src/futures/data.rs:2450`，`unsubscribe_book_deltas`，移除订阅表与 buffer 后异步提交 unsubscribe；`:2503`，`unsubscribe_trades`，仅异步提交 unsubscribe；均未 retire 对应 producer。
- `crates/adapters/binance/src/futures/websocket/streams/client.rs:299`，`bind_callback_owner` 捕获 `owner.snapshot()`；`:693`，`create_connection` 的 raw handler，在 `:726` 捕获这个 owner 并将 frame 入队。

**实际条件和结果：**

当前 futures 生产调用中没有调用 registry 的 `start` 或 `fence`；搜索结果中的这些调用都在测试内。正常 `send` 在 `producer.rs:139` 为未知 instrument 自动创建 `producer_generation: 0`。之后退订、重订不会更新或退休该 generation。因此已捕获的同 instrument owner 与新订阅 owner 仍同为 0，`is_current` / `send` 无法区分两代工作。

具体触发顺序：交易/报价 WS frame 在 raw ingress 已捕获 owner，尚未业务 dispatch；策略退订该 instrument，随后重订；旧 frame 再被派发。由于 registry 未发生 fence/start，旧 frame 的发送仍通过 generation 检查。HTTP/异步工作中只依赖 producer snapshot 的路径也没有得到生产代际失效保证。L2 的 book buffer/epoch 可额外拒绝部分旧 snapshot，不能替代 trade/quote 等全部 callback 的 producer 生命周期。

**与 reconnect 的区别：** `data.rs:986` 的 `Reconnected` 分支递增 `book_epoch` 并重建 snapshot；`producer.rs:66` 的 `is_current` 不再把 book epoch 当 producer generation，这个解耦方向正确。问题是独立 producer generation 在生产中没有实际更新，不能用字段重命名和手动 `start/fence` 的单测代替完整生命周期证据。本项不声称所有 reconnect 必然断流。

**影响：** 旧 producer 检查退化为同代放行，remove/re-add 后拒绝 late callback 的承诺未在生产调用链成立。需要 native transport/subscription owner 驱动生命周期并保留 raw ingress 捕获、现有锁及锁序；本报告不实施修复。

## 问题 3：P2 遗留 `fence_after_unsubscribe` 接受未经 FIFO drain 和来源绑定验证的 ACK

**路径与函数：**

- `crates/adapters/binance/src/futures/producer.rs:177`，`ProducerRegistry::fence_after_unsubscribe`，尤其 `:184–197` 的验证与 fence 调用。
- `crates/adapters/binance/src/futures/websocket/streams/outcome.rs:85` 附近，`SubscriptionReceipt::is_drained`，要求 unsubscribe、Acknowledged、ack_sequence 存在，并且 `consumed_sequence == ack_sequence`。
- `crates/adapters/binance/src/futures/producer.rs:369`，测试 `acknowledged_unsubscribe_fences_only_its_instrument`，`:399` resolve ACK 后直接取得 receipt，`:404` 即成功 fence，没有调用 `consume_ack`。

**实际条件和结果：**

`fence_after_unsubscribe` 只要求 supplied receipt 为 unsubscribe、Acknowledged、带 ACK sequence、streams 非空且每个 stream 的 symbol 匹配。它没有调用 `is_drained()`，没有验证该 receipt 来自当前 registry 所属 WS pool / 当前连接，也没有检查 receipt 覆盖该 instrument 的所有活动 stream。

最小触发条件：当前 instrument generation 有效；某个相同 symbol 的 unsubscribe receipt 已 `resolve(..., Ok(()), sequence)`，但对应 ACK 尚未 FIFO 消费。将这个 receipt 传入 helper，现有条件即通过并执行 `self.fence(generation)`。上述现存测试本身编码了这种接受路径。另一个风险条件是相同 symbol、来自另一 receipt 容器或旧连接的 Acknowledged receipt：helper 同样没有来源/连接绑定检查，不能据此证明当前 callback 已排空。

**影响与优先级边界：** 该 helper 当前只有测试调用，故这是遗留原生 helper 的契约漏洞和测试误证，不把它夸大为当前已触发的生产 retirement 绕过。若将其直接接入问题 2 的修复，会把“收到某个 ACK”错误当作当前 producer 的安全退订依据。当前 diff 已移除 receipt 的 `identity` / memberships 绑定；删除 business membership 本身不应顺带失去必要的 native transport proof。正确来源、连接及完整 stream 覆盖应由 native owner 确认；本报告不要求重新引入业务 membership 闭包。

## 交付结论

报告保留完整三项目录，问题 1 按用户要求交由其他子代处理；问题 2、3 提供了当前可复核的路径、函数、触发条件、影响及适用边界。由于原日志实际已经丢失最终问题 2、3 文本，不能保证以上问题 3 与原始编号 3 同一项。没有获得 native 构建或运行证明，不宣称 Stage B PASS。
