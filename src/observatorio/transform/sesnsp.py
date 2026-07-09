"""Transformación SESNSP: formato ancho → tabla de hechos larga (tidy).

Decisiones de corrección centrales (ver ``docs/metodologia.md``):

- El encoding se toma del manifiesto del vintage; nunca se re-detecta.
- Esquema explícito, sin inferencia; los meses se leen como enteros anulables.
- 0-vs-null es un invariante validado contra ``data_cut``: las celdas hasta el
  corte deben venir pobladas y las posteriores vacías; cualquier violación
  detiene la transformación. Los null (meses aún no publicados) se excluyen de
  la tabla de hechos — son no-observaciones, no ceros. Los ceros se conservan
  como filas reales.
- La salida es determinista: orden de filas y de columnas fijos, de modo que
  el mismo vintage crudo produce siempre la misma tabla.
"""

import json
from dataclasses import dataclass
from pathlib import Path

import polars as pl

from observatorio.ingestion import base as ingestion_base
from observatorio.transform import crosswalk as crosswalk_mod
from observatorio.validate import sesnsp as validacion

SOURCE = "sesnsp/incidencia_municipal"
PROCESSED_ROOT = Path("data/processed")
CROSSWALK_PATH = Path("crosswalks/delitos.csv")
ANOMALIES_PATH = Path("crosswalks/anomalias_conocidas.csv")

MONTH_COLS = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]
_MONTH_NUM = {name: i + 1 for i, name in enumerate(MONTH_COLS)}

ID_COLS = [
    "Año", "Clave_Ent", "Entidad", "Cve. Municipio", "Municipio",
    "Bien jurídico afectado", "Tipo de delito", "Subtipo de delito", "Modalidad",
]
WIDE_COLUMNS = ID_COLS + MONTH_COLS

SCHEMA: dict[str, pl.DataType] = {
    "Año": pl.Int32,
    "Clave_Ent": pl.Int32,
    "Entidad": pl.String,
    "Cve. Municipio": pl.Int32,
    "Municipio": pl.String,
    "Bien jurídico afectado": pl.String,
    "Tipo de delito": pl.String,
    "Subtipo de delito": pl.String,
    "Modalidad": pl.String,
    **{m: pl.Int64 for m in MONTH_COLS},
}

_RENAME = {
    "Clave_Ent": "entidad_clave",
    "Entidad": "entidad",
    "Cve. Municipio": "municipio_clave",
    "Municipio": "municipio",
    "Bien jurídico afectado": "bien_juridico",
    "Tipo de delito": "tipo",
    "Subtipo de delito": "subtipo",
    "Modalidad": "modalidad",
}

FACT_COLUMNS = [
    "entidad_clave", "entidad", "municipio_clave", "municipio",
    "bien_juridico", "tipo", "subtipo", "modalidad",
    "fecha", "conteo", "data_cut", "vintage",
]
SORT_KEYS = [
    "entidad_clave", "municipio_clave",
    "bien_juridico", "tipo", "subtipo", "modalidad", "fecha",
]

_ENCODING_POLARS = {"latin-1": "latin1", "utf-8": "utf8"}


class SchemaChangedError(RuntimeError):
    """El archivo crudo no tiene las columnas esperadas: SESNSP cambió el esquema."""


@dataclass
class VintageInput:
    vintage: str
    directory: Path
    payload: Path
    manifest: dict


@dataclass
class TransformResult:
    vintage: str
    facts_path: Path
    facts_rows: int
    checks: list[validacion.Check]
    harmonized_path: Path | None
    advertencias: list[str]


def locate_vintage(raw_root: Path = ingestion_base.RAW_ROOT, vintage: str | None = None) -> VintageInput:
    source_dir = raw_root / SOURCE
    if vintage is not None:
        directory = source_dir / f"vintage={vintage}"
        if not directory.is_dir():
            raise FileNotFoundError(f"No existe {directory}")
    else:
        candidates = sorted(source_dir.glob("vintage=*"))
        if not candidates:
            raise FileNotFoundError(
                f"No hay vintages en {source_dir}; corre `observatorio ingest sesnsp` primero."
            )
        directory = candidates[-1]
    manifest = json.loads((directory / ingestion_base.MANIFEST_NAME).read_text(encoding="utf-8"))
    return VintageInput(
        vintage=manifest["vintage"],
        directory=directory,
        payload=directory / manifest["filename"],
        manifest=manifest,
    )


