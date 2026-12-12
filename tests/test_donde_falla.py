"""Headline 'where it fails' figures are reproduced from the published predictions."""

import importlib.util
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "donde_falla.py"


def _load_script():
    spec = importlib.util.spec_from_file_location("donde_falla", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_headline_figures_come_from_the_predictions_csv() -> None:
    result = _load_script().compute()

    assert result["total"]["dias"] == 334
    assert round(result["total"]["mae_modelo"]) == 802
    assert round(result["total"]["mae_referencia"]) == 1545
    assert result["dias_referencia_con_menos_error"]["dias"] == 103
    assert result["dias_referencia_con_menos_error"]["de"] == 334
    assert result["lluvia_fuerte"]["dias"] == 25
    assert round(result["lluvia_fuerte"]["wape_modelo"] * 100, 1) == 29.0
    assert round(result["resto_de_los_dias"]["wape_modelo"] * 100, 1) == 8.4
    assert len(result["mayores_errores"]) == 6
    assert result["mayores_errores_con_lluvia_fuerte"] == 5
