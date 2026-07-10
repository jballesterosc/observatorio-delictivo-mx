import io
import json
import zipfile
from datetime import date

import pytest
import typer

from observatorio.ingestion import base as ingestion_base
from observatorio.ingestion import inegi_edr


def _zip_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("conjunto_de_datos/datos.csv", "ent_ocurr,causa_def\n1,X958\n")
    return buffer.getvalue()


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


class FakeClient:
    def __init__(self, payload):
        self._payload = payload

    def get(self, url, params=None):
        return FakeResponse(self._payload)


def test_resolve_editions_builds_urls_and_parses_years():
    payload = [
        {"pathLogico": "/programas/edr/datosabiertos/defunciones/2023/conjunto_de_datos_defunciones_registradas_2023", "anioInformacion": "|2023"},
        {"pathLogico": "/programas/edr/datosabiertos/defunciones/2024/conjunto_de_datos_edr2024", "anioInformacion": "|2024"},
        {"pathLogico": "", "anioInformacion": "|2012"},  # sin path: se ignora
    ]
    editions = inegi_edr.resolve_editions(FakeClient(payload))
    assert sorted(editions) == [2023, 2024]
    assert editions[2024] == (
        "https://www.inegi.org.mx/contenidos/programas/edr/datosabiertos/"
        "defunciones/2024/conjunto_de_datos_edr2024_csv.zip"
    )


def test_resolve_editions_empty_raises():
    with pytest.raises(RuntimeError, match="API interno"):
        inegi_edr.resolve_editions(FakeClient([]))


def test_manual_ingest_snapshots_zip(tmp_path):
    raw_root = tmp_path / "raw"
    manual = tmp_path / "conjunto_de_datos_defunciones_registradas_2018_csv.zip"
    manual.write_bytes(_zip_bytes())

    snapshots = inegi_edr.ingest(manual_file=manual, raw_root=raw_root)

    assert len(snapshots) == 1
    snap = snapshots[0]
    assert snap.source == "inegi_edr/defunciones/edicion=2018"
    manifest = json.loads(snap.manifest_path.read_text())
    assert manifest["edicion"] == 2018
    assert manifest["method"] == "manual"
    assert manifest["zip_magic_verificado"] is True
    assert manual.exists()


def test_manual_ingest_rejects_non_zip_and_snapshots_nothing(tmp_path):
    raw_root = tmp_path / "raw"
    falso = tmp_path / "edr_2020.zip"
    falso.write_bytes(b"<!DOCTYPE html><html>Esta liga ya no existe</html>")

    with pytest.raises(inegi_edr.PayloadNoEsZipError):
        inegi_edr.ingest(manual_file=falso, raw_root=raw_root)

    assert not (raw_root / "inegi_edr").exists()


def test_manual_ingest_without_inferable_edition_requires_flag(tmp_path):
    raw_root = tmp_path / "raw"
    manual = tmp_path / "defunciones.zip"
    manual.write_bytes(_zip_bytes())

    with pytest.raises(typer.BadParameter):
        inegi_edr.ingest(manual_file=manual, raw_root=raw_root)

    snapshots = inegi_edr.ingest(manual_file=manual, edicion=2019, raw_root=raw_root)
    assert json.loads(snapshots[0].manifest_path.read_text())["edicion"] == 2019


def test_identical_bytes_in_prior_vintage_skip_new_snapshot(tmp_path):
    raw_root = tmp_path / "raw"
    contenido = tmp_path / "conjunto_de_datos_edr2024_csv.zip"
    contenido.write_bytes(_zip_bytes())

    # vintage previo (otro día) con los mismos bytes
    ingestion_base.write_snapshot(
        "inegi_edr/defunciones/edicion=2024",
        contenido,
        contenido.name,
        {"edicion": 2024},
        raw_root=raw_root,
        vintage=date(2026, 1, 1),
    )

    snapshots = inegi_edr.ingest(manual_file=contenido, raw_root=raw_root)
    assert snapshots == []  # omitida: bytes idénticos al vintage 2026-01-01
    vintages = sorted((raw_root / "inegi_edr/defunciones/edicion=2024").glob("vintage=*"))
    assert len(vintages) == 1
