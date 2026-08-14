import json
from datetime import date

import pytest

from observatorio.ingestion import sesnsp


@pytest.mark.parametrize(
    ("filename", "expected"),
    [
        ("IDM_NM_dic25.csv", "2025-12"),
        ("IDM_NM_ene26.csv", "2026-01"),
        ("Municipal-Delitos-2015-2026_may26.zip", "2026-05"),
        ("Municipal-Delitos-abr 26.csv", "2026-04"),
        ("INM_estatal_jul25.csv", "2025-07"),
        ("sin_corte.csv", None),
        ("IDM_NM_dic2025.csv", None),  # año de 4 dígitos: patrón desconocido
    ],
)
def test_parse_cut(filename, expected):
    assert sesnsp.parse_cut(filename) == expected


def test_cut_lag_months():
    assert sesnsp.cut_lag_months("2025-12", date(2026, 7, 9)) == 7
    assert sesnsp.cut_lag_months("2026-06", date(2026, 7, 9)) == 1
    assert sesnsp.cut_lag_months("2026-07", date(2026, 7, 9)) == 0


def test_ingest_manual_file(tmp_path):
    raw_root = tmp_path / "raw"
    manual = tmp_path / "IDM_NM_dic25.csv"
    manual.write_bytes("Año,Entidad,Enero\n2015,Michoacán,3\n".encode("latin-1"))

    snap = sesnsp.ingest(manual_file=manual, raw_root=raw_root, today=date(2026, 7, 9))

    assert snap.source == "sesnsp/incidencia_municipal"
    assert snap.payload.read_bytes() == manual.read_bytes()
    manifest = json.loads(snap.manifest_path.read_text())
    assert manifest["method"] == "manual"
    assert manifest["url"] is None
    assert manifest["data_cut"] == "2025-12"
    assert manifest["encoding_detected"] == "latin-1"
    assert manual.exists()  # el original del usuario no se mueve


def test_ingest_manual_file_rerun_is_idempotent(tmp_path):
    raw_root = tmp_path / "raw"
    manual = tmp_path / "IDM_NM_dic25.csv"
    manual.write_bytes(b"a,b\n1,2\n")
    first = sesnsp.ingest(manual_file=manual, raw_root=raw_root, today=date(2026, 7, 9))
    second = sesnsp.ingest(manual_file=manual, raw_root=raw_root, today=date(2026, 7, 9))
    assert second.already_existed
    assert second.sha256 == first.sha256


def test_resolve_municipal_resource_picks_municipal(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            pass

        def json(self):
            return {
                "success": True,
                "result": {
                    "metadata_modified": "2026-03-03T22:09:46",
                    "resources": [
                        {"name": "Incidencia delictiva estatal", "url": "u/estatal.csv", "id": "e1"},
                        {"name": "Incidencia delictiva municipal", "url": "u/IDM_NM_dic25.csv", "id": "m1"},
                    ],
                },
            }

    class FakeClient:
        def get(self, url, params=None):
            return FakeResponse()

    resolved = sesnsp.resolve_municipal_resource(FakeClient())
    assert resolved["url"] == "u/IDM_NM_dic25.csv"
    assert resolved["resource_id"] == "m1"
    assert resolved["metadata_modified"] == "2026-03-03T22:09:46"


def test_repodatos_url_construye_el_patron_documentado():
    assert sesnsp.repodatos_url("2025-12").endswith("IDM_NM_dic25.csv")
    assert sesnsp.repodatos_url("2026-01").endswith("IDM_NM_ene26.csv")
    # ida y vuelta con el parser: el nombre construido vuelve a dar el corte
    assert sesnsp.parse_cut(sesnsp.repodatos_url("2026-08").rsplit("/", 1)[-1]) == "2026-08"


class _ProbeClient:
    """Cliente falso: solo `existing` responde 200; el resto 503, como repodatos."""

    def __init__(self, existing: set[str]):
        self.existing = existing
        self.seen: list[str] = []

    def head(self, url):
        self.seen.append(url)
        name = url.rsplit("/", 1)[-1]

        class R:
            status_code = 200 if name in self.existing else 503

        return R()


def test_resolve_via_repodatos_encuentra_el_corte_mas_nuevo():
    client = _ProbeClient({"IDM_NM_dic25.csv"})
    resolved = sesnsp.resolve_via_repodatos(client, date(2026, 8, 13))

    assert resolved["url"].endswith("IDM_NM_dic25.csv")
    assert resolved["resource_id"] is None
    # sondea hacia atrás desde el mes actual y se detiene en el primer acierto
    assert resolved["probed_cuts"][0] == "2026-08"
    assert resolved["probed_cuts"][-1] == "2025-12"
    assert len(client.seen) == 9


def test_resolve_via_repodatos_acotado_y_con_salida_util():
    client = _ProbeClient(set())
    with pytest.raises(RuntimeError, match="--file"):
        sesnsp.resolve_via_repodatos(client, date(2026, 8, 13), max_back=6)
    assert len(client.seen) == 6  # termina aunque no exista ninguno


@pytest.mark.parametrize(
    ("filename", "cut", "edition"),
    [
        # el caso real de la página oficial: dos fechas en un mismo nombre
        ("Municipal-Delitos - (2015-2025) dic25_corte_jun26.csv", "2025-12", "2026-06"),
        # el espejo CKAN no trae sufijo de edición
        ("IDM_NM_dic25.csv", "2025-12", None),
        ("Municipal-Delitos-2015-2026_may26.zip", "2026-05", None),
        ("Municipal-Delitos_ene24_corte_dic25.zip", "2024-01", "2025-12"),
    ],
)
def test_parse_cut_no_confunde_corte_de_datos_con_edicion(filename, cut, edition):
    """El corte de datos y la edición que lo publica son fechas distintas."""
    assert sesnsp.parse_cut(filename) == cut
    assert sesnsp.parse_edition(filename) == edition


def test_ingest_manual_registra_url_declarada(tmp_path):
    """Una URL de ingesta manual es declaración del operador, no descarga verificada."""
    raw_root = tmp_path / "raw"
    manual = tmp_path / "IDM_NM_dic25.csv"
    manual.write_bytes(b"a,b\n1,2\n")

    snap = sesnsp.ingest(
        manual_file=manual,
        raw_root=raw_root,
        today=date(2026, 8, 13),
        source_url="https://example.gob.mx/archivo.zip",
    )

    manifest = json.loads(snap.manifest_path.read_text())
    assert manifest["method"] == "manual"
    assert manifest["url"] == "https://example.gob.mx/archivo.zip"
    assert manifest["url_declared_by"] == "operador"


def test_ingest_manual_sin_url_no_finge_origen(tmp_path):
    raw_root = tmp_path / "raw"
    manual = tmp_path / "IDM_NM_dic25.csv"
    manual.write_bytes(b"a,b\n3,4\n")

    snap = sesnsp.ingest(manual_file=manual, raw_root=raw_root, today=date(2026, 8, 13))

    manifest = json.loads(snap.manifest_path.read_text())
    assert manifest["url"] is None
    assert manifest["url_declared_by"] is None
