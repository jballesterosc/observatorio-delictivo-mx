from datetime import date

import polars as pl
import pytest

from observatorio.ingestion import base as ingestion_base
from observatorio.transform import crosswalk as cw
from observatorio.transform import sesnsp as t
from observatorio.validate import sesnsp as v

CUT = "2025-02"  # corte intra-anual: Enero y Febrero publicados, el resto no


def _row(municipio_clave, municipio, tipo, subtipo, enero, febrero):
    fila = {
        "Año": 2025,
        "Clave_Ent": 1,
        "Entidad": "Aguascalientes",
        "Cve. Municipio": municipio_clave,
        "Municipio": municipio,
        "Bien jurídico afectado": "La vida y la Integridad corporal",
        "Tipo de delito": tipo,
        "Subtipo de delito": subtipo,
        "Modalidad": "Con arma de fuego",
        "Enero": enero,
        "Febrero": febrero,
    }
    fila.update({m: None for m in t.MONTH_COLS[2:]})
    return fila


@pytest.fixture
def wide():
    return pl.DataFrame(
        [
            _row(1001, "Aguascalientes", "Homicidio", "Homicidio doloso", 3, 0),
            _row(1001, "Aguascalientes", "Homicidio", "Homicidio culposo", 2, 5),
            _row(1002, "Asientos", "Homicidio", "Homicidio doloso", 0, 0),
        ],
        schema=t.SCHEMA,
    )


@pytest.fixture
def long_nulls(wide):
    return t.to_long(wide)


@pytest.fixture
def facts(long_nulls):
    return t.build_facts(long_nulls, CUT, "2026-07-09")


def test_to_long_preserves_nulls(wide, long_nulls):
    assert long_nulls.height == wide.height * 12
    assert long_nulls["conteo"].null_count() == wide.height * 10  # 10 meses sin publicar


def test_facts_keep_zeros_drop_nulls(facts):
    # 3 filas × 2 meses publicados = 6 hechos; los ceros son filas reales
    assert facts.height == 6
    assert facts.filter(pl.col("conteo") == 0).height == 3
    assert facts["fecha"].max() == date(2025, 2, 1)  # nada después del corte


def test_run_checks_pass(wide, long_nulls, facts):
    checks = v.run_checks(wide, long_nulls, facts, CUT, t.MONTH_COLS)
    assert all(c.ok for c in checks), [c for c in checks if not c.ok]


def _check(checks, nombre):
    return next(c for c in checks if c.nombre == nombre)


def test_null_policy_detects_value_after_cut(wide):
    wide_mal = wide.with_row_index().with_columns(
        pl.when(pl.col("index") == 0).then(7).otherwise(pl.col("Marzo")).alias("Marzo")
    ).drop("index")
    long_mal = t.to_long(wide_mal)
    facts_mal = t.build_facts(long_mal, CUT, "2026-07-09")
    checks = v.run_checks(wide_mal, long_mal, facts_mal, CUT, t.MONTH_COLS)
    assert not _check(checks, "política 0-vs-null").ok
    with pytest.raises(v.ValidationError):
        v.ensure_all_ok(checks)


def test_null_policy_detects_null_before_cut(wide):
    wide_mal = wide.with_row_index().with_columns(
        pl.when(pl.col("index") == 0).then(None).otherwise(pl.col("Enero")).alias("Enero")
    ).drop("index")
    long_mal = t.to_long(wide_mal)
    facts_mal = t.build_facts(long_mal, CUT, "2026-07-09")
    checks = v.run_checks(wide_mal, long_mal, facts_mal, CUT, t.MONTH_COLS)
    assert not _check(checks, "política 0-vs-null").ok


def test_rowcount_catches_dropped_zeros_where_totals_cannot(wide, long_nulls, facts):
    # El bug exacto que el check de filas existe para atrapar: tirar los ceros
    # no cambia ninguna suma, así que totales pasa — filas no.
    facts_sin_ceros = facts.filter(pl.col("conteo") != 0)
    checks = v.run_checks(wide, long_nulls, facts_sin_ceros, CUT, t.MONTH_COLS)
    assert _check(checks, "conservación de totales").ok
    assert not _check(checks, "conservación de filas").ok


