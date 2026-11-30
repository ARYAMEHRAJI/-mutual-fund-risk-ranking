import numpy as np
import pandas as pd

from backtest_validation import forward_return, metrics_at_date


def test_forward_return_uses_only_nav_on_or_before_target():
    dates = pd.to_datetime(["2024-01-31", "2024-02-29", "2024-03-01"]).to_numpy()
    values = np.array([100.0, 110.0, 999.0])

    result = forward_return(dates, values, pd.Timestamp("2024-01-31"), 1)

    assert result == 0.10


def test_forward_return_rejects_large_future_nav_jump():
    dates = pd.to_datetime(["2024-01-31", "2024-02-15", "2024-02-29"]).to_numpy()
    values = np.array([100.0, 180.0, 181.0])

    result = forward_return(dates, values, pd.Timestamp("2024-01-31"), 1)

    assert np.isnan(result)


def test_historical_metrics_ignore_nav_after_rebalance_date():
    dates = pd.bdate_range("2020-01-01", "2024-01-02")
    values = 100.0 * (1.0005 ** np.arange(len(dates)))
    as_of = pd.Timestamp("2023-12-29")

    base = pd.DataFrame({
        "scheme_code": "12345",
        "scheme_name": "Test Fund",
        "date": dates[dates <= as_of],
        "nav": values[:len(dates[dates <= as_of])],
    })
    with_future = pd.concat([
        base,
        pd.DataFrame({
            "scheme_code": ["12345"],
            "scheme_name": ["Test Fund"],
            "date": [pd.Timestamp("2024-01-02")],
            "nav": [999999.0],
        }),
    ], ignore_index=True)

    first = metrics_at_date(base, as_of, "Equity - Large Cap")
    second = metrics_at_date(with_future, as_of, "Equity - Large Cap")

    assert first is not None
    assert second is not None
    assert first["return_1y"] == second["return_1y"]
    assert first["return_3y"] == second["return_3y"]
    assert first["volatility"] == second["volatility"]
