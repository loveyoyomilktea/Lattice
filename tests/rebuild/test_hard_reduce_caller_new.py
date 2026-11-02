from tests.rebuild.test_service import setup


def test_hard_reduce_plan_preserves_native_reduce_only_and_aggregate_capacity(setup):
    from types import SimpleNamespace as NS
    from decimal import Decimal as D
    setup.service.risk_limits['gross'] = D('0')
    setup.native.netting_quantity = lambda **kwargs: dict(intent='ReduceOnlyAsk', buy_levels=[],
        sell_levels=[dict(price=kwargs['prices_ask'][0], quantity='0.010')])
    seen = []
    setup.native.netting_reduce_capacity = lambda *args: seen.append(args) or True
    plan = setup.service.quote(setup.request())
    assert plan.actions and all(action.reduce_only for action in plan.actions)
    assert seen