def test_totals_catch_value_corruption_where_rowcount_cannot(wide, long_nulls, facts):
    facts_corruptos = facts.with_row_index().with_columns(
        pl.when(pl.col("index") == 0)
        .then(pl.col("conteo") + 1)
        .otherwise(pl.col("conteo"))
        .alias("conteo")
    ).drop("index")
    checks = v.run_checks(wide, long_nulls, facts_corruptos, CUT, t.MONTH_COLS)
    assert not _check(checks, "conservación de totales").ok
    assert _check(checks, "conservación de filas").ok


def test_geographic_key_check(wide, long_nulls, facts):
    wide_mal = wide.with_columns(pl.lit(2, dtype=pl.Int32).alias("Clave_Ent"))
    checks = v.run_checks(wide_mal, long_nulls, facts, CUT, t.MONTH_COLS)
    assert not _check(checks, "claves geográficas").ok  # 1001 // 1000 != 2


def _crosswalk(rows):
    return pl.DataFrame(
        rows,
        orient="row",
        schema={
            "version": pl.String,
            "fuente": pl.String,
            "nivel_union": pl.String,
            "categoria_fuente": pl.String,
            "categoria_armonizada": pl.String,
            "confianza": pl.String,
            "notas": pl.String,
        },
    )


def test_harmonize_aggregates_then_joins_at_tipo(facts):
    mapeo = _crosswalk(
        [("1", "sesnsp", "tipo", "Homicidio", "homicidio", "alta", None)]
    )
    resultado = cw.harmonize(facts, mapeo)
    tabla = resultado.table
    # dos subtipos agregados antes de unir: 3 + 2 en enero del municipio 1001
    enero_1001 = tabla.filter(
        (pl.col("municipio_clave") == 1001) & (pl.col("fecha") == date(2025, 1, 1))
    )
    assert enero_1001.height == 1
    assert enero_1001["conteo"][0] == 5
    assert enero_1001["confianza"][0] == "alta"
    assert enero_1001["nivel_union"][0] == "tipo"
    assert enero_1001["crosswalk_version"][0] == "1"
    assert resultado.advertencias == []


def test_harmonize_empty_crosswalk_returns_none(facts):
    assert cw.harmonize(facts, _crosswalk([])) is None


def test_harmonize_duplicate_mapping_raises(facts):
    duplicado = _crosswalk(
        [
            ("1", "sesnsp", "tipo", "Homicidio", "homicidio", "alta", None),
            ("1", "sesnsp", "tipo", "Homicidio", "homicidio_b", "media", None),
        ]
    )
    with pytest.raises(cw.CrosswalkError):
        cw.harmonize(facts, duplicado)


def test_harmonize_invalid_level_raises(facts):
    invalido = _crosswalk([("1", "sesnsp", "delito", "Homicidio", "homicidio", "alta", None)])
    with pytest.raises(cw.CrosswalkError):
        cw.harmonize(facts, invalido)


def test_harmonize_unmatched_category_warns(facts):
    mapeo = _crosswalk([("1", "sesnsp", "tipo", "Secuestro", "secuestro", "alta", None)])
    resultado = cw.harmonize(facts, mapeo)
    assert resultado.table.is_empty()
    assert any("Secuestro" in a for a in resultado.advertencias)


ANOMALY_SCHEMA = {
    "version": pl.String, "fuente": pl.String, "anio": pl.Int64, "mes": pl.Int64,
    "municipio_clave": pl.Int64, "bien_juridico": pl.String, "tipo": pl.String,
    "subtipo": pl.String, "modalidad": pl.String, "valor_observado": pl.Int64,
    "data_cut_observado": pl.String, "vintage_observado": pl.String,
    "observacion": pl.String, "hipotesis": pl.String,
}


def _anomaly(valor=-1, subtipo="Homicidio doloso"):
    return pl.DataFrame(
        [
            (
                "1", "sesnsp", 2025, 1, 1001,
                "La vida y la Integridad corporal", "Homicidio", subtipo,
                "Con arma de fuego", valor, "2025-02", "2026-07-09",
                "Valor negativo en la fuente publicada; causa no determinada",
                "HIPÓTESIS (no verificada)",
            )
        ],
        orient="row",
        schema=ANOMALY_SCHEMA,
    )


@pytest.fixture
def wide_con_negativo(wide):
    # Enero del primer registro (1001, Homicidio doloso) pasa de 3 a -1
    return wide.with_row_index().with_columns(
        pl.when(pl.col("index") == 0).then(-1).otherwise(pl.col("Enero")).alias("Enero")
    ).drop("index")


