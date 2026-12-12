"""Download the EcoBici trip files and turn them into one row per day with the number of trips.

Usage: `python -m ecobici.datos [--offline]` (with `PYTHONPATH=src`).
Writes `data/processed/viajes_diarios.csv` and `data/processed/fuente.json` (URL, date, SHA-256 per file).
The yearly files change format (index columns, quoting, BOM, id suffix, thousands separator), so only three
columns are read and normalized: trip id, start time and duration.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
BASE = "https://cdn.buenosaires.gob.ar/datosabiertos/datasets/transporte-y-obras-publicas/bicicletas-publicas/"
YEARS = [2022, 2023, 2024, 2025, 2026]
DATASET = "https://data.buenosaires.gob.ar/dataset/bicicletas-publicas"
LICENSE = "CC-BY-2.5-AR"
COLUMNS = {"id_recorrido": "id", "fecha_origen_recorrido": "inicio", "duracion_recorrido": "duracion_s"}
CHUNK = 1_000_000


def _name(column: str) -> str:
    return column.lstrip("﻿").strip().lower()


def read_trips(path: Path) -> pd.DataFrame:
    """Trip id (without the "BAEcobici" suffix), start time and duration in seconds, from one yearly zip."""
    parts = []
    with zipfile.ZipFile(path) as zf:
        member = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
        with zf.open(member) as fh:
            reader = pd.read_csv(fh, usecols=lambda c: _name(c) in COLUMNS, dtype=str, chunksize=CHUNK,
                                 encoding="utf-8-sig")
            for chunk in reader:
                chunk = chunk.rename(columns=lambda c: COLUMNS[_name(c)])[list(COLUMNS.values())]
                chunk["id"] = chunk["id"].str.replace("BAEcobici", "", regex=False).str.strip()
                chunk["inicio"] = pd.to_datetime(chunk["inicio"], format="%Y-%m-%d %H:%M:%S", errors="coerce")
                chunk["duracion_s"] = pd.to_numeric(chunk["duracion_s"].str.replace(",", "", regex=False),
                                                    errors="coerce")
                parts.append(chunk)
    return pd.concat(parts, ignore_index=True)


def daily_counts(trips: pd.DataFrame) -> pd.DataFrame:
    """Trips per start day. A trip listed twice (same id) counts once; rows without a start time are dropped."""
    unique = trips.dropna(subset=["inicio"]).drop_duplicates(subset="id")
    daily = unique.groupby(unique["inicio"].dt.normalize()).size().rename("viajes").reset_index()
    return daily.rename(columns={"inicio": "fecha"}).sort_values("fecha", ignore_index=True)


def download(year: int, raw: Path = RAW) -> dict:
    raw.mkdir(parents=True, exist_ok=True)
    url = f"{BASE}recorridos-realizados-{year}.zip"
    path = raw / f"recorridos-{year}.zip"
    partial = path.with_suffix(".part")
    headers = partial.with_suffix(".headers")
    # The city's CDN answers 503 to Python's HTTP client (any User-Agent) but serves curl, so curl downloads.
    subprocess.run(["curl", "-fsSL", "--retry", "3", "-D", str(headers), "-o", str(partial), url], check=True)
    last_modified = next((line.split(":", 1)[1].strip() for line in headers.read_text(encoding="latin-1").splitlines()
                          if line.lower().startswith("last-modified:")), None)
    headers.unlink()
    partial.replace(path)  # only a complete download replaces the previous file
    return {"anio": year, "url": url, "last_modified": last_modified,
            "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}


def build(offline: bool = False, raw: Path = RAW, processed: Path = PROCESSED) -> pd.DataFrame:
    processed.mkdir(parents=True, exist_ok=True)
    meta_path = processed / "fuente.json"
    previous = {m["anio"]: m for m in json.loads(meta_path.read_text(encoding="utf-8"))["archivos"]} if meta_path.exists() else {}
    files, trips = [], []
    for year in YEARS:
        meta = previous.get(year, {"anio": year, "url": f"{BASE}recorridos-realizados-{year}.zip"}) if offline else download(year, raw)
        path = raw / f"recorridos-{year}.zip"
        year_trips = read_trips(path)
        files.append({**meta, "bytes": path.stat().st_size,
                      "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "filas": len(year_trips)})
        trips.append(year_trips)
    all_trips = pd.concat(trips, ignore_index=True)
    daily = daily_counts(all_trips)
    daily.to_csv(processed / "viajes_diarios.csv", index=False, date_format="%Y-%m-%d")
    meta = {"dataset": DATASET, "licencia": LICENSE, "archivos": files,
            "filas_leidas": len(all_trips), "viajes_unicos": int(daily["viajes"].sum()),
            "sin_fecha": int(all_trips["inicio"].isna().sum()),
            "duplicados": int(len(all_trips.dropna(subset=["inicio"])) - daily["viajes"].sum()),
            "desde": str(daily["fecha"].min().date()), "hasta": str(daily["fecha"].max().date())}
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return daily


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", help="reuse the zips already in data/raw")
    args = parser.parse_args()
    daily = build(offline=args.offline)
    meta = json.loads((PROCESSED / "fuente.json").read_text(encoding="utf-8"))
    print(f"{len(daily)} días, {meta['viajes_unicos']:,} viajes ({meta['desde']} a {meta['hasta']}); "
          f"sin fecha {meta['sin_fecha']:,}, duplicados {meta['duplicados']:,}")


if __name__ == "__main__":
    main()
