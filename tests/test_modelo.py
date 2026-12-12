"""Features without leakage, baselines and metrics for the daily demand forecast."""

import numpy as np
import pandas as pd

from ecobici.modelo import baseline_last_week, baseline_mean_4_weeks, features, mae, split, wape


def _series(days: int = 60) -> pd.DataFrame:
    dates = pd.date_range("2025-01-01", periods=days, freq="D")
    trips = pd.DataFrame({"fecha": dates, "viajes": np.arange(days) * 10 + 1000})
    weather = pd.DataFrame({"fecha": dates, "temp_max": 25.0, "temp_min": 15.0, "lluvia_mm": 0.0,
                            "viento_max_kmh": 10.0, "feriado": 0, "feriado_nombre": ""})
    return trips.merge(weather, on="fecha")


def test_features_only_use_days_before_the_forecast_day() -> None:
    data = features(_series())
    row = data.set_index("fecha").loc["2025-02-10"]

    assert row["viajes_hace_7_dias"] == 1000 + (40 - 7) * 10
    assert row["viajes_ayer"] == 1000 + 39 * 10
    assert row["media_7_dias"] == np.mean([1000 + i * 10 for i in range(33, 40)])
    assert data["viajes_hace_7_dias"].notna().all()  # the first days without history are dropped


def test_baselines_repeat_recent_same_weekdays() -> None:
    data = features(_series())

    assert (baseline_last_week(data) == data["viajes_hace_7_dias"]).all()
    expected = data[["viajes_hace_7_dias", "viajes_hace_14_dias", "viajes_hace_21_dias", "viajes_hace_28_dias"]].mean(axis=1)
    assert np.allclose(baseline_mean_4_weeks(data), expected)


def test_split_is_chronological_and_disjoint() -> None:
    data = features(_series(400).assign(fecha=lambda d: d["fecha"] + pd.Timedelta(days=0)))
    train, valid, test = split(data, valid_from="2025-08-01", test_from="2025-11-01")

    assert train["fecha"].max() < valid["fecha"].min() <= valid["fecha"].max() < test["fecha"].min()
    assert len(train) + len(valid) + len(test) == len(data)


def test_metrics() -> None:
    y, p = np.array([100.0, 200.0, 300.0]), np.array([110.0, 180.0, 300.0])

    assert mae(y, p) == 10.0
    assert wape(y, p) == 30.0 / 600.0


def test_scenario_grid_varies_rain_temperature_and_holiday() -> None:
    from ecobici.sitio import RAIN, TEMP_MAX, scenario_grid

    class Echo:
        """Returns rain * 100 + max temperature + holiday * 10000, to check the grid layout."""
        def predict(self, X):
            return X["lluvia_mm"] * 100 + X["temp_max"] + X["feriado"] * 10000

    row = features(_series()).iloc[[-1]]
    grid = scenario_grid(Echo(), row)

    assert len(grid) == 2 and len(grid[0]) == len(RAIN) and len(grid[0][0]) == len(TEMP_MAX)
    assert grid[0][3][2] == RAIN[3] * 100 + TEMP_MAX[2]
    assert grid[1][0][0] == 10000 + TEMP_MAX[0]
