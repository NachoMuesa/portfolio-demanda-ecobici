"""Build the static demo for GitHub Pages: results, explanation and a "try the model" panel.

Usage: `python -m ecobici.sitio [--out site]` after `python -m ecobici.modelo`.
The page has no server: for every test day the model's forecast is precomputed over a grid of rain,
maximum temperature and holiday, and the page interpolates on that grid.
"""

from __future__ import annotations

import argparse
import json
import pickle
import shutil
from pathlib import Path

import numpy as np
import pandas as pd

from ecobici.datos import PROCESSED, ROOT
from ecobici.modelo import features, split

WEB = ROOT / "web"
RAIN = [0, 2, 5, 10, 20, 30, 40]
TEMP_MAX = [6, 10, 14, 18, 22, 26, 30, 34, 38]


def scenario_grid(model, row: pd.DataFrame) -> list:
    """Forecasts for one day: [holiday 0/1][rain][max temperature]. The day's min-max gap is kept."""
    gap = float(row["temp_max"].iloc[0] - row["temp_min"].iloc[0])
    grid = []
    for holiday in (0, 1):
        variants = [row.assign(feriado=holiday, lluvia_mm=float(r), temp_max=float(t), temp_min=float(t) - gap)
                    for r in RAIN for t in TEMP_MAX]
        values = np.asarray(model.predict(pd.concat(variants, ignore_index=True)), dtype=float)
        grid.append(np.round(values).astype(int).reshape(len(RAIN), len(TEMP_MAX)).tolist())
    return grid


def write_site(out: Path) -> Path:
    with (ROOT / "modelos" / "modelo.pkl").open("rb") as fh:
        saved = pickle.load(fh)
    model = saved["modelo"]
    report = json.loads((ROOT / "reportes" / "evaluacion.json").read_text(encoding="utf-8"))
    predictions = pd.read_csv(ROOT / "reportes" / "predicciones.csv", parse_dates=["fecha"])
    source = json.loads((PROCESSED / "fuente.json").read_text(encoding="utf-8"))
    trips = pd.read_csv(PROCESSED / "viajes_diarios.csv", parse_dates=["fecha"])
    weather = pd.read_csv(PROCESSED / "clima_diario.csv", parse_dates=["fecha"])
    _, _, test = split(features(trips.merge(weather, on="fecha")))

    chosen = saved["nombre"]
    days = []
    for _, p in predictions.iterrows():
        row = test[test["fecha"] == p["fecha"]]
        days.append({
            "fecha": p["fecha"].strftime("%Y-%m-%d"), "viajes": int(p["viajes"]), "pronostico": int(p[chosen]),
            "base": int(p["Promedio de las 4 semanas anteriores"]), "feriado": int(p["feriado"]),
            "feriado_nombre": p["feriado_nombre"] if isinstance(p["feriado_nombre"], str) else "",
            "temp_max": round(float(p["temp_max"]), 1), "temp_min": round(float(p["temp_min"]), 1),
            "lluvia_mm": round(float(p["lluvia_mm"]), 1), "grilla": scenario_grid(model, row[saved["variables"]]),
        })
    data = {"modelo": chosen, "reporte": report, "dias": days, "grilla": {"lluvia_mm": RAIN, "temp_max": TEMP_MAX},
            "fuente": {k: source[k] for k in ("dataset", "licencia", "desde", "hasta", "viajes_unicos")},
            "clima": {k: source["clima"][k] for k in ("fuente", "licencia")}}

    for child in out.glob("*") if out.exists() else []:
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    shutil.copytree(WEB, out, dirs_exist_ok=True)
    (out / "datos.json").write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    shutil.copy2(ROOT / "reportes" / "predicciones.csv", out / "predicciones.csv")
    return out


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "site")
    args = parser.parse_args()
    print(f"Sitio estático en {write_site(args.out)}")


if __name__ == "__main__":
    main()
