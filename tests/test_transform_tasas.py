from datetime import date

import polars as pl
import pytest

from observatorio.transform import tasas as t
from observatorio.validate import tasas as v


def _fact(entidad_clave, entidad, municipio_clave, municipio, subtipo, anio, mes, conteo):
    return {
        "entidad_clave": entidad_clave,
        "entidad": entidad,
        "municipio_clave": municipio_clave,
        "municipio": municipio,
        "bien_juridico": "La vida y la Integridad corporal",
        "tipo": "Homicidio",
        "subtipo": subtipo,
        "modalidad": "Con arma de fuego",
        "fecha": date(anio, mes, 1),
        "conteo": conteo,
        "data_cut": "2025-12",
        "vintage": "2026-08-13",
    }


@pytest.fixture
def facts():
    return pl.DataFrame(
        [
            # Aguascalientes (1001): tiene proyección CONAPO.
            _fact(1, "Aguascalientes", 1001, "Aguascalientes", "Homicidio doloso", 2020, 1, 3),
            _fact(1, "Aguascalientes", 1001, "Aguascalientes", "Homicidio doloso", 2020, 2, 1),
            # Cubeta administrativa sin geografía real.
            _fact(1, "Aguascalientes", 1998, "No Especificado", "Homicidio doloso", 2020, 1, 2),
            # Municipio real que la proyección de CONAPO todavía no incluye.
            _fact(1, "Aguascalientes", 1999, "Municipio Nuevo", "Homicidio doloso", 2020, 1, 1),
        ]
    )


@pytest.fixture
def poblacion():
    # Dos municipios de Aguascalientes con proyección; 1999 (Municipio Nuevo) no existe.
    return pl.DataFrame(
        {
            "CLAVE": [1001, 1002],
            "CLAVE_ENT": [1, 1],
            "ANO": [2020, 2020],
            "POB_MIT_MUN": [1_000_000, 50_000],
            "POB_MIT_ENT": [1_456_050, 1_456_050],
        },
        schema=t.CONAPO_SCHEMA,
    )


def test_compute_municipal_tasa(facts, poblacion):
    out = t.compute_municipal(facts, poblacion, "2026-08-13", "2026-08-25")
    ags = out.filter(pl.col("municipio_clave") == 1001).row(0, named=True)
    assert ags["conteo"] == 4
    assert ags["poblacion"] == 1_000_000
    assert ags["tasa"] == pytest.approx(4 / 1_000_000 * 100_000)
    assert ags["sin_denominador_motivo"] is None


def test_compute_municipal_flags_sentinel_codes_not_fabricated(facts, poblacion):
    out = t.compute_municipal(facts, poblacion, "2026-08-13", "2026-08-25")
    sentinel = out.filter(pl.col("municipio_clave") == 1998).row(0, named=True)
    assert sentinel["conteo"] == 2  # el conteo crudo se conserva
    assert sentinel["poblacion"] is None
    assert sentinel["tasa"] is None
    assert sentinel["sin_denominador_motivo"] == "codigo_no_geografico"


def test_compute_municipal_flags_real_municipio_missing_from_conapo(facts, poblacion):
    out = t.compute_municipal(facts, poblacion, "2026-08-13", "2026-08-25")
    nuevo = out.filter(pl.col("municipio_clave") == 1999).row(0, named=True)
    assert nuevo["conteo"] == 1
    assert nuevo["poblacion"] is None
    assert nuevo["tasa"] is None
    assert nuevo["sin_denominador_motivo"] == "municipio_sin_proyeccion_conapo"


def test_compute_estatal_sums_across_municipios_including_sentinel(facts, poblacion):
    # Los 3 conteos de Aguascalientes (municipio 1001 x2, 1998, 1999) deben
    # sumar al total estatal: la cubeta "No Especificado" sí ocurrió en la
    # entidad, aunque no tenga denominador municipal propio.
    out = t.compute_estatal(facts, t.poblacion_estatal(poblacion), "2026-08-13", "2026-08-25")
    row = out.row(0, named=True)
    assert row["conteo"] == 7
    assert row["poblacion"] == 1_456_050
    assert row["tasa"] == pytest.approx(7 / 1_456_050 * 100_000)


def test_poblacion_estatal_takes_one_value_per_entidad_ano(poblacion):
    out = t.poblacion_estatal(poblacion)
    assert out.height == 1
    assert out.row(0, named=True)["poblacion"] == 1_456_050


def test_check_cobertura_anios_ok_when_subset():
    check = v.check_cobertura_anios({2020, 2021}, {2019, 2020, 2021, 2022})
    assert check.ok


def test_check_cobertura_anios_fails_when_conapo_missing_a_year():
    check = v.check_cobertura_anios({2020, 2041}, {2019, 2020})
    assert not check.ok
    assert "2041" in check.detalle


def test_check_poblacion_estatal_constante_detects_corruption():
    poblacion = pl.DataFrame(
        {
            "CLAVE": [1001, 1002],
            "CLAVE_ENT": [1, 1],
            "ANO": [2020, 2020],
            "POB_MIT_MUN": [1_000_000, 50_000],
            # inconsistente a propósito: mismo entidad×año, valores distintos.
            "POB_MIT_ENT": [1_456_050, 1_456_051],
        }
    )
    check = v.check_poblacion_estatal_constante(poblacion)
    assert not check.ok