def test_known_negative_passes_new_negative_fails(wide_con_negativo):
    long_n = t.to_long(wide_con_negativo)
    facts_n = t.build_facts(long_n, CUT, "2026-07-09")

    sin_lista = v.run_checks(wide_con_negativo, long_n, facts_n, CUT, t.MONTH_COLS)
    assert not _check(sin_lista, "conteos no negativos").ok

    con_lista = v.run_checks(
        wide_con_negativo, long_n, facts_n, CUT, t.MONTH_COLS, known_anomalies=_anomaly()
    )
    assert _check(con_lista, "conteos no negativos").ok
    assert "1 negativos conocidos" in _check(con_lista, "conteos no negativos").detalle


def test_changed_anomaly_value_fails_again(wide_con_negativo):
    long_n = t.to_long(wide_con_negativo)
    facts_n = t.build_facts(long_n, CUT, "2026-07-09")
    # la lista registra -2, la celda trae -1: ya no coincide, vuelve a fallar
    checks = v.run_checks(
        wide_con_negativo, long_n, facts_n, CUT, t.MONTH_COLS, known_anomalies=_anomaly(valor=-2)
    )
    assert not _check(checks, "conteos no negativos").ok


def test_allowlist_for_other_cell_does_not_cover_new_negative(wide_con_negativo):
    long_n = t.to_long(wide_con_negativo)
    facts_n = t.build_facts(long_n, CUT, "2026-07-09")
    checks = v.run_checks(
        wide_con_negativo, long_n, facts_n, CUT, t.MONTH_COLS,
        known_anomalies=_anomaly(subtipo="Homicidio culposo"),
    )
    assert not _check(checks, "conteos no negativos").ok


def test_transform_end_to_end_with_known_anomaly_warns(tmp_path, wide_con_negativo):
    raw_root = tmp_path / "raw"
    staged = tmp_path / "IDM_NM_feb25.csv"
    staged.write_bytes(wide_con_negativo.write_csv().encode("latin-1"))
    ingestion_base.write_snapshot(
        t.SOURCE, staged, "IDM_NM_feb25.csv",
        {"data_cut": CUT, "encoding_detected": "latin-1"}, raw_root=raw_root,
    )
    anomalies_path = tmp_path / "anomalias.csv"
    _anomaly().write_csv(anomalies_path)

    result = t.transform_vintage(
        raw_root=raw_root,
        processed_root=tmp_path / "processed",
        crosswalk_path=tmp_path / "no-existe.csv",
        anomalies_path=anomalies_path,
    )
    assert all(c.ok for c in result.checks)
    assert result.facts_rows == 6  # la fila negativa se conserva tal cual
    assert any("Anomalía conocida conservada" in a for a in result.advertencias)

    hechos = pl.read_parquet(result.facts_path)
    assert hechos.filter(pl.col("conteo") == -1).height == 1


def test_transform_vintage_end_to_end_and_deterministic(tmp_path, wide):
    raw_root = tmp_path / "raw"
    processed_root = tmp_path / "processed"
    staged = tmp_path / "IDM_NM_feb25.csv"
    staged.write_bytes(wide.write_csv().encode("latin-1"))
    ingestion_base.write_snapshot(
        t.SOURCE,
        staged,
        "IDM_NM_feb25.csv",
        {"data_cut": CUT, "encoding_detected": "latin-1"},
        raw_root=raw_root,
    )

    r1 = t.transform_vintage(
        raw_root=raw_root,
        processed_root=processed_root,
        crosswalk_path=tmp_path / "no-existe.csv",
    )
    assert all(c.ok for c in r1.checks)
    assert r1.facts_rows == 6
    assert r1.harmonized_path is None
    primera = r1.facts_path.read_bytes()

    r2 = t.transform_vintage(
        raw_root=raw_root,
        processed_root=processed_root,
        crosswalk_path=tmp_path / "no-existe.csv",
    )
    assert r2.facts_path.read_bytes() == primera  # mismo insumo → mismos bytes


def test_read_wide_rejects_changed_schema(tmp_path):
    payload = tmp_path / "IDM_NM_feb25.csv"
    payload.write_bytes("ColumnaSorpresa,Otra\n1,2\n".encode("latin-1"))
    with pytest.raises(t.SchemaChangedError):
        t.read_wide(payload, "latin-1")
