"""Daily weather for Buenos Aires (Open-Meteo historical archive, CC BY 4.0) and the holiday calendar.

Usage: `python -m ecobici.clima` (with `PYTHONPATH=src`) after `python -m ecobici.datos`.
Writes `data/processed/clima_diario.csv` for the same dates as the trips, plus its provenance in `fuente.json`.
"""

from __future__ import annotations

import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone

import holidays
import pandas as pd

from ecobici.datos import PROCESSED

ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
# Obelisco, Buenos Aires: the city is small enough for one point to describe the day's weather.
LATITUDE, LONGITUDE = -34.6037, -58.3816
VARIABLES = {"temperature_2m_max": "temp_max", "temperature_2m_min": "temp_min",
             "precipitation_sum": "lluvia_mm", "wind_speed_10m_max": "viento_max_kmh"}


def weather_url(start: str, end: str) -> str:
    query = {"latitude": LATITUDE, "longitude": LONGITUDE, "start_date": start, "end_date": end,
             "daily": ",".join(VARIABLES), "timezone": "America/Argentina/Buenos_Aires"}
    return f"{ARCHIVE}?{urllib.parse.urlencode(query)}"


def parse_weather(payload: dict) -> pd.DataFrame:
    daily = payload["daily"]
    frame = pd.DataFrame({"fecha": pd.to_datetime(daily["time"]), **{name: daily[key] for key, name in VARIABLES.items()}})
    return frame


def holiday_flags(dates: pd.Series) -> pd.DataFrame:
    """1 on national holidays and non-working days (Argentina), with the holiday's name."""
    calendar = holidays.country_holidays("AR", years=sorted({d.year for d in dates}))
    names = [calendar.get(d.date(), "") for d in dates]
    return pd.DataFrame({"fecha": dates.values, "feriado": [int(bool(n)) for n in names], "feriado_nombre": names})


def build(processed=PROCESSED) -> pd.DataFrame:
    trips = pd.read_csv(processed / "viajes_diarios.csv", parse_dates=["fecha"])
    start, end = str(trips["fecha"].min().date()), str(trips["fecha"].max().date())
    url = weather_url(start, end)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "portfolio research"}), timeout=120) as r:
        weather = parse_weather(json.load(r))
    weather = weather.merge(holiday_flags(weather["fecha"]), on="fecha")
    weather.to_csv(processed / "clima_diario.csv", index=False, date_format="%Y-%m-%d")

    meta_path = processed / "fuente.json"
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    meta["clima"] = {"fuente": "Open-Meteo, archivo histórico (reanálisis ERA5 y modelos)", "url": url,
                     "licencia": "CC BY 4.0, uso no comercial gratuito", "punto": [LATITUDE, LONGITUDE],
                     "descargado": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "dias": len(weather), "dias_sin_dato": int(weather[list(VARIABLES.values())].isna().any(axis=1).sum())}
    meta["feriados"] = {"fuente": "biblioteca holidays (MIT), calendario de Argentina", "dias": int(weather["feriado"].sum())}
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return weather


def main() -> None:
    weather = build()
    print(f"{len(weather)} días de clima; {int(weather['feriado'].sum())} feriados; "
          f"días sin dato: {int(weather.drop(columns=['feriado_nombre']).isna().any(axis=1).sum())}")


if __name__ == "__main__":
    main()
