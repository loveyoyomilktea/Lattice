# Production implementation authority — current

User explicitly authorized Production execution and end-to-end implementation on this session, without intermediate stop/reporting. This supersedes the earlier missing order-authorization blocker only; it does not bypass design prerequisites, permit unrelated foreign-state cleanup, infer numeric parameter approval, or allow unbounded retries.

Canonical production configuration remains config/production.json; initial validation exit0, trading_enabled=false,30 configured symbols, matching quantity coverage. No signed calls/orders performed yet. Risk policy currently present (not empty): daily loss0.05, annual volatility3, consecutive10, rapid drawdown0.03/window600000ms, max leverage10; portfolio policy retains original limits. No limits relaxed.

Before orders: close financing/protection/transport implementation, explicit bounded scope and fresh signed native preflight, exact Hedge/venue metadata, independent terminal readback. No REST cleanup/second runner, no forced fills. Normal entry post-only maker-only; reduce-only taker only authorized stop/urgent cleanup scope.

Current unresolved numeric baseline proposal is not auto-approved by Production permission: direction/target/bar estimator/exit settings remain distinct design decisions. Continue native wiring with explicit parameters and default-off boundaries, not fabricated current runtime readiness.
