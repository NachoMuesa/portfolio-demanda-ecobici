"""Forecast tomorrow's EcoBici trips: features, baselines, models, evaluation and explanation.

Usage: `python -m ecobici.modelo` (with `PYTHONPATH=src`) after `ecobici.datos` and `ecobici.clima`.
Splits by time (train / validation / test), picks the model on validation, measures it once on test and writes:
- `modelos/modelo.pkl`: the fitted model;
- `reportes/evaluacion.json`: metrics against the baselines, the explanation and the chosen metric's rationale;
- `reportes/predicciones.csv`: every test day with the actual trips and each forecast.
"""

from __future__ import annotations

import json
import pickle

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ecobici.datos import PROCESSED, ROOT

VALID_FROM = "2025-07-01"
TEST_FROM = "2026-01-01"
LAGS = [1, 7, 14, 21, 28]
CALENDAR = ["dia_semana", "feriado", "mes", "dia_anio_sin", "dia_anio_cos", "dias_desde_inicio"]
WEATHER = ["temp_max", "temp_min", "lluvia_mm", "viento_max_kmh"]
RECENT = ["viajes_ayer", "viajes_hace_7_dias", "viajes_hace_14_dias", "viajes_hace_21_dias", "viajes_hace_28_dias",
          "media_7_dias"]
FEATURES = CALENDAR + WEATHER + RECENT
# Plain-language groups for the explanation.
GROUPS = {"Clima del día": WEATHER, "Día de la semana y feriados": ["dia_semana", "feriado"],
          "Época del año": ["mes", "dia_anio_sin", "dia_anio_cos"], "Demanda de los días anteriores": RECENT,
          "Tendencia de largo plazo": ["dias_desde_inicio"]}
SEED = 0


def features(data: pd.DataFrame) -> pd.DataFrame:
    """Calendar, weather of the day and demand of previous days. Every lag looks only backwards; the first
    28 days, which lack that history, are dropped."""
    d = data.sort_values("fecha").reset_index(drop=True).copy()
    d["dia_semana"] = d["fecha"].dt.dayofweek
    d["mes"] = d["fecha"].dt.month
    angle = 2 * np.pi * d["fecha"].dt.dayofyear / 365.25
    d["dia_anio_sin"], d["dia_anio_cos"] = np.sin(angle), np.cos(angle)
    d["dias_desde_inicio"] = (d["fecha"] - d["fecha"].min()).dt.days
    names = {1: "viajes_ayer", 7: "viajes_hace_7_dias", 14: "viajes_hace_14_dias", 21: "viajes_hace_21_dias",
             28: "viajes_hace_28_dias"}
    for lag, name in names.items():
        d[name] = d["viajes"].shift(lag)
    d["media_7_dias"] = d["viajes"].shift(1).rolling(7).mean()
    return d.dropna(subset=list(names.values()) + ["media_7_dias"]).reset_index(drop=True)


def baseline_last_week(d: pd.DataFrame) -> pd.Series:
    """Same weekday last week."""
    return d["viajes_hace_7_dias"]


def baseline_mean_4_weeks(d: pd.DataFrame) -> pd.Series:
    """Average of the same weekday over the last four weeks."""
    return d[["viajes_hace_7_dias", "viajes_hace_14_dias", "viajes_hace_21_dias", "viajes_hace_28_dias"]].mean(axis=1)


def split(d: pd.DataFrame, valid_from: str = VALID_FROM, test_from: str = TEST_FROM):
    train = d[d["fecha"] < valid_from]
    valid = d[(d["fecha"] >= valid_from) & (d["fecha"] < test_from)]
    test = d[d["fecha"] >= test_from]
    return train, valid, test


def mae(y, p) -> float:
    return float(np.mean(np.abs(np.asarray(y, dtype=float) - np.asarray(p, dtype=float))))


def wape(y, p) -> float:
    y, p = np.asarray(y, dtype=float), np.asarray(p, dtype=float)
    return float(np.abs(y - p).sum() / y.sum())


class RelativeToRecentLevel:
    """Wraps a regressor to forecast the day relative to the recent level (the 4-week same-weekday average)
    instead of the raw count. Trees cannot extrapolate to demand levels they never saw; ratios they can."""

    def __init__(self, model) -> None:
        self.model = model

    @staticmethod
    def _level(X: pd.DataFrame) -> pd.Series:
        return baseline_mean_4_weeks(X)

    def _inputs(self, X: pd.DataFrame) -> pd.DataFrame:
        level = self._level(X)
        out = X[CALENDAR + WEATHER].drop(columns=["dias_desde_inicio"]).copy()
        for column in ["viajes_ayer", "viajes_hace_7_dias", "media_7_dias"]:
            out[f"{column}_rel"] = X[column] / level
        return out

    def fit(self, X: pd.DataFrame, y: pd.Series):
        self.model.fit(self._inputs(X), np.log(y / self._level(X)))
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return np.exp(self.model.predict(self._inputs(X))) * self._level(X).to_numpy()


def candidates() -> dict:
    linear = make_pipeline(
        ColumnTransformer([("dia", OneHotEncoder(handle_unknown="ignore"), ["dia_semana", "mes"])],
                          remainder=StandardScaler()),
        Ridge(alpha=1.0))
    boosting = HistGradientBoostingRegressor(learning_rate=0.05, max_iter=300, max_leaf_nodes=15, min_samples_leaf=20,
                                             l2_regularization=1.0, categorical_features=[0], random_state=SEED)
    return {"Regresión lineal (Ridge)": linear,
            "Gradient boosting relativo al nivel reciente": RelativeToRecentLevel(boosting)}


