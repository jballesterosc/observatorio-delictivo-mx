from datetime import date

import polars as pl
import pytest

from observatorio.transform import revisiones


def _facts(rows: list[tuple]) -> pl.DataFrame:
    """Tabla de hechos mínima: (municipio_clave, fecha, subtipo, modalidad, entidad, conteo)."""
    return pl.DataFrame(
        rows,
        schema={
            "municipio_clave": pl.Int32,
            "fecha": pl.Date,
            "subtipo": pl.Utf8,
            "modalidad": pl.Utf8,
            "entidad": pl.Utf8,
            "conteo": pl.Int64,
        },
        orient="row",
    )


BASE = [
    (14039, date(2025, 1, 1), "Homicidio doloso", "Con arma de fuego", "Jalisco", 10),
    (14039, date(2025, 2, 1), "Homicidio doloso", "Con arma de fuego", "Jalisco", 5),
    (11020, date(2025, 1, 1), "Homicidio doloso", "Con arma de fuego", "Guanajuato", 8),
]


def test_compare_detecta_las_tres_clases():
    desde = _facts(BASE)
    hasta = _facts(
        [
            # cambiada: 10 -> 12
            (14039, date(2025, 1, 1), "Homicidio doloso", "Con arma de fuego", "Jalisco", 12),
            # 14039 feb desaparece
            (11020, date(2025, 1, 1), "Homicidio doloso", "Con arma de fuego", "Guanajuato", 8),
            # nueva
            (11020, date(2025, 3, 1), "Homicidio doloso", "Con arma de fuego", "Guanajuato", 3),
        ]
    )

    rev = revisiones.compare(desde, hasta)
    clases = dict(rev.group_by("clase").agg(pl.len().alias("n")).iter_rows())
    assert clases == {"cambiada": 1, "desaparecida": 1, "nueva": 1}

    # las celdas idénticas no se materializan
    assert rev.height == 3
    assert rev["delta"].sum() == 2 - 5 + 3


def test_compare_conserva_la_diferencia_entre_ausente_y_cero():
    """"No existía" y "existía en cero" son afirmaciones distintas."""
    desde = _facts([BASE[0]])
    hasta = _facts(
        [
            (14039, date(2025, 1, 1), "Homicidio doloso", "Con arma de fuego", "Jalisco", 10),
            (11020, date(2025, 1, 1), "Homicidio doloso", "Con arma de fuego", "Guanajuato", 0),
        ]
    )

    rev = revisiones.compare(desde, hasta)
    nueva = rev.filter(pl.col("clase") == "nueva").to_dicts()[0]
    assert nueva["conteo_antes"] is None  # nulo, no 0
    assert nueva["conteo_despues"] == 0
    assert nueva["delta"] == 0  # el delta sí trata la ausencia como 0


def test_compare_sin_cambios_da_tabla_vacia():
    rev = revisiones.compare(_facts(BASE), _facts(BASE))
    assert rev.height == 0


def _write_vintage(root, vintage: str, rows) -> None:
    out = root / revisiones.SOURCE / f"vintage={vintage}"
    out.mkdir(parents=True, exist_ok=True)
    _facts(rows).write_parquet(out / "incidencia_municipal.parquet")


def test_diff_vintages_resume_y_escribe(tmp_path):
    _write_vintage(tmp_path, "2026-07-09", BASE)
    _write_vintage(
        tmp_path,
        "2026-09-15",
        [
            (14039, date(2025, 1, 1), "Homicidio doloso", "Con arma de fuego", "Jalisco", 12),
            (14039, date(2025, 2, 1), "Homicidio doloso", "Con arma de fuego", "Jalisco", 5),
            (11020, date(2025, 1, 1), "Homicidio doloso", "Con arma de fuego", "Guanajuato", 8),
        ],
    )

    r = revisiones.diff_vintages("2026-07-09", "2026-09-15", processed_root=tmp_path)

    assert (r.cambiadas, r.nuevas, r.desaparecidas) == (1, 0, 0)
    assert r.sin_cambio == 2
    assert r.delta_total == 2
    assert r.revisions_path.exists()
    assert pl.read_parquet(r.revisions_path).height == 1
    assert r.por_entidad.to_dicts()[0]["entidad"] == "Jalisco"


def test_diff_vintages_no_toca_las_tablas_de_hechos(tmp_path):
    """Una revisión es un hecho nuevo, nunca una corrección de la tabla previa."""
    _write_vintage(tmp_path, "2026-07-09", BASE)
    _write_vintage(tmp_path, "2026-09-15", BASE[:2])
    original = (
        tmp_path / revisiones.SOURCE / "vintage=2026-07-09" / "incidencia_municipal.parquet"
    ).read_bytes()

    revisiones.diff_vintages("2026-07-09", "2026-09-15", processed_root=tmp_path)

    assert (
        tmp_path / revisiones.SOURCE / "vintage=2026-07-09" / "incidencia_municipal.parquet"
    ).read_bytes() == original


def test_diff_vintages_rechaza_el_mismo_vintage(tmp_path):
    _write_vintage(tmp_path, "2026-07-09", BASE)
    with pytest.raises(ValueError, match="el mismo"):
        revisiones.diff_vintages("2026-07-09", "2026-07-09", processed_root=tmp_path)


def test_locate_facts_orienta_al_comando_que_falta(tmp_path):
    with pytest.raises(FileNotFoundError, match="transform sesnsp"):
        revisiones.locate_facts("2026-07-09", processed_root=tmp_path)


def test_available_vintages_ordena_y_exige_tabla(tmp_path):
    _write_vintage(tmp_path, "2026-09-15", BASE)
    _write_vintage(tmp_path, "2026-07-09", BASE)
    # vintage crudo sin transformar: no cuenta
    (tmp_path / revisiones.SOURCE / "vintage=2026-11-01").mkdir(parents=True)

    assert revisiones.available_vintages(tmp_path) == ["2026-07-09", "2026-09-15"]
    assert revisiones.available_vintages(tmp_path / "vacio") == []