def read_wide(payload: Path, encoding: str) -> pl.DataFrame:
    """Lee el CSV ancho con esquema explícito, tras verificar el header.

    El esquema se aplica posicionalmente, así que primero se compara el header
    real (decodificado con el encoding del manifiesto) contra las columnas
    esperadas: si SESNSP renombra o reordena columnas, fallar aquí, fuerte,
    antes de asignar nombres equivocados en silencio.
    """
    with payload.open("rb") as fh:
        header = fh.readline().decode(encoding).rstrip("\r\n").split(",")
    if header != WIDE_COLUMNS:
        raise SchemaChangedError(
            f"Header inesperado en {payload.name}: {header!r}. "
            f"Se esperaba {WIDE_COLUMNS!r}. Revisa si SESNSP cambió el esquema."
        )
    return pl.read_csv(payload, encoding=_ENCODING_POLARS[encoding], schema=SCHEMA)


def to_long(wide: pl.DataFrame) -> pl.DataFrame:
    """Despivotea los 12 meses a filas, conservando los null para validación."""
    return (
        wide.unpivot(on=MONTH_COLS, index=ID_COLS, variable_name="mes_nombre", value_name="conteo")
        .with_columns(pl.col("mes_nombre").replace_strict(_MONTH_NUM).alias("mes"))
        .drop("mes_nombre")
    )


def build_facts(long_nulls: pl.DataFrame, data_cut: str, vintage: str) -> pl.DataFrame:
    """Tabla de hechos: sin null (no-observaciones), con ceros, orden fijo."""
    return (
        long_nulls.filter(pl.col("conteo").is_not_null())
        .with_columns(
            fecha=pl.date(pl.col("Año"), pl.col("mes"), 1),
            data_cut=pl.lit(data_cut),
            vintage=pl.lit(vintage),
        )
        .rename(_RENAME)
        .select(FACT_COLUMNS)
        .sort(SORT_KEYS)
    )


def transform_vintage(
    vintage: str | None = None,
    raw_root: Path = ingestion_base.RAW_ROOT,
    processed_root: Path = PROCESSED_ROOT,
    crosswalk_path: Path = CROSSWALK_PATH,
    anomalies_path: Path = ANOMALIES_PATH,
) -> TransformResult:
    vin = locate_vintage(raw_root, vintage)
    data_cut = vin.manifest.get("data_cut")
    encoding = vin.manifest.get("encoding_detected")
    if not data_cut or not encoding:
        raise RuntimeError(
            f"El manifiesto {vin.directory / ingestion_base.MANIFEST_NAME} no registra "
            "data_cut y/o encoding_detected; complétalo antes de transformar."
        )

    wide = read_wide(vin.payload, encoding)
    long_nulls = to_long(wide)
    facts = build_facts(long_nulls, data_cut, vin.vintage)

    known_anomalies = validacion.load_known_anomalies(anomalies_path)
    checks = validacion.run_checks(
        wide, long_nulls, facts, data_cut, MONTH_COLS, known_anomalies=known_anomalies
    )
    validacion.ensure_all_ok(checks)

    out_dir = processed_root / SOURCE / f"vintage={vin.vintage}"
    out_dir.mkdir(parents=True, exist_ok=True)
    facts_path = out_dir / "incidencia_municipal.parquet"
    facts.write_parquet(facts_path)

    harmonized_path: Path | None = None
    advertencias: list[str] = []
    conocidos, _ = validacion.match_known_negatives(facts, known_anomalies)
    for fila in conocidos.to_dicts():
        advertencias.append(
            f"Anomalía conocida conservada tal cual: {fila['anio']}-{fila['mes']:02d} "
            f"{fila['municipio']} ({fila['municipio_clave']}), {fila['subtipo']} — "
            f"conteo {fila['conteo']} (observada en corte {fila['data_cut_observado']}; "
            "ver crosswalks/anomalias_conocidas.csv)"
        )
    cw = crosswalk_mod.load_crosswalk(crosswalk_path)
    resultado = crosswalk_mod.harmonize(facts, cw) if cw is not None else None
    if resultado is not None:
        harmonized_path = out_dir / "incidencia_armonizada.parquet"
        resultado.table.write_parquet(harmonized_path)
        advertencias.extend(resultado.advertencias)

    return TransformResult(
        vintage=vin.vintage,
        facts_path=facts_path,
        facts_rows=facts.height,
        checks=checks,
        harmonized_path=harmonized_path,
        advertencias=advertencias,
    )
