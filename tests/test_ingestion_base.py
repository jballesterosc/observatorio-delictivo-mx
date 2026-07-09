import hashlib
import json

import pytest

from observatorio.ingestion import base


def test_sha256_of_file(tmp_path):
    payload = tmp_path / "x.bin"
    payload.write_bytes(b"observatorio")
    assert base.sha256_of_file(payload) == hashlib.sha256(b"observatorio").hexdigest()


def test_detect_text_encoding_utf8(tmp_path):
    f = tmp_path / "utf8.csv"
    f.write_bytes("Año,Entidad\n2015,Michoacán\n".encode("utf-8"))
    assert base.detect_text_encoding(f) == "utf-8"


def test_detect_text_encoding_latin1(tmp_path):
    f = tmp_path / "latin1.csv"
    f.write_bytes("Año,Entidad\n2015,Michoacán\n".encode("latin-1"))
    assert base.detect_text_encoding(f) == "latin-1"


def test_detect_text_encoding_truncated_multibyte_tail(tmp_path):
    # Un multibyte UTF-8 cortado al final del archivo no debe pasar por UTF-8
    f = tmp_path / "cortado.csv"
    f.write_bytes(b"abc" + "ñ".encode("utf-8")[:1])
    assert base.detect_text_encoding(f) == "latin-1"


def _write_staged(tmp_path, content=b"a,b\n1,2\n"):
    staged = tmp_path / "staged.csv"
    staged.write_bytes(content)
    return staged


def test_write_snapshot_creates_payload_and_manifest(tmp_path):
    raw_root = tmp_path / "raw"
    staged = _write_staged(tmp_path)

    snap = base.write_snapshot(
        "fuente/conjunto", staged, "datos.csv", {"method": "manual"}, raw_root=raw_root
    )

    assert snap.payload.read_bytes() == b"a,b\n1,2\n"
    assert snap.directory.name == f"vintage={snap.vintage}"
    manifest = json.loads(snap.manifest_path.read_text())
    assert manifest["sha256"] == snap.sha256
    assert manifest["source"] == "fuente/conjunto"
    assert manifest["method"] == "manual"
    assert manifest["size_bytes"] == 8
    assert not snap.already_existed
    assert staged.exists()  # move=False no toca el original


def test_write_snapshot_identical_rerun_is_idempotent(tmp_path):
    raw_root = tmp_path / "raw"
    staged = _write_staged(tmp_path)
    first = base.write_snapshot("f", staged, "datos.csv", {}, raw_root=raw_root)
    second = base.write_snapshot("f", staged, "datos.csv", {}, raw_root=raw_root)
    assert second.already_existed
    assert second.sha256 == first.sha256


def test_write_snapshot_refuses_different_bytes_same_vintage(tmp_path):
    raw_root = tmp_path / "raw"
    base.write_snapshot("f", _write_staged(tmp_path), "datos.csv", {}, raw_root=raw_root)
    otro = tmp_path / "otro.csv"
    otro.write_bytes(b"contenido distinto")
    with pytest.raises(base.SnapshotImmutabilityError):
        base.write_snapshot("f", otro, "datos.csv", {}, raw_root=raw_root)


def test_write_snapshot_repairs_missing_manifest(tmp_path):
    # Corrida interrumpida: payload movido pero manifiesto nunca escrito
    raw_root = tmp_path / "raw"
    staged = _write_staged(tmp_path)
    snap = base.write_snapshot("f", staged, "datos.csv", {}, raw_root=raw_root)
    snap.manifest_path.unlink()

    repaired = base.write_snapshot("f", staged, "datos.csv", {}, raw_root=raw_root)
    assert not repaired.already_existed
    assert repaired.manifest_path.exists()
