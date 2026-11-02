from types import SimpleNamespace as NS
from strategies.l2_inventory_mm import L2InventoryMM


def test_quote_callback_does_not_progress_controller_twice_when_io_pumped():
    calls = []
    controller = NS(progress=lambda: calls.append('progress'))
    strategy = NS(_symbols={'iid': 'SYM'}, last_observed={}, controller=controller,
                  ready_status={'iid': True}, runtime_io=NS(pump=controller.progress),
                  _advance_subscription_batch=lambda: None,
                  _decide_quote=lambda iid, ts: calls.append(('decide', iid, ts)),
                  require_quote_service=lambda: NS(observe_quote=lambda quote: None))
    L2InventoryMM.on_quote(strategy, NS(instrument_id='iid', ts_event=1))
    assert calls == [('decide', 'iid', 1)]
    L2InventoryMM._on_runtime_timer(strategy)
    assert calls == [('decide', 'iid', 1), 'progress']


def test_unready_quote_does_not_trigger_decision():
    calls = []
    strategy = NS(_symbols={'iid': 'SYM'}, last_observed={}, ready_status={'iid': False},
                  _decide_quote=lambda iid, ts: calls.append(('decide', iid, ts)),
                  require_quote_service=lambda: NS(observe_quote=lambda quote: calls.append('observed')))
    L2InventoryMM.on_quote(strategy, NS(instrument_id='iid', ts_event=1))
    assert not any(isinstance(call, tuple) and call[0] == 'decide' for call in calls)
