# Native subscription barrier reference v2

Vendor revision 564f106d01c4663b5221bab33e02e100dc434d81; base aa0d2032f0e36a6f990e92635d229e73558144a0. Parent pin 0ded4e5.

Fixes the missing native Fenced JSON reference consumed by canonical hot-remove. The public reference is emitted only once every trusted unsubscribe callback marker has been consumed and the owner has settled the gate. Retirement validates the exact stored reference, full fenced generation, all pool ACKs, callback consumption, scope/session/current activity, and native execution evidence. JSON is detached observation, never caller authority.

`subscription_barrier_semantics=opaque_fence_v2`: receipt_id identifies the complete owner-stored multi-pool fence operation. connection_epoch is the authentic transport epoch of the lexicographically smallest connection_id ACK, explicitly exposed as subscription_barrier_anchor_connection_id. The complete unsubscribe_acks array is also exported. This is not an assertion of a shared connection epoch, nor a membership epoch relabeled as transport epoch. Mixed pool epochs remain valid only when the complete trusted proof passes owner checks. Wrong operation ID, anchor epoch and stale/foreign proof are rejected.

The first implementation rejected mixed epochs conservatively. A real regression demonstrated missing reference for differing ACK epochs; the corrected opaque identity preserved actual epochs and full proof validation. Source full nautilus-live suite: 436 passed, 0 failed. Logs remain /tmp/nt-barrier-mixed-red.log and /tmp/nt-subscription-barrier-final.log. New canonical wheel build /tmp/lattice-nt-wheel-barrier-v2.log is in progress; loaded artifact evidence is pending. Previous Patch8 wheel remains installed; no rollback.

Patch 0009-subscription-barrier-reference.patch SHA256 0a6d84a6c0466023af464c1d5873584cff6ebcc9201ff338691bbd7c0e998db3.

Production dynamic read-only CLI (caa8e71) separately queried BTCUSDT,ETHUSDT,LTCUSDT through the same config and canonical NT native path. Process exit0, orders0, PRE_ENTRY/TERMINAL exact3 scope signed native CLEAN. Separate session from future order run; its acceptance.independent_remote_readback remains false. Evidence: runtime/production-dynamic-readback-v1/receipt.json. It is not full-account clean and not order-lifecycle acceptance; no residual cleanup occurred.
