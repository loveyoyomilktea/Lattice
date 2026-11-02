# Canonical Zero-Position Termination

Command: `.venv-nt-wheel/bin/python app/lattice_live.py --config config/testnet.json --run-order-lifecycle --verify-zero-position-termination`.

The explicit verification flag forces trading_enabled=false in memory, retains input_trading_enabled, and runs the existing canonical lifecycle strategy and LiveNode.run. on_start consumes fresh signed PRE_ENTRY exact-scope proof; each configured symbol finishes through _finish with readonly_entry_prohibited and NOT_SUBMITTED. The existing coordinator dispatches deferred ShutdownSystem only after all contexts are terminal and the native cache is triple-zero. Original on_market_exit, post_market_exit and on_stop remain intact. on_quote returns before any entry work, and submit_order rejects every order attempt. No config, vendor, database or release artifact is replaced.

Read-only receipt classification is separate from order lifecycle aggregation. Order lifecycle remains NOT_RUN, and this gate does not prove nonzero flatten, fills, profitability or Production readiness.

## Borrow Root Cause

Direct Python Strategy.start invokes NT py_start(&mut self), holding the PyO3 Python strategy mutable borrow while dispatching on_start. The callback self.clock getter requires a shared borrow of the same Python object and raises Already mutably borrowed. The similarly direct stop path can hold that borrow during on_market_exit. PyStrategy.inner is Rc<UnsafeCell<PyStrategyInner>>, not a RefCell borrow here. Trader native dispatch during LiveNode.run does not enter through that Python mutable method borrow.

The canonical real subprocess RED (PID 472312) ran original on_start, signed PRE_ENTRY, both legitimate terminal transitions, deferred coordinator shutdown, managed market exit, on_stop, signed terminal readback and disposal without the borrow error or external timeout. Exit 1 came from applying the order-enabled classifier to NOT_SUBMITTED, not callback failure. The offline test now asserts the direct-start negative contract without replacing on_start; its result is not runtime evidence. No speculative clock/cache prebinding or vendor change is warranted by the observed runtime.

## Evidence and Persistence Boundary

Full raw logs, subprocess PID/exit/timeout/config hashes and signed receipts are retained under runtime/autonomous-runtime-20261009. The initial RED remains immutable. Existing Redis startup instrument deserialization errors (Unknown currency for historical instruments outside configured ETHUSDT/SOLUSDT) are preserved; Redis was not cleared and database wiring was not changed. A terminal runtime success does not claim persistence health or error-free stderr. Final process evidence must separately inventory those warnings/errors and fail closed on any new callback, borrow or channel error.
