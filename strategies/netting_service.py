"""Read-only NT-to-MMRS orchestration. No order/position/reservation ledger.

Correlation is an explicit native-owner seam: absent observations fail closed,
never an identity matrix or a Python estimator. Binding must follow NT attach.
"""
from decimal import Context, Decimal as D, localcontext, ROUND_DOWN

from nautilus_trader.model import OrderSide, OrderAccepted, OrderFilled, LiquiditySide, Currency
from bridge.native_book_projection import read_native_book
from bridge.nt_to_mmrs import parse_native_book, trade_fields
from bridge.mmrs_to_nt import native_price, native_quantity
from strategies.l2_inventory_mm import QuotePlan, LimitIntent, CancelIntent


class PendingMarketData(RuntimeError):
    """A named, expected market-data readiness gap (not execution permission)."""


class NettingService:
    def __init__(self, native, *, account_id, instrument_ids, runtime_universe,
                 correlation=None, baseline=None, num_levels=3, baseline_multiplier='4',
                 normalization='100', min_notional=None, max_age_ms=5000,
                 risk_limits=None, allocation_policy='inverse_volatility'):
        self.native = native
        if allocation_policy not in ('inverse_volatility', 'equal'):
            raise ValueError('invalid allocation policy')
        self.allocation_policy = allocation_policy
        defaults = dict(gross='2', net='1', dollar_delta='1.5',
                        inventory_risk_fraction='.05', RiskParity='.15', utilization='.5')
        values = defaults if risk_limits is None else risk_limits
        if set(values) != set(defaults):
            raise ValueError('risk_limits requires gross/net/dollar_delta/inventory_risk_fraction/RiskParity/utilization')
        self.risk_limits = {key: D(str(values[key])) for key in defaults}
        for key, value in self.risk_limits.items():
            if not value.is_finite() or value <= 0 or (key in (
                    'inventory_risk_fraction', 'RiskParity', 'utilization') and value > 1):
                raise ValueError(f'invalid risk_limits {key}')
        # RiskParity is the per-symbol equity fraction, not annual volatility.
        self.risk_limit_status = {'RiskParity': 'PER_SYMBOL_POSITION_EQUITY_FRACTION',
                                 'utilization': 'NT_INITIAL_MARGIN_CAPACITY'}
        self.account_id = account_id
        self.instrument_ids = tuple(instrument_ids)
        if len(self.instrument_ids) == 0 or len(set(self.instrument_ids)) != len(self.instrument_ids):
            raise ValueError('nonempty unique universe required')
        self.runtime_universe = runtime_universe
        self.correlation = (native.NettingCorrelations([str(i) for i in self.instrument_ids])
                            if correlation is None and hasattr(native, 'NettingCorrelations')
                            else correlation)
        self.attribution = native.NettingAttribution() if hasattr(native, 'NettingAttribution') else None
        if not isinstance(num_levels, int) or isinstance(num_levels, bool) or not 1 <= num_levels <= 20:
            raise ValueError('bounded positive num_levels required')
        self.num_levels = num_levels
        self.baseline_multiplier = D(str(baseline_multiplier))
        if not self.baseline_multiplier.is_finite() or self.baseline_multiplier < 1:
            raise ValueError('baseline_multiplier must be finite and at least one')
        self.baseline = None if baseline is None else tuple(baseline)
        if self.baseline is not None and len(self.baseline) != num_levels:
            raise ValueError('baseline must match num_levels')
        self.normalization = normalization
        self.min_notional = min_notional
        self.max_age_ms = max_age_ms
        self._models = {}  # Native estimator instances keyed by membership epoch only.
        self._observations = {}  # Last native outputs; never positions or orders.
        self._strategy = None
        snapshot = getattr(runtime_universe, 'snapshot', None)
        members = {row[0] for row in snapshot()['members']} if callable(snapshot) else None
        self._membership_key = (self._membership(self.instrument_ids)
            if members is None or all(self._symbol(iid) in members for iid in self.instrument_ids)
            else None)

    def _membership(self, ids):
        state = getattr(self.runtime_universe, 'member_state', None)
        return tuple((iid, self.runtime_universe.member_epoch(self._symbol(iid)),
                      state(self._symbol(iid)) in ('Active', 'Warming') if callable(state) else True)
                     for iid in ids)

    def sync_membership(self, instrument_ids):
        """Controller supplies actual native membership after its retirement fence.

        Reset the existing estimator owner once per membership/epoch change;
        neither NT orders nor positions are mirrored or modified here.
        """
        ids = tuple(instrument_ids)
        if len(ids) == 0 or len(set(ids)) != len(ids):
            raise ValueError('nonempty unique universe required')
        key = self._membership(ids)
        if key == self._membership_key:
            return False
        old_scope = (None if self._membership_key is None else
                     tuple((iid, epoch) for iid, epoch, _ in self._membership_key))
        new_scope = tuple((iid, epoch) for iid, epoch, _ in key)
        if self.correlation is not None and old_scope != new_scope:
            reset = getattr(self.correlation, 'reset', None)
            if not callable(reset):
                raise RuntimeError('native correlation membership reset unavailable')
            reset([str(iid) for iid in ids])
        self.instrument_ids = ids
        self._membership_key = key
        if old_scope != new_scope:
            self._models.clear()
            self._observations.clear()
        return True

    def _allocation_ids(self):
        state = getattr(self.runtime_universe, 'member_state', None)
        if not callable(state):
            return self.instrument_ids  # Explicit injection seam for caller fixtures.
        snapshot = getattr(self.runtime_universe, 'snapshot', None)
        members = {row[0] for row in snapshot()['members']} if callable(snapshot) else None
        return tuple(iid for iid in self.instrument_ids
                     if (members is None or self._symbol(iid) in members)
                     and state(self._symbol(iid)) in ('Active', 'Warming'))

    def bind(self, strategy):
        if strategy.runtime_universe is not self.runtime_universe:
            raise ValueError('must share exact RuntimeUniverse')
        if tuple(strategy.instrument_ids) != self.instrument_ids:
            raise ValueError('strategy instrument universe mismatch')
        if self._strategy is not None and self._strategy is not strategy:
            raise ValueError('service already bound')
        cache, portfolio = strategy.cache, strategy.portfolio
        for owner in (cache, portfolio):
            compare = getattr(owner, 'shares_owner', None)
            if not callable(compare):
                raise RuntimeError('NT Cache/Portfolio owner comparison unavailable')
            if compare(owner) is not True:
                raise RuntimeError('NT Cache/Portfolio owner changed')
        if self._strategy is not None:
            self._bound()
        self.cache, self.portfolio = cache, portfolio
        self._strategy = strategy
        return self

    def _bound(self):
        if self._strategy is None:
            raise RuntimeError('bind(strategy) required after NT attachment')
        for current, bound in ((self._strategy.cache, self.cache),
                               (self._strategy.portfolio, self.portfolio)):
            compare = getattr(current, 'shares_owner', None)
            if not callable(compare) or compare(bound) is not True:
                raise RuntimeError('NT Cache/Portfolio owner changed or comparison unavailable')

    @staticmethod
    def _symbol(iid):
        return str(iid).split('-PERP.')[0]

    def _model(self, iid):
        if iid not in self.instrument_ids:
            raise ValueError('foreign instrument')
        epoch = self.runtime_universe.member_epoch(self._symbol(iid))
        key = (iid, epoch)
        if key not in self._models:
            for old in tuple(self._models):
                if old[0] == iid:
                    del self._models[old]
            self._observations.pop(iid, None)
            self._models[key] = self.native.NettingModel(
                str(iid), membership_epoch=epoch, num_levels=self.num_levels)
        return self._models[key]

    def correlation_snapshot(self, now_ms, ids=None):
        if self.correlation is None:
            raise PendingMarketData('MMRS_CORRELATION_UNAVAILABLE')
        try:
            if ids is not None and hasattr(self.correlation, 'snapshot_for_assets'):
                result = self.correlation.snapshot_for_assets(
                    [str(iid) for iid in ids], now_ms, self.max_age_ms)
            elif ids is not None and not callable(self.correlation):
                raise PendingMarketData('MMRS_SCOPED_CORRELATION_UNAVAILABLE')
            else:
                result = (self.correlation.snapshot(now_ms, self.max_age_ms)
                          if hasattr(self.correlation, 'snapshot') else
                          self.correlation(self.cache, ids or self.instrument_ids, now_ms))
        except ValueError as exc:
            # Only the native owner's documented warmup states are expected.
            if not any(message in str(exc) for message in (
                'Missing common correlation price buckets',
                'Need at least 30 common consecutive correlation returns',
            )):
                raise
            raise PendingMarketData('MMRS_CORRELATION_UNAVAILABLE') from exc
        if result is None:
            raise PendingMarketData('MMRS_CORRELATION_UNAVAILABLE')
        if ids is not None and 'names' in result and result['names'] != [str(iid) for iid in ids]:
            raise ValueError('native correlation asset order mismatch')
        return result

    def _observe(self, iid, book, q, now_ms, *, allocation=None):
        bids, asks = parse_native_book(book, 100)
        mid = book.midpoint()
        if not bids or not asks or mid is None:
            raise PendingMarketData('NT_L2_UNAVAILABLE')
        inputs = {}
        if allocation is not None:
            mark = self.cache.mark_price(iid)
            if mark is None:
                raise PendingMarketData('NT_MARK_PRICE_UNAVAILABLE')
            signal = (self.attribution.toxicity_signal(str(iid), self._strategy.clock.timestamp_ns())
                      if self.attribution is not None else {'circuit_level': None})
            inputs = {'capital_allocation': str(allocation), 'mark_price': str(mark.value),
                      'sim_circuit_level': signal.get('circuit_level'), 'observe_features': False}
        result = self._model(iid).quote(str(mid), str(q), bids, asks, now_ms, **inputs)
        self._observations[iid] = result
        if result.get('status') in ('PENDING_VOLATILITY', 'PENDING_RAW_SIGNAL_WINDOW'):
            raise PendingMarketData('MMRS_MODEL_NOT_READY')
        if result.get('status') != 'READY':
            raise ValueError(f"unexpected native model status: {result.get('status')!r}")
        return result, str(mid)

    def resolve_markouts(self):
        """Expire native SIM horizons at NT time, never with a cached midpoint."""
        self._bound()
        if self.attribution is not None:
            now_ns = self._strategy.clock.timestamp_ns()
            # Only native-attributed fills can have pending horizons. Project
            # their instruments transiently; do not maintain a Python SIM ledger.
            instruments = dict.fromkeys(row['instrument_id']
                                        for row in self.attribution.snapshot()['nt_raw'])
            for iid in instruments:
                self.attribution.resolve_markouts(iid, now_ns, None)

    def observe_quote(self, quote):
        """The sole SIM QuoteTick source: the real NT on_quote callback.

        L2 decisions may call NettingModel.quote repeatedly at the same time;
        they must never replay cached L1 into SIM or correlation observations.
        Native owners retain timestamp/first-bucket validation; no Python dedupe.
        """
        self._bound()
        if callable(getattr(self.runtime_universe, 'member_state', None)):
            self.sync_membership(self.instrument_ids)
        iid = quote.instrument_id
        self._model(iid).observe_price(str(quote.bid_price.as_decimal() / 2 + quote.ask_price.as_decimal() / 2),
                                       quote.ts_event // 1_000_000)
        if self.correlation is not None and hasattr(self.correlation, 'observe'):
            mid = (D(str(quote.bid_price)) + D(str(quote.ask_price))) / 2
            self.correlation.observe(str(iid), str(mid), quote.ts_event // 1_000_000)
        if self.attribution is not None:
            self.attribution.on_quote(str(iid), float(str(quote.bid_price)),
                                      float(str(quote.ask_price)), quote.ts_event)
        # The callback is only an observation trigger; use authoritative NT L2.
        book = read_native_book(self.cache, iid)
        q = self.portfolio.net_position(iid, account_id=self.account_id)
        if book is None or q is None:
            raise PendingMarketData('NT_L2_OR_POSITION_UNAVAILABLE')
        self._observe(iid, book, q, self._strategy.clock.timestamp_ns() // 1_000_000)

    def observe_trade(self, trade):
        self._bound()
        self._model(trade.instrument_id).trade(*trade_fields(trade))

    def _event_order(self, event):
        self._bound()
        order = self.cache.order(event.client_order_id)
        if (order is None or order.instrument_id not in self.instrument_ids or
                order.account_id != self.account_id or order.strategy_id != self._strategy.strategy_id):
            raise ValueError('foreign or missing NT event order')
        return order

    def observe_accepted(self, event):
        # Acceptance truth stays in native Order.events; no second acceptance map.
        self._event_order(event)

    @staticmethod
    def _fill_role(order, event):
        if event.liquidity_side == LiquiditySide.MAKER:
            return 'MAKER_CLOSE' if order.is_reduce_only else 'MAKER_ENTRY'
        if (event.liquidity_side == LiquiditySide.TAKER and order.is_reduce_only
                and 'MARKET_EXIT' in (order.tags or ())):
            return 'FLATTEN'
        raise ValueError('unclassified NT fill liquidity/protection provenance')

    def _accepted_epoch(self, order):
        tags = [tag[len('lattice_member_epoch:'):] for tag in (order.tags or ())
                if tag.startswith('lattice_member_epoch:')]
        if (len(tags) != 1 or not tags[0].isascii() or not tags[0].isdigit()
                or int(tags[0]) > (1 << 64) - 1):
            raise ValueError('unique lattice_member_epoch:<u64> order tag required')
        return int(tags[0])

    def observe_fill(self, event):
        order = self._event_order(event)
        fills = [e for e in order.events if isinstance(e, OrderFilled)]
        if not fills or fills[-1].event_id != event.event_id:
            raise ValueError('fill must already be applied to NT Cache')
        role = self._fill_role(order, event)
        if self.attribution is not None:
            commission = event.commission
            self.attribution.on_fill(
                str(event.instrument_id), str(event.trade_id), str(event.last_px),
                str(event.last_qty), event.order_side.name,
                None if commission is None else str(commission.as_decimal()),
                None if commission is None else str(commission.currency),
                event.ts_event, role, liquidity_side=event.liquidity_side.name)
        if (len(fills) != 1 or order.filled_qty != event.last_qty or
                event.liquidity_side != LiquiditySide.MAKER or order.is_reduce_only):
            return
        accepted_epoch = self._accepted_epoch(order)
        if accepted_epoch != self.runtime_universe.member_epoch(self._symbol(order.instrument_id)):
            raise ValueError('accepted membership epoch differs from current model epoch')
        accepted = [e for e in order.events if isinstance(e, OrderAccepted)]
        if len(accepted) != 1:
            return  # Keep native NO_ACCEPTED_TO_FILL_OBSERVATIONS prior.
        acceptance = accepted[0]
        history = getattr(self.cache, 'quotes', None) or getattr(self.cache, 'quote_ticks', None)
        if history is None:
            return
        quotes = [q for q in (history(order.instrument_id) or ())
                  if 0 <= acceptance.ts_event - q.ts_event <= self.max_age_ms * 1_000_000]
        if not quotes:
            return  # Never replace the acceptance midpoint with the fill-time mark.
        quote = max(quotes, key=lambda q: q.ts_event)
        mid = (D(str(quote.bid_price)) + D(str(quote.ask_price))) / 2
        # Modified orders have no unambiguous original accepted-price observation.
        if any(type(e).__name__ == 'OrderUpdated' for e in order.events):
            return
        accepted_ms, fill_ms = acceptance.ts_event // 1_000_000, event.ts_event // 1_000_000
        if accepted_ms >= fill_ms or D(str(order.price)) == mid:
            return
        self._model(order.instrument_id).record_fill(
            str(mid), str(order.price), accepted_ms, fill_ms,
            event_id=str(event.event_id), accepted_epoch=accepted_epoch)

    def _orders(self):
        # Unfiltered read deliberately detects foreign scope, including other
        # strategies on this account and other accounts on these instruments.
        orders = tuple(self.cache.orders_open()) + tuple(self.cache.orders_inflight())
        result, seen = [], set()
        for order in orders:
            if order.instrument_id in self.instrument_ids or order.account_id == self.account_id:
                if (order.account_id != self.account_id or
                        order.strategy_id != self._strategy.strategy_id or
                        order.instrument_id not in self.instrument_ids):
                    raise ValueError('foreign order scope; quote denied')
                if order.client_order_id not in seen:
                    result.append(order)
                    seen.add(order.client_order_id)
        return tuple(result)  # Ephemeral Cache projection, not a ledger.

    def _risk_ids(self, now_ms, orders, *, eligible_candidates=None):
        ordered = {order.instrument_id for order in orders}
        positioned = set()
        for position in self.cache.positions_open():
            if position.instrument_id in self.instrument_ids or position.account_id == self.account_id:
                if (position.account_id != self.account_id or
                        position.strategy_id != self._strategy.strategy_id or
                        position.instrument_id not in self.instrument_ids):
                    raise ValueError('foreign position scope; quote denied')
                positioned.add(position.instrument_id)
        eligible = None if eligible_candidates is None else set(eligible_candidates)
        result = []
        readiness = getattr(self._strategy, 'ready_status', None)
        if readiness is None:
            raise PendingMarketData('NT_STRATEGY_READINESS_UNAVAILABLE')
        for iid in self.instrument_ids:
            ready = readiness.get(iid) is True
            q = self.portfolio.net_position(iid, account_id=self.account_id)
            if q is None or not D(str(q)).is_finite():
                raise PendingMarketData('NT_POSITION_UNAVAILABLE')
            if (ready if eligible is None else iid in eligible) or D(str(q)) != 0 or iid in ordered or iid in positioned:
                result.append(iid)
        return tuple(result)

    def _equity(self):
        facts = self.portfolio.equity(account_id=self.account_id)
        values = [D(str(value.as_decimal())) for currency, value in facts.items()
                  if str(currency) == 'USDT']
        if len(values) != 1 or not values[0].is_finite() or values[0] <= 0:
            raise PendingMarketData('NT_USDT_EQUITY_UNAVAILABLE')
        return values[0]

    def _margin_capacity(self, instrument, candidates, equity):
        """Sum native Money facts only; NT owns margin and leverage economics.

        AccountsManager.update_margin_init reserves full open LIMIT quantities.
        MarginAccount.recalculate_balance already includes initial + maintenance
        in locked: NEVER add locked to initial (that would double count). Initial
        utilization and the native free-balance solvency gate are independent.
        Non-USDT collateral needs a native FX owner, not a Python conversion.
        """
        account = self.cache.account(self.account_id)
        if account is None or not callable(getattr(account, 'calculate_initial_margin', None)):
            raise PendingMarketData('NT_MARGIN_ACCOUNT_UNAVAILABLE')
        facts = self.portfolio.instrument_initial_margins(account_id=self.account_id)
        if facts is None:
            raise PendingMarketData('NT_INITIAL_MARGINS_UNAVAILABLE')

        def amount(money):
            if money is None or str(money.currency) != 'USDT':
                raise PendingMarketData('NT_USDT_MARGIN_OR_NATIVE_FX_UNAVAILABLE')
            value = money.as_decimal()
            if not value.is_finite() or value < 0:
                raise PendingMarketData('NT_INITIAL_MARGIN_INVALID')
            return value

        if str(instrument.settlement_currency) != 'USDT':
            raise PendingMarketData('NT_USDT_MARGIN_OR_NATIVE_FX_UNAVAILABLE')
        used = sum((amount(m) for m in facts.values()), D(0))
        # Venue-reported account-wide entries have no instrument key; NT's
        # total_initial_margin includes both maps, so include each exactly once.
        used += sum((amount(m) for m in account.account_initial_margins().values()), D(0))
        incremental = sum((amount(account.calculate_initial_margin(
            instrument, action.quantity, action.price)) for action in candidates), D(0))
        free = amount(account.balance_free(Currency.from_str('USDT')))
        return (used + incremental <= equity * self.risk_limits['utilization']
                and incremental <= free)

    def _ready_allocations(self, ids, now_ms, max_age_ms):
        readiness = getattr(self._strategy, 'ready_status', None)
        if readiness is None:
            raise PendingMarketData('NT_STRATEGY_READINESS_UNAVAILABLE')
        ready = []
        for asset in ids:
            self._model(asset)
            observation = self._observations.get(asset)
            if observation is None:
                continue
            try:
                sigma = D(str(observation.get('volatility')))
            except (ValueError, ArithmeticError):
                continue
            timestamp = observation.get('volatility_as_of_ms')
            if (readiness.get(asset) is True and observation.get('status') == 'READY'
                    and observation.get('volatility_quality') == 'VALID'
                    and sigma.is_finite() and sigma > 0 and type(timestamp) is int
                    and 0 <= now_ms - timestamp <= max_age_ms):
                ready.append(asset)
        return tuple(ready)

    def _allocation_budget(self, equity, ids):
        return equity * len(ids) / len(self.instrument_ids)

    def _equal_allocation(self, equity):
        # Explicit user policy; MMRS exposes inverse-volatility, not equal weight.
        # Decimal precision is significant digits; rust_decimal also limits scale
        # and its 96-bit coefficient. Reserve any truncated remainder.
        count = len(self.instrument_ids)
        if not equity.is_finite() or equity <= 0 or not count:
            raise ValueError('positive finite equity and nonempty universe required')
        precision = max(60, len(equity.as_tuple().digits) + abs(equity.as_tuple().exponent) + 32)
        with localcontext(Context(prec=precision, rounding=ROUND_DOWN)):
            quotient = equity / D(count)
            for scale in range(28, -1, -1):
                allocation = quotient.quantize(D((0, (1,), -scale)), rounding=ROUND_DOWN)
                coefficient = int(allocation.scaleb(scale))
                if coefficient <= (1 << 96) - 1:
                    if allocation * count > equity:
                        raise ValueError('equal allocations exceed equity')
                    return allocation
        raise ValueError('equal allocation exceeds native decimal range')

    def _protection_budget(self, iid):
        """Event-loop-only fresh allocation; never advance estimator timestamps."""
        if not getattr(self._strategy, 'execution_enabled', False):
            raise PendingMarketData('PROTECTION_REQUIRED_EXECUTION_DISABLED')
        if iid not in self.instrument_ids:
            raise ValueError('foreign native protection target')
        reduce = getattr(self._strategy, 'request_target_reduction_budget', None)
        if not callable(reduce):
            raise RuntimeError('native target reduction budget runtime required for ALLOCATION_CRITICAL')
        generation = self.cache.state_generation()
        now_ns = self._strategy.clock.timestamp_ns()
        now_ms = now_ns // 1_000_000
        pool = (self._allocation_ids() if self.runtime_universe.admitted(self._symbol(iid)) is True
                else self.instrument_ids)
        ids = self._ready_allocations(pool, now_ms, self.max_age_ms)
        eligible_ids = ids
        risk_ids = self._risk_ids(now_ms, self._orders(), eligible_candidates=(*ids, iid))
        fallback = iid not in ids or any(asset not in ids for asset in risk_ids)
        if fallback:
            active = self._allocation_ids()
            ids = tuple(asset for asset in self.instrument_ids
                        if asset in active or asset == iid or asset in risk_ids)
        sigmas = []
        for asset in ids:
            self._model(asset)
            observation = self._observations.get(asset)
            try:
                sigma = D(str(observation.get('volatility'))) if observation else D('NaN')
            except (ValueError, ArithmeticError):
                sigma = D('NaN')
            timestamp = observation.get('volatility_as_of_ms') if observation else None
            if (observation is None or observation.get('status') != 'READY'
                    or observation.get('volatility_quality') != 'VALID'
                    or not sigma.is_finite() or sigma <= 0 or type(timestamp) is not int
                    or not 0 <= now_ms - timestamp <= min(1000, self.max_age_ms)):
                raise PendingMarketData('FULL_UNIVERSE_MMRS_VOLATILITY_UNAVAILABLE')
            sigma = observation['volatility']
            quote = self.cache.quote(asset)
            if quote is None or not 0 <= now_ns - quote.ts_event <= 1_000_000_000:
                raise PendingMarketData('NT_PROTECTION_QUOTE_UNAVAILABLE_OR_STALE')
            sigmas.append(sigma)
        equity = self._equity()
        budget = equity if fallback else self._allocation_budget(equity, ids)
        allocations = ([str(self._equal_allocation(equity))] * len(ids)
                       if self.allocation_policy == 'equal'
                       else self.native.netting_allocations(str(budget), sigmas))
        if len(allocations) != len(ids):
            raise ValueError('native allocation cardinality mismatch')
        allocation = min(D(allocations[ids.index(iid)]), equity * self.risk_limits['RiskParity'])
        if (self.allocation_policy == 'inverse_volatility' and fallback
                and iid in eligible_ids and set(eligible_ids).issubset(ids)):
            partial_sigmas = [sigmas[ids.index(asset)] for asset in eligible_ids]
            partial = self.native.netting_allocations(
                str(self._allocation_budget(equity, eligible_ids)), partial_sigmas)
            if len(partial) != len(eligible_ids):
                raise ValueError('native allocation cardinality mismatch')
            allocation = min(allocation, D(partial[eligible_ids.index(iid)]))
        allocation = str(allocation)
        if self.cache.state_generation() != generation:
            raise PendingMarketData('NT_CACHE_GENERATION_CHANGED')
        reduce(iid, allocation, self.account_id, Currency.from_str('USDT'), now_ns,
               self.max_age_ms, safety_fraction=.8)
        return True

    def refresh_protection(self):
        """Refresh the native owner's current target without lifecycle shadow state.

        Called on the strategy event loop (including while admission is paused),
        never from a runtime IO worker. Native owns deadline/retry/lock semantics.
        """
        self._bound()
        # RuntimeIO's canonical NT-clock timer calls this even without a target.
        self.resolve_markouts()
        iid = self._strategy.target_reduction_instrument
        if iid is None:
            return False
        return self._protection_budget(iid)

    def quote(self, request):
        """Publish only a coherent native Cache cut; dispatch rechecks this token."""
        self._bound()
        generation = self.cache.state_generation()
        plan = self._quote(request, generation)
        if self.cache.state_generation() != generation:
            raise PendingMarketData('NT_CACHE_GENERATION_CHANGED')
        from dataclasses import replace
        return replace(plan, cache_generation=generation, decision_ts_ns=request.ts_event)

    def _quote(self, request, generation):
        if callable(getattr(self.runtime_universe, 'member_state', None)):
            self.sync_membership(self.instrument_ids)
        if request.runtime_universe is not self.runtime_universe:
            raise ValueError('request RuntimeUniverse owner mismatch')
        iid = request.instrument.id
        active_admission = self.runtime_universe.admitted(self._symbol(iid)) is True
        if not active_admission and not callable(getattr(
                self.runtime_universe, 'admitted_inactive_passive_reduce_only', None)):
            raise ValueError('RuntimeUniverse admission denied')
        if iid not in self.instrument_ids or self.cache.instrument(iid) != request.instrument:
            raise ValueError('request must use authoritative NT Cache')
        # Cache getters return fresh wrappers; Python identity is not ownership.
        # Only this bound Cache's fresh book is used for pricing and admission.
        book = read_native_book(self.cache, iid)
        if book is None or book.instrument_id != iid:
            raise PendingMarketData('NT_L2_UNAVAILABLE')
        from dataclasses import replace
        request = replace(request, book=book)
        allocation_ids = self._allocation_ids()
        if not active_admission:
            # Keep the configured pool intact; a reduced subset must not receive
            # the whole account equity as its allocation budget.
            allocation_ids = self.instrument_ids
        orders = self._orders()
        current = tuple(o for o in orders if o.instrument_id == iid)
        if {o.client_order_id for o in current} != {o.client_order_id for o in request.open_orders + request.inflight_orders}:
            raise ValueError('request orders disagree with NT Cache')
        instrument = self.cache.instrument(iid)
        if instrument is None:
            raise PendingMarketData('NT_INSTRUMENT_UNAVAILABLE')
        if iid not in allocation_ids:
            raise PendingMarketData('INACTIVE_REDUCE_ONLY_PATH_UNAVAILABLE')
        # Reject NETTING ambiguity; NT portfolio q must be attributable to exactly
        # this strategy/account. Do not synthesize zero when unavailable.
        for position in self.cache.positions_open():
            if position.instrument_id in self.instrument_ids or position.account_id == self.account_id:
                if (position.account_id != self.account_id or position.strategy_id != self._strategy.strategy_id
                        or position.instrument_id not in self.instrument_ids):
                    raise ValueError('foreign position scope; quote denied')
        q = self.portfolio.net_position(iid, account_id=self.account_id)
        if q is None:
            raise PendingMarketData('NT_POSITION_UNAVAILABLE')
        if request.net_position != q:
            raise ValueError('request net position disagrees with account-scoped NT Portfolio')
        for field in ('min_quantity', 'min_notional', 'max_quantity',
                      'min_price', 'max_price', 'size_increment', 'price_increment'):
            if getattr(request.instrument, field, None) is None:
                raise ValueError(f'instrument {field} required; quote denied')
        now = request.ts_event // 1_000_000
        output, mid = self._observe(iid, request.book, request.net_position, now)
        allocation_ids = self._ready_allocations(allocation_ids, now, self.max_age_ms)
        risk_ids = self._risk_ids(now, orders, eligible_candidates=(*allocation_ids, iid))
        if iid not in allocation_ids or any(asset not in allocation_ids for asset in risk_ids):
            raise PendingMarketData('FULL_UNIVERSE_MMRS_VOLATILITY_UNAVAILABLE_OR_RISK_NOT_ALLOCATED')
        sigmas, mids, qs = [], [], []
        for asset in allocation_ids:
            self._model(asset)  # Invalidate previous-epoch observations first.
            observation = self._observations.get(asset)
            if (observation is None or observation.get('status') != 'READY' or
                    observation.get('volatility') is None or
                    D(observation['volatility']) <= 0 or
                    type(observation.get('volatility_as_of_ms')) is not int or
                    not 0 <= now - observation['volatility_as_of_ms'] <= self.max_age_ms):
                raise PendingMarketData('FULL_UNIVERSE_MMRS_VOLATILITY_UNAVAILABLE')
            sigmas.append(observation['volatility'])
            book = read_native_book(self.cache, asset)
            value = book.midpoint() if book is not None else None
            q = request.net_position if asset == iid else self.portfolio.net_position(asset, account_id=self.account_id)
            if value is None or q is None:
                raise PendingMarketData('NT_PORTFOLIO_MARKS_UNAVAILABLE')
            mids.append(D(str(value)))
            qs.append(D(str(q)))
        equity = self._equity()
        # Reserve unready shares under either allocation policy. Margin remains
        # an independent NT gate; inverse-volatility remains the default.
        budget = self._allocation_budget(equity, allocation_ids)
        allocations = ([str(self._equal_allocation(equity))] * len(allocation_ids)
                       if self.allocation_policy == 'equal'
                       else self.native.netting_allocations(str(budget), sigmas))
        if len(allocations) != len(allocation_ids):
            raise ValueError('native allocation cardinality mismatch')
        index = allocation_ids.index(iid)
        for asset in self.instrument_ids:
            if asset not in allocation_ids:
                residual = self.portfolio.net_position(asset, account_id=self.account_id)
                if residual is None or D(str(residual)) != 0:
                    raise PendingMarketData('NONALLOCATING_MEMBER_EXPOSURE_UNAVAILABLE_OR_NONZERO')
        output, mid = self._observe(iid, request.book, request.net_position, now,
                                    allocation=allocations[index])
        if output.get('target_quality') != 'VALID':
            raise PendingMarketData('LATTICE_TARGET_UNAVAILABLE')
        raw_bids = output.get('bid_levels')
        raw_asks = output.get('ask_levels')
        if (not isinstance(raw_bids, list) or not isinstance(raw_asks, list)
                or len(raw_bids) != self.num_levels or len(raw_asks) != self.num_levels):
            raise PendingMarketData('LATTICE_NATIVE_LAYERS_UNAVAILABLE')
        prices = tuple((D(str(bid)), D(str(ask))) for bid, ask in zip(raw_bids, raw_asks))
        instrument = request.instrument
        venue_minimum = instrument.min_notional.as_decimal()
        # Binance futures legitimately has no per-order max_notional:
        # NOT_APPLICABLE venue cap, not missing metadata and never a fabricated
        # exchange limit. Quantity/price bounds and allocation RiskLimits remain.
        effective_minimum = (venue_minimum if self.min_notional is None else
                             max(D(str(self.min_notional)), venue_minimum))
        baseline = (self.baseline if self.baseline is not None else
                    (str(effective_minimum * self.baseline_multiplier),) * self.num_levels)
        bids = [str(native_price(instrument, pair[0])) for pair in prices]
        asks = [str(native_price(instrument, pair[1])) for pair in prices]
        occupied = abs(request.net_position * D(mid)) + sum(
            (D(str(o.leaves_qty)) * D(str(o.price)) for o in current), D(0))
        quantity = self.native.netting_quantity(
            q=str(request.net_position), mid=output['mark_price'], allocation=allocations[index],
            occupied=str(occupied), q_eff=output['q_eff'],
            vpin_scale=output['vpin_scale'], strong_pause=output['vpin_strong_pause'],
            all_cancel=output['vpin_all_cancel'],
            raw_z_obi=output['z_obi'], raw_z_ofi=output['z_ofi'],
            predicted_direction=output['predicted_direction'], size_boost=output['size_boost'],
            min_notional=str(effective_minimum), baseline=list(baseline),
            prices_bid=bids, prices_ask=asks, weights=['1'] * len(prices),
            step=str(instrument.size_increment),
            min_quantity=str(instrument.min_quantity))
        if quantity.get('intent') == 'CancelAll':
            return QuotePlan(tuple(CancelIntent(o.client_order_id) for o in current))
        if quantity.get('intent') in ('AllocationCritical', 'ALLOCATION_CRITICAL'):
            if self.cache.state_generation() != generation:
                raise PendingMarketData('NT_CACHE_GENERATION_CHANGED')
            self._protection_budget(iid)
            return QuotePlan(tuple(CancelIntent(o.client_order_id) for o in current))
        candidates = tuple(LimitIntent(side, native_price(instrument, D(level['price'])),
                                       native_quantity(instrument, D(level['quantity']), round_down=True),
                                       reduce_only=quantity.get('intent') in ('ReduceOnlyAsk', 'ReduceOnlyBid'))
                           for side, key in ((OrderSide.BUY, 'buy_levels'), (OrderSide.SELL, 'sell_levels'))
                           for level in quantity[key])
        # Native precision must not silently alter an already-native ladder size.
        levels = quantity['buy_levels'] + quantity['sell_levels']
        for action, level in zip(candidates, levels):
            if action.price.as_decimal() != D(level['price']) or action.quantity.as_decimal() != D(level['quantity']):
                raise ValueError('native ladder not representable by NT instrument')
            price, quantity_value = action.price.as_decimal(), action.quantity.as_decimal()
            notional = price * quantity_value
            if not (instrument.min_price.as_decimal() <= price <= instrument.max_price.as_decimal()
                    and instrument.min_quantity.as_decimal() <= quantity_value <= instrument.max_quantity.as_decimal()
                    and instrument.min_notional.as_decimal() <= notional
                    and (instrument.max_notional is None or notional <= instrument.max_notional.as_decimal())):
                return QuotePlan(tuple(CancelIntent(o.client_order_id) for o in current))
        margin_allowed = self._margin_capacity(instrument, () if current else candidates, equity)
        if iid not in risk_ids:
            raise PendingMarketData('QUOTE_ASSET_NOT_RISK_READY')
        if any(asset not in allocation_ids for asset in risk_ids):
            raise PendingMarketData('NONALLOCATING_MEMBER_EXPOSURE_UNAVAILABLE_OR_NONZERO')
        correlation = self.correlation_snapshot(now, risk_ids)
        buy, sell = [D(0)] * len(risk_ids), [D(0)] * len(risk_ids)
        for order in orders:
            if order.instrument_id not in risk_ids:
                raise PendingMarketData('NONALLOCATING_MEMBER_ORDERS_PRESENT')
            idx = risk_ids.index(order.instrument_id)
            target = buy if order.side == OrderSide.BUY else sell
            target[idx] += D(str(order.leaves_qty)) * D(str(order.price))
        if not current:
            for action in candidates:
                target = buy if action.side == OrderSide.BUY else sell
                target[risk_ids.index(iid)] += action.price.as_decimal() * action.quantity.as_decimal()
        risk_indices = [allocation_ids.index(asset) for asset in risk_ids]
        positions = [qs[i] * mids[i] for i in risk_indices]
        risk = self.native.netting_portfolio_risk(
            names=[str(x) for x in risk_ids], positions=list(map(str, positions)),
            vols=[sigmas[i] for i in risk_indices], rows=correlation['rows'], sample_count=correlation['sample_count'],
            ts=correlation['timestamp_ms'], now=now, max_age=self.max_age_ms,
            buy_pending=list(map(str, buy)), sell_pending=list(map(str, sell)),
            equity=str(equity), gross_fraction=str(self.risk_limits['gross']),
            net_fraction=str(self.risk_limits['net']), delta_fraction=str(self.risk_limits['dollar_delta']),
            risk_fraction=str(self.risk_limits['inventory_risk_fraction']),
            allocations=[allocations[i] for i in risk_indices])
        # Required native endpoint outputs: no Python estimate/fallback. For this
        # common USD-quote universe dollar-delta retains the conservative gross
        # endpoint contract (not signed net); net is separately capped below.
        bounds = {}
        for field in ('gross_exposure_upper_bound', 'net_exposure_upper_bound',
                      'pending_volatility_upper_bound'):
            value = D(str(risk[field]))
            if not value.is_finite() or value < 0:
                raise ValueError(f'invalid native risk {field}')
            bounds[field] = value
        limits = self.risk_limits
        denied = (not margin_allowed or any((a.side == OrderSide.BUY and a.price.as_decimal() >= D(str(request.book.best_ask_price()))) or
                      (a.side == OrderSide.SELL and a.price.as_decimal() <= D(str(request.book.best_bid_price())))
                      for a in candidates) or
                  not risk['admitted'])
        position_capital = min(D(allocations[index]), equity * limits['RiskParity'])
        for action in candidates:
            signed = action.quantity.as_decimal() * (1 if action.side == OrderSide.BUY else -1)
            allowed = self.native.netting_check_order(
                str(position_capital / D(mid)), str(position_capital), str(limits['utilization']),
                str(request.net_position), str(signed), str(action.price))
            denied = denied or not allowed
        if not active_admission and (not candidates or not all(a.reduce_only for a in candidates)):
            return QuotePlan(tuple(CancelIntent(o.client_order_id) for o in current))
        if candidates and all(action.reduce_only for action in candidates):
            if any((request.net_position > 0 and a.side != OrderSide.SELL) or
                   (request.net_position < 0 and a.side != OrderSide.BUY) or
                   request.net_position == 0 for a in candidates):
                return QuotePlan(tuple(CancelIntent(o.client_order_id) for o in current))
            cumulative = sum((action.quantity.as_decimal() * (1 if action.side == OrderSide.BUY else -1)
                              for action in candidates), D(0))
            pending_reduce = D(0)
            for order in current:
                if order.is_reduce_only:
                    leaves = D(str(order.leaves_qty))
                    if (not leaves.is_finite() or leaves <= 0 or
                        (request.net_position > 0 and order.side != OrderSide.SELL) or
                        (request.net_position < 0 and order.side != OrderSide.BUY) or
                        request.net_position == 0):
                        raise ValueError('invalid pending reduce direction or quantity')
                    pending_reduce += leaves
            capacity = self.native.netting_reduce_capacity(str(request.net_position), str(cumulative), str(pending_reduce))
            if current:
                return QuotePlan(tuple(CancelIntent(order.client_order_id) for order in current))
            passive = all((action.price.as_decimal() < D(str(request.book.best_ask_price()))
                           if action.side == OrderSide.BUY else
                           action.price.as_decimal() > D(str(request.book.best_bid_price())))
                          for action in candidates)
            if not active_admission:
                epoch = self.runtime_universe.member_epoch(self._symbol(iid))
                permit = self.runtime_universe.admitted_inactive_passive_reduce_only(
                    self._symbol(iid), epoch, passive, True)
                if permit is not True:
                    return QuotePlan(())
            return QuotePlan(candidates) if capacity is True and passive else QuotePlan(())
        desired = sorted((str(a.side), a.price.as_decimal(), a.quantity.as_decimal()) for a in candidates)
        existing = sorted((str(o.side), D(str(o.price)), D(str(o.leaves_qty))) for o in current)
        if current:
            if not denied and desired == existing:
                return QuotePlan(())  # KEEP from current NT Cache only.
            return QuotePlan(tuple(CancelIntent(o.client_order_id) for o in current))
        return QuotePlan(()) if denied else QuotePlan(candidates)
