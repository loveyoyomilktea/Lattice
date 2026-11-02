# Second-batch closure status

Current scope is source/typed/local only; no Production enablement.

- Cache evidence: `maker_readback.native_owned_cache_snapshot` now rejects missing real Cache mutation generation. Signed refresh generation is not reused. Full account coverage remains blocked until NT Cache/Portfolio owner supplies account-wide mutation generation and authoritative external-order coverage.
- Protection: native `market_maker_rs::risk::CircuitBreaker` is borrowed by `protection_permission`; normal maker follows native state, reduce-only is bounded by signed position quantity, missing owner denies. Local canonical command is orders-off only.
- Signals: native proposal source is tested; canonical stateful observe/apply remains blocked by cross-module wire and complete-day readiness. Warmup remains fail-closed.
- Batch/Hedge: helper sequencing is tested, but canonical continuous dispatch and remote HTTP runtime are not proven. Hedge close keeps exact PositionId and fails closed on unsupported route/terminal semantics.
- Funding: approved seam remains source-audit blocked; native income typed client/caller not implemented.

Items requiring future minimal wire: Cache mutation generation/full account scope; dynamic signal stateful wire; canonical batch endpoint runtime evidence; Hedge route terminal; funding income API. No Production order path is enabled.
