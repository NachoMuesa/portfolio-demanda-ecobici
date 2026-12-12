"""Reading the yearly EcoBici trip files, whose format changes every year, into daily trip counts."""

import zipfile
from pathlib import Path

import pandas as pd

from ecobici.datos import daily_counts, read_trips

FORMAT_2022 = (
    '"","X","Id_recorrido","duracion_recorrido","fecha_origen_recorrido","id_estacion_origen"\n'
    '"1",1,"13267975BAEcobici","2,610","2022-01-16 14:58:42","5BAEcobici"\n'
    '"2",2,"13268526BAEcobici","545","2022-01-16 23:59:59","7BAEcobici"\n'
    '"3",3,"13268527BAEcobici","300","2022-01-17 00:00:01","7BAEcobici"\n'
)
FORMAT_2024 = (
    "﻿id_recorrido,duracion_recorrido,fecha_origen_recorrido,id_estacion_origen\n"
    "20428222,568,2024-01-23 18:36:00,513\n"
    "20431744,1355,2024-01-23 22:41:20,460\n"
)
FORMAT_2026 = (
    "Id_recorrido,duracion_recorrido,fecha_origen_recorrido,id_estacion_origen\n"
    '32257531BAEcobici,"2,024",2026-11-30 23:59:03,87BAEcobici\n'
    '32257531BAEcobici,"2,024",2026-11-30 23:59:03,87BAEcobici\n'
)


def _zip(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / f"{name}.zip"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(f"{name}.csv", text.encode("utf-8"))
    return path


def test_read_trips_normalizes_every_yearly_format(tmp_path: Path) -> None:
    trips = pd.concat([read_trips(_zip(tmp_path, n, t)) for n, t in
                       [("a", FORMAT_2022), ("b", FORMAT_2024), ("c", FORMAT_2026)]])

    assert list(trips.columns) == ["id", "inicio", "duracion_s"]
    assert trips["id"].tolist()[:2] == ["13267975", "13268526"]
    assert "20428222" in trips["id"].tolist()
    assert trips["duracion_s"].tolist()[0] == 2610
    assert str(trips["inicio"].dtype).startswith("datetime64")


def test_daily_counts_count_each_trip_once_by_start_day(tmp_path: Path) -> None:
    trips = pd.concat([read_trips(_zip(tmp_path, n, t)) for n, t in
                       [("a", FORMAT_2022), ("c", FORMAT_2026)]])

    daily = daily_counts(trips)

    assert daily.to_dict("records") == [
        {"fecha": pd.Timestamp("2022-01-16"), "viajes": 2},
        {"fecha": pd.Timestamp("2022-01-17"), "viajes": 1},
        {"fecha": pd.Timestamp("2026-11-30"), "viajes": 1},  # the duplicated row counts once
    ]