def group_importance(model, X: pd.DataFrame, y: pd.Series, repeats: int = 20) -> dict:
    """How much the error grows (trips/day) when a group of variables is shuffled: the bigger, the more it matters."""
    rng = np.random.default_rng(SEED)
    base = mae(y, model.predict(X))
    out = {}
    for name, columns in GROUPS.items():
        increases = []
        for _ in range(repeats):
            shuffled = X.copy()
            order = rng.permutation(len(X))
            shuffled[columns] = X[columns].to_numpy()[order]
            increases.append(mae(y, model.predict(shuffled)) - base)
        out[name] = round(float(np.mean(increases)), 1)
    return dict(sorted(out.items(), key=lambda kv: -kv[1]))


def what_if(model, X: pd.DataFrame) -> list[dict]:
    """Average change in forecast trips on the test days when one condition changes, everything else equal.
    No weekday scenarios: changing the weekday while keeping the previous days' demand of another weekday would
    describe days that cannot happen; the weekday's weight is shown by group_importance instead."""
    base = model.predict(X)
    scenarios = [
        ("Lluvia de 10 mm (frente a un día seco)", lambda f: f.assign(lluvia_mm=10.0), lambda f: f.assign(lluvia_mm=0.0)),
        ("Lluvia de 30 mm (frente a un día seco)", lambda f: f.assign(lluvia_mm=30.0), lambda f: f.assign(lluvia_mm=0.0)),
        ("Máxima de 12 °C (frente a 24 °C)", lambda f: f.assign(temp_max=12.0, temp_min=5.0), lambda f: f.assign(temp_max=24.0, temp_min=14.0)),
        ("Máxima de 35 °C (frente a 24 °C)", lambda f: f.assign(temp_max=35.0, temp_min=23.0), lambda f: f.assign(temp_max=24.0, temp_min=14.0)),
        ("Feriado (frente a día hábil)", lambda f: f.assign(feriado=1), lambda f: f.assign(feriado=0)),
    ]
    out = []
    for name, change, reference in scenarios:
        a, b = model.predict(change(X)), model.predict(reference(X))
        out.append({"escenario": name, "cambio_viajes": round(float(np.mean(a - b))),
                    "cambio_pct": round(float(np.mean(a - b) / np.mean(b) * 100), 1)})
    del base
    return out


def main() -> None:
    trips = pd.read_csv(PROCESSED / "viajes_diarios.csv", parse_dates=["fecha"])
    weather = pd.read_csv(PROCESSED / "clima_diario.csv", parse_dates=["fecha"])
    data = features(trips.merge(weather, on="fecha", how="inner"))
    train, valid, test = split(data)

    validation = {"Mismo día de la semana anterior": mae(valid["viajes"], baseline_last_week(valid)),
                  "Promedio de las 4 semanas anteriores": mae(valid["viajes"], baseline_mean_4_weeks(valid))}
    fitted = {}
    for name, model in candidates().items():
        model.fit(train[FEATURES], train["viajes"])
        fitted[name] = model
        validation[name] = mae(valid["viajes"], model.predict(valid[FEATURES]))
    chosen = min(fitted, key=lambda n: validation[n])

    # Refit the chosen model on train + validation, then touch the test period once.
    final = candidates()[chosen].fit(pd.concat([train, valid])[FEATURES], pd.concat([train, valid])["viajes"])
    forecasts = {"Mismo día de la semana anterior": baseline_last_week(test),
                 "Promedio de las 4 semanas anteriores": baseline_mean_4_weeks(test),
                 chosen: pd.Series(final.predict(test[FEATURES]), index=test.index)}
    results = [{"modelo": name, "mae": round(mae(test["viajes"], p), 1), "wape": round(wape(test["viajes"], p), 4)}
               for name, p in forecasts.items()]

    (ROOT / "modelos").mkdir(exist_ok=True)
    (ROOT / "reportes").mkdir(exist_ok=True)
    with (ROOT / "modelos" / "modelo.pkl").open("wb") as fh:
        pickle.dump({"modelo": final, "variables": FEATURES, "nombre": chosen}, fh)
    predictions = test[["fecha", "viajes", "feriado", "feriado_nombre"] + WEATHER].copy()
    for name, p in forecasts.items():
        predictions[name] = np.round(p.to_numpy())
    predictions.to_csv(ROOT / "reportes" / "predicciones.csv", index=False, date_format="%Y-%m-%d")
    report = {
        "periodos": {"entrenamiento": [str(train["fecha"].min().date()), str(train["fecha"].max().date())],
                     "validacion": [str(valid["fecha"].min().date()), str(valid["fecha"].max().date())],
                     "prueba": [str(test["fecha"].min().date()), str(test["fecha"].max().date())]},
        "metrica": "Error absoluto medio (MAE) en viajes por día; se informa también el WAPE (error total / viajes totales).",
        "validacion_mae": {k: round(v, 1) for k, v in validation.items()},
        "elegido": chosen,
        "prueba": results,
        "importancia_por_grupo": group_importance(final, test[FEATURES], test["viajes"]),
        "que_pasa_si": what_if(final, test[FEATURES]),
        "viajes_promedio_prueba": round(float(test["viajes"].mean())),
    }
    (ROOT / "reportes" / "evaluacion.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    # Run through the package module so pickled classes are recorded as ecobici.modelo.*, not __main__.*
    from ecobici import modelo

    modelo.main()
