"""Where the 2026 forecast fails: error by rain, holiday, month and day.

Reads reportes/predicciones.csv (one row per day of the test period) and
reportes/evaluacion.json, and writes reportes/donde_falla.json. Nothing is
retrained: every figure is recomputed from the published predictions.

Usage: python scripts/donde_falla.py
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
PREDICTIONS = ROOT / "reportes" / "predicciones.csv"
EVALUATION = ROOT / "reportes" / "evaluacion.json"
WEATHER = ROOT / "data" / "processed" / "clima_diario.csv"
OUTPUT = ROOT / "reportes" / "donde_falla.json"

MODEL = "Gradient boosting relativo al nivel reciente"
BASELINE = "Promedio de las 4 semanas anteriores"
RIDGE = "Regresión lineal (Ridge)"
HEAVY_RAIN_MM = 10.0
DRY_MM = 1.0
TOP_ERRORS = 6


def _error_summary(days: pd.DataFrame) -> dict:
    """MAE and WAPE of the model and of the baseline over a set of days."""
    trips = days["viajes"].sum()
    return {
        "dias": int(len(days)),
        "mae_modelo": round(float(days["e"].mean()), 1),
        "wape_modelo": round(float(days["e"].sum() / trips), 4),
        "mae_referencia": round(float(days["eb"].mean()), 1),
        "wape_referencia": round(float(days["eb"].sum() / trips), 4),
    }


def _mean_change_vs_same_weekday(days: pd.DataFrame, comparison: pd.DataFrame) -> float:
    """Mean of (trips / mean trips of comparison days on the same weekday - 1)."""
    typical = comparison.groupby(comparison["fecha"].dt.day_of_week)["viajes"].mean()
    ratios = days["viajes"] / days["fecha"].dt.day_of_week.map(typical) - 1
    return round(float(ratios.mean()), 4)


def compute(predictions: Path = PREDICTIONS, evaluation: Path = EVALUATION,
            weather: Path = WEATHER) -> dict:
    """Recompute every published 'where it fails' figure from the predictions."""
    d = pd.read_csv(predictions, parse_dates=["fecha"])
    d["e"] = (d["viajes"] - d[MODEL]).abs()
    d["eb"] = (d["viajes"] - d[BASELINE]).abs()

    rainy = d[d["lluvia_mm"] >= HEAVY_RAIN_MM]
    holidays = d[d["feriado"] == 1]
    regular = d[d["feriado"] == 0]
    weekday_holidays = holidays[holidays["fecha"].dt.day_of_week < 5]

    by_month = []
    for month, days in d.groupby(d["fecha"].dt.month):
        by_month.append({"mes": int(month), **_error_summary(days),
                         "modelo_gana_en_mae": bool(days["e"].mean() < days["eb"].mean())})

    worst = d.sort_values("e", ascending=False).head(TOP_ERRORS)
    worst_days = [{
        "fecha": row.fecha.strftime("%Y-%m-%d"),
        "viajes": int(row.viajes),
        "pronostico": int(round(row[MODEL])),
        "error": int(round(row.e)),
        "lluvia_mm": float(row.lluvia_mm),
        "feriado": bool(row.feriado),
        "lluvia_fuerte": bool(row.lluvia_mm >= HEAVY_RAIN_MM),
    } for _, row in worst.iterrows()]
    plain = d[(d["lluvia_mm"] < HEAVY_RAIN_MM) & (d["feriado"] == 0)].sort_values("e", ascending=False).iloc[0]

    rainy_regular = rainy[rainy["feriado"] == 0]
    dry_regular = regular[regular["lluvia_mm"] < DRY_MM]

    result = {
        "fuente": "reportes/predicciones.csv",
        "periodo": [d["fecha"].min().strftime("%Y-%m-%d"), d["fecha"].max().strftime("%Y-%m-%d")],
        "modelo": MODEL,
        "referencia": BASELINE,
        "total": _error_summary(d),
        "mejora_sobre_referencia": round(float(1 - d["e"].sum() / d["eb"].sum()), 4),
        "dias_referencia_con_menos_error": {
            "dias": int((d["eb"] < d["e"]).sum()),
            "de": int(len(d)),
            "proporcion": round(float((d["eb"] < d["e"]).mean()), 4),
        },
        "por_mes": by_month,
        "meses_en_que_el_modelo_gana_en_mae": int(sum(m["modelo_gana_en_mae"] for m in by_month)),
        "lluvia_fuerte": {"umbral_mm": HEAVY_RAIN_MM, **_error_summary(rainy)},
        "resto_de_los_dias": _error_summary(d[d["lluvia_mm"] < HEAVY_RAIN_MM]),
        "feriados": _error_summary(holidays),
        "mayores_errores": worst_days,
        "mayores_errores_con_lluvia_fuerte": int(sum(day["lluvia_fuerte"] for day in worst_days)),
        "mayor_error_sin_lluvia_fuerte_ni_feriado": {
            "fecha": plain.fecha.strftime("%Y-%m-%d"),
            "viajes": int(plain.viajes),
            "pronostico": int(round(plain[MODEL])),
            "lluvia_mm": float(plain.lluvia_mm),
        },
        # Descriptive comparisons on observed trips: no other variable is controlled.
        "observado": {
            "nota": "Comparaciones descriptivas, sin controlar otras variables.",
            "feriados_vs_no_feriados_mismo_dia_de_semana": {
                "feriados": int(len(holidays)),
                "cambio_promedio": _mean_change_vs_same_weekday(holidays, regular),
                "feriados_de_lunes_a_viernes": int(len(weekday_holidays)),
                "cambio_promedio_lunes_a_viernes": _mean_change_vs_same_weekday(weekday_holidays, regular),
            },
            "lluvia_fuerte_vs_dias_secos_mismo_dia_de_semana": {
                "dias_con_lluvia_fuerte_sin_feriados": int(len(rainy_regular)),
                "dias_con_lluvia_fuerte_que_son_feriado": int(len(rainy) - len(rainy_regular)),
                "umbral_seco_mm": DRY_MM,
                "dias_secos_sin_feriados": int(len(dry_regular)),
                "cambio_promedio": _mean_change_vs_same_weekday(rainy_regular, dry_regular),
            },
        },
    }

    if evaluation.exists():
        report = json.loads(evaluation.read_text(encoding="utf-8"))
        result["segun_el_modelo"] = {
            "nota": "Cambio del pronóstico (reportes/evaluacion.json, que_pasa_si), no una medición directa.",
            "que_pasa_si": report["que_pasa_si"],
        }
        result["validacion_mae"] = {
            "ridge": report["validacion_mae"][RIDGE],
            "modelo_elegido": report["validacion_mae"][MODEL],
            "nota": "Ridge no tiene resultado en prueba.",
        }
        # Heavy-rain days the model saw while training, to check how rare they are.
        if weather.exists():
            start, end = report["periodos"]["entrenamiento"]
            climate = pd.read_csv(weather, parse_dates=["fecha"])
            training = climate[(climate["fecha"] >= start) & (climate["fecha"] <= end)]
            result["lluvia_fuerte_en_entrenamiento"] = {
                "periodo": [start, end],
                "dias": int(len(training)),
                "dias_con_lluvia_fuerte": int((training["lluvia_mm"] >= HEAVY_RAIN_MM).sum()),
            }
    return result


def main() -> None:
    result = compute()
    OUTPUT.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    total, rain, rest = result["total"], result["lluvia_fuerte"], result["resto_de_los_dias"]
    worse = result["dias_referencia_con_menos_error"]
    print(f"MAE modelo {total['mae_modelo']} | WAPE {total['wape_modelo']:.1%} | "
          f"MAE referencia {total['mae_referencia']} | mejora {result['mejora_sobre_referencia']:.1%}")
    print(f"Referencia con menos error: {worse['dias']} de {worse['de']} ({worse['proporcion']:.0%})")
    print(f"Lluvia >= 10 mm: {rain['dias']} dias, WAPE {rain['wape_modelo']:.1%} | "
          f"resto: {rest['dias']} dias, WAPE {rest['wape_modelo']:.1%}")
    print(f"Mayores errores con lluvia fuerte: {result['mayores_errores_con_lluvia_fuerte']} de {TOP_ERRORS}")
    print(f"Guardado en {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
