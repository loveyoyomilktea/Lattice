from lattice_py import replay_order_lifecycle


def test_nt_event_sequence_reaches_canceled_state():
    state = replay_order_lifecycle("normal", ("submitted", "accepted", "cancel_requested", "canceled"))
    assert state == "canceled"


def test_nt_partial_fill_sequence_reaches_filled_state():
    state = replay_order_lifecycle("normal", ("submitted", "accepted", "partial_filled", "filled"))
    assert state == "filled"
