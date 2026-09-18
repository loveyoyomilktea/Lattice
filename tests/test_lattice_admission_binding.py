from lattice_py import admit_quote, projected_portfolio_exposure


def test_pyo3_admission_accepts_valid_passive_quote():
    result = admit_quote(
        "BTCUSDT-PERP.BINANCE",
        100.0,
        0.001,
        True,
        False,
        0.0,
        0.0,
        0.0,
        100.0,
        1.0,
        1.0,
        8.0,
        2.0,
        1.0,
        3.0,
    )
    assert result == "allowed"


def test_pyo3_admission_rejects_negative_edge():
    result = admit_quote(
        "BTCUSDT-PERP.BINANCE",
        100.0,
        0.001,
        True,
        False,
        0.0,
        0.0,
        0.0,
        100.0,
        1.0,
        1.0,
        2.0,
        2.0,
        0.5,
        1.0,
    )
    assert result == "economics_rejected"


def test_pyo3_portfolio_risk_keeps_gross_limit_when_net_is_hedged():
    result = projected_portfolio_exposure(
        [
            (0.0, 0.0, 0.0, 0.02, True, 100.0),
            (0.0, 0.0, 0.0, 0.02, False, 100.0),
        ],
        3.0,
        0.01,
    )
    assert result == ("grossnotionalexceeded", 0.0, 0.0)
