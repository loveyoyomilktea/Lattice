import importlib.util
from pathlib import Path
from types import SimpleNamespace

from nautilus_trader.model import Price


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "nt_rc4_formal_testnet_lifecycle.py"
SPEC = importlib.util.spec_from_file_location("formal_testnet_lifecycle", SCRIPT)
assert SPEC is not None
assert SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_runner_uses_rust_tracker_for_multiple_entry_and_flatten_fills():
    tracker = MODULE.RustFlattenTracker(0.001)

    assert tracker.record_entry_fill(0.0003) == 0.0003
    tracker.submit_flatten(0.0003)
    tracker.record_flatten_fill(0.0003)
    assert abs(tracker.record_entry_fill(0.0007) - 0.0007) < 1e-12
    tracker.submit_flatten(0.0007)
    tracker.record_flatten_fill(0.0007)

    assert tracker.is_flat()


def test_runner_tracker_rejects_flatten_beyond_exposure():
    tracker = MODULE.RustFlattenTracker(0.001)
    tracker.record_entry_fill(0.0005)

    try:
        tracker.submit_flatten(0.0006)
    except ValueError as error:
        assert "PendingExceedsExposure" in str(error)
    else:
        raise AssertionError("overflatten submission was accepted")


def test_entry_quantity_can_be_configured_for_partial_fill_experiment(monkeypatch):
    monkeypatch.setenv("LATTICE_TESTNET_ENTRY_QTY", "0.003")

    assert MODULE.entry_quantity() == "0.003"


def test_completed_lifecycle_requests_system_shutdown():
    calls = []

    class FakeStrategy:
        def shutdown_system(self, reason):
            calls.append(reason)

    MODULE.request_lifecycle_shutdown(FakeStrategy())

    assert calls == ["bounded TESTNET lifecycle complete"]


def test_completed_lifecycle_defers_system_shutdown_to_timer():
    calls = []

    class FakeClock:
        def set_timer(self, **kwargs):
            calls.append(kwargs)

    class FakeStrategy:
        clock = FakeClock()

        def shutdown_system(self, reason):
            calls.append(reason)

    MODULE.defer_lifecycle_shutdown(FakeStrategy())

    assert calls[0]["name"] == "lattice_lifecycle_shutdown"
    assert calls[0]["fire_immediately"] is False
    calls[0]["callback"](object())


def test_unfilled_entry_timeout_is_time_based():
    calls = []

    class FakeClock:
        def set_timer(self, **kwargs):
            calls.append(kwargs)

    class FakeStrategy:
        clock = FakeClock()

        def cancel_unfilled_entry(self, _event):
            calls.append("cancel")

    MODULE.schedule_entry_timeout(FakeStrategy())

    assert calls[0]["name"] == "lattice_entry_timeout"
    assert calls[0]["fire_immediately"] is False
    calls[0]["callback"](object())
    assert calls[-1] == "cancel"


def test_on_stop_cancels_runner_owned_timers_before_event_loop_closes():
    calls = []

    class FakeClock:
        def cancel_timer(self, name):
            calls.append(name)

    class FakeStrategy:
        clock = FakeClock()

    MODULE.cancel_runner_timers(FakeStrategy())

    assert calls == ["lattice_lifecycle_shutdown", "lattice_entry_timeout"]


def test_no_fill_cancel_condition_is_not_blocked_by_status_enum_shape():
    class FakeOrder:
        status = "ACCEPTED"
        client_order_id = "entry-1"

    class FakeStrategy:
        order = FakeOrder()
        accepted = 1
        flatten_order = None
        quote_ticks = 60
        cancel_calls = []

        def cancel_order(self, client_order_id):
            self.cancel_calls.append(client_order_id)

    strategy = FakeStrategy()
    MODULE.cancel_unfilled_entry(strategy)
    assert strategy.cancel_calls == ["entry-1"]


def test_partial_entry_terminal_finalization_allows_clean_shutdown():
    class Tracker:
        finalized = False

        def finalize_entry(self):
            self.finalized = True

        def is_flat(self):
            return self.finalized

    calls = []

    class FakeStrategy:
        order = type("Order", (), {"client_order_id": "entry-1"})()
        flatten_order = object()
        flatten_tracker = Tracker()

    MODULE.finalize_entry_if_terminal(FakeStrategy(), "entry-1", calls.append)
    assert calls == ["shutdown"]


def test_entry_price_can_be_placed_below_bid_for_no_fill_fixture(monkeypatch):
    monkeypatch.setenv("LATTICE_TESTNET_BELOW_BID_TICKS", "10")
    quote = SimpleNamespace(
        bid_price=Price.from_str("79050.00"),
        ask_price=Price.from_str("79052.80"),
    )

    assert str(MODULE.entry_price(quote)) == "79049.00"


def test_inside_spread_entry_price_stays_one_tick_below_ask(monkeypatch):
    monkeypatch.setenv("LATTICE_TESTNET_INSIDE_SPREAD", "1")
    quote = SimpleNamespace(
        bid_price=Price.from_str("79050.00"),
        ask_price=Price.from_str("79052.80"),
    )

    assert str(MODULE.entry_price(quote)) == "79052.70"
