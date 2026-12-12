"""Weather parsing and holiday flags."""

import pandas as pd

from ecobici.clima import holiday_flags, parse_weather, weather_url


def test_parse_weather_renames_open_meteo_daily_fields() -> None:
    payload = {"daily": {"time": ["2024-01-01", "2024-01-02"], "temperature_2m_max": [31.2, 28.0],
                         "temperature_2m_min": [20.1, 19.5], "precipitation_sum": [0.0, 12.4],
                         "wind_speed_10m_max": [18.0, 25.3]}}

    weather = parse_weather(payload)

    assert list(weather.columns) == ["fecha", "temp_max", "temp_min", "lluvia_mm", "viento_max_kmh"]
    assert weather.loc[1, "lluvia_mm"] == 12.4
    assert weather.loc[0, "fecha"] == pd.Timestamp("2024-01-01")


def test_holiday_flags_mark_argentine_holidays() -> None:
    flags = holiday_flags(pd.Series(pd.to_datetime(["2024-05-25", "2024-05-27", "2024-07-09"])))

    assert flags["feriado"].tolist() == [1, 0, 1]
    assert flags.loc[0, "feriado_nombre"] != ""


def test_weather_url_requests_buenos_aires_daily_variables() -> None:
    url = weather_url("2022-01-01", "2026-11-30")

    assert "latitude=-34.6037" in url and "start_date=2022-01-01" in url and "precipitation_sum" in url
