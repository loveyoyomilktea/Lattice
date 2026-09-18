from lattice_py import compute_upstream_as_quotes, evaluate_testnet_preflight


def test_pyo3_preflight_binding_enforces_explicit_position_mode():
    assert evaluate_testnet_preflight("TESTNET", True, "HEDGE", "HEDGE", True, 0, 0, True) == "allowed"
    try:
        evaluate_testnet_preflight("TESTNET", True, "HEDGE", "NETTING", True, 0, 0, True)
    except ValueError as error:
        assert "HedgeModeMismatch" in str(error)
    else:
        raise AssertionError("position mode mismatch was accepted")


def test_pyo3_binding_returns_maker_only_quote():
    quote = compute_upstream_as_quotes(100.0, 0.0, 0.1, 0.2, 3_600_000, 1.5)
    assert quote[0] < 100.0 < quote[1]
    assert quote[2] is True
    assert quote[3] is False


def test_pyo3_binding_rejects_non_finite_input():
    try:
        compute_upstream_as_quotes(float("nan"), 0.0, 0.1, 0.2, 3_600_000, 1.5)
    except ValueError:
        return
    raise AssertionError("non-finite input was accepted")
