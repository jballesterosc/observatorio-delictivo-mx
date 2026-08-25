import json
from datetime import date

import pytest
import typer

from observatorio.ingestion import conapo


def test_manual_ingest_infers_resource_from_filename(tmp_path):
    raw_root = tmp_path / "raw"
    manual = tmp_path / "pobproy_inddemo.csv"
    manual.write_bytes(b"CLAVE,NOM_MUN,ANO\n1001,Aguascalientes,1990\n")

    snapshots = conapo.ingest(manual_file=manual, raw_root=raw_root, today=date(2026, 8, 24))

    assert len(snapshots) == 1
    snap = snapshots[0]
    assert snap.source == "conapo/proyecciones_poblacion/municipal_indicadores"
    assert snap.vintage == "2026-08-24"
    manifest = json.loads(snap.manifest_path.read_text())
    assert manifest["method"] == "manual"
    assert manifest["resource_key"] == "municipal_indicadores"
    assert manual.exists()  # el original del usuario no se mueve


def test_manual_ingest_without_inferable_resource_requires_flag(tmp_path):
    raw_root = tmp_path / "raw"
    manual = tmp_path / "denominadores.csv"
    manual.write_bytes(b"a,b\n1,2\n")

    with pytest.raises(typer.BadParameter):
        conapo.ingest(manual_file=manual, raw_root=raw_root)

    snapshots = conapo.ingest(
        manual_file=manual, resource="estatal_poblacion_mitad_ano", raw_root=raw_root
    )
    manifest = json.loads(snapshots[0].manifest_path.read_text())
    assert manifest["resource_key"] == "estatal_poblacion_mitad_ano"


def test_manual_ingest_records_declared_url(tmp_path):
    raw_root = tmp_path / "raw"
    manual = tmp_path / "pobproy_quinq1.csv"
    manual.write_bytes(b"a,b\n1,2\n")

    snap = conapo.ingest(
        manual_file=manual,
        raw_root=raw_root,
        source_url="https://www.datos.gob.mx/dataset/proyecciones-de-poblacion",
    )[0]

    manifest = json.loads(snap.manifest_path.read_text())
    assert manifest["url"] == "https://www.datos.gob.mx/dataset/proyecciones-de-poblacion"
    assert manifest["url_declared_by"] == "operador"


def test_manual_ingest_rerun_is_idempotent(tmp_path):
    raw_root = tmp_path / "raw"
    manual = tmp_path / "pobproy_ggrupos.csv"
    manual.write_bytes(b"a,b\n1,2\n")

    first = conapo.ingest(manual_file=manual, raw_root=raw_root, today=date(2026, 8, 24))[0]
    second = conapo.ingest(manual_file=manual, raw_root=raw_root, today=date(2026, 8, 24))[0]

    assert second.already_existed
    assert second.sha256 == first.sha256
