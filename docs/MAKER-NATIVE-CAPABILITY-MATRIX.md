# Native maker capability matrix

Revision audited: 18209f332f2753ae77493272903124a223db8337 plus current approved Stage0 worktree inspection. Existing Testnet evidence is bounded single BUY entry: 9 accepted then canceled in latest correlation-input run, zero fills; this does not prove continuous bid/ask.

| Capability | Native owner/API | Current canonical caller | Loaded/runtime evidence | Decision |
|---|---|---|---|---|
| Submit limit post-only | NT Strategy `submit_order`; Binance Futures execution maps `order.is_post_only()` to Binance GTX | `app/lattice_live.py:3267-3288`, GTC, post_only=true, reduce_only=false | 9 Testnet accepted maker orders, all canceled, no provider rejection | Available for opening order |
| Cancel | NT Strategy `cancel_order` -> native ExecutionClient | existing `_expire_quote_orders`, shutdown cleanup | Existing canonical receipts show accepted->canceled and clean readback | Available; terminal event remains required |
| Modify | NT Strategy `modify_order(client_order_id, quantity, price)`; Binance execution has WS/HTTP modify | No continuous maker caller | Source builds Binance modify request with symbol, side, quantity, price, venue/client ID; no explicit GTX/post-only field in modify builder | Do not assume post-only preservation; continuous path must cancel-ack then submit |
| Opening Hedge Mode side | Binance `determine_position_side(is_hedge_mode, order_side, is_closing)` | Current normal entry uses BUY | Source: opening BUY->LONG, opening SELL->SHORT | Both opening sides can be represented; Testnet proof for SELL still required |
| Closing Hedge Mode side | Same adapter mapping; closing BUY->SHORT, SELL->LONG; `reduceOnly` wire omitted in Hedge Mode | Current flatten passes explicit position_id and reduce_only=true at NT model | Source `reduce_only_param`: hedge mode omits Binance reduceOnly when positionSide exists; current NT ownership must provide position leg | Inventory reduction cannot use ordinary opposite opening order |
| Native order identity | NT Cache + canonical router | `_prepare_order_event`, Cache order identity checks | Existing receipts route accepted/canceled events and clean independent readback | Must retain one slot/order identity per quote |
| Inflight/reconciliation | NT Cache/LiveNode; `orders_open`, positions and independent readback | `_fresh_reconciliation`, terminal readback | Existing receipts show per-symbol triple query and remote zero | Available; continuous mode must freeze unknown state |
| Quote ownership | Current Python `ctx.entry` is one bounded lifecycle order | `BoundedOrderLifecycleStrategy` | No bid/ask slot registry or sustained replacement | Missing; Stage2 required |

Stage0 gate: native submit/cancel/modify and Hedge Mode mapping are source/API available. Post-only modify is not proven, so cancel-confirmed replacement is mandatory. Native capability does not authorize continuous order-enabled launch by itself; Stage1 exposure and Stage3 worst-case batch risk remain prerequisites. No vendor/config/credential changes were made.
