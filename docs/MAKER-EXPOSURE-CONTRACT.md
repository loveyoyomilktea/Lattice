# Stage1 maker exposure measurement

Rust measurement owner `maker_exposure::MakerExposureLedger` is bound as `lattice_py.MakerExposureLedger`; canonical per-symbol observations feed it before submit and from accepted/filled/canceled/expired/rejected/denied callbacks. Quotes feed current midpoint after native quote-order validation. NT Cache remains the order/position authority.

Exposure starts on acceptance at the native clock callback time, not submission. It ends on confirmed terminal; cancel requests do not end live exposure. Partial fill reduces leaves, trade ID deduplicates; modify-confirmed API creates a new segment. The current caller does not issue modify commands. Unknown orders are censored, not restored with fabricated start times. Capacity exhaustion fails closed; active orders are not silently evicted.

Receipt entry.maker_exposure records order-time ns, quantity-time base-unit ns, signed distance-bps*time ns, active quantity, per-order segment totals and missing-mid censored time. Distance integral uses latest observed midpoint, piecewise constant between callbacks; it is not historical L2/queue evidence and is not yet distance-bin calibration. Exchange event timestamp is provenance; local native callback clock defines durations. Current bounded observation level/generation use 0 sentinel; continuous slot integration must replace them with actual slot generations.

Stage1 does not establish continuous bid/ask, ladder, fee/funding profitability or sufficient kappa fit. Existing observation lifecycle preserved. Stage2/3 modules require separate parent review and actual caller binding; unregistered modules/tests are drafts, not capability PASS.
