"""SQLite de metadatos en gs:// (GCS simulado, sin red)."""

from __future__ import annotations

import shutil
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from app.core.config import settings
from app.data import metadata_db, metadata_sync


def _make_db(path: Path, name: str) -> None:
    path.unlink(missing_ok=True)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(
            "CREATE TABLE funds (isin TEXT PRIMARY KEY, name TEXT, start_date TEXT, "
            "end_date TEXT)"
        )
        conn.execute(
            "INSERT INTO funds VALUES ('LU0034353002', ?, '1991-07-15', '2026-11-27')", (name,)
        )


class FakeBlob:
    """Objeto de GCS: ``reload`` actualiza la generation, ``download`` copia el fichero."""

    def __init__(self, src: Path) -> None:
        self.src = src
        self.generation = 1
        self.downloads = 0
        self.fail = False

    def reload(self) -> None:
        if self.fail:
            raise ConnectionError("GCS caído")

    def download_to_filename(self, path: str, if_generation_match: int | None = None) -> None:
        self.downloads += 1
        shutil.copy(self.src, path)


@pytest.fixture
def gcs(tmp_path, monkeypatch) -> FakeBlob:
    src = tmp_path / "bucket_metadata_funds.db"
    _make_db(src, "Versión 1")
    blob = FakeBlob(src)
    monkeypatch.setattr(settings, "metadata_db_path", "gs://bucket/metadata_funds.db")
    monkeypatch.setattr(settings, "metadata_local_cache", str(tmp_path / "cache" / "m.db"))
    monkeypatch.setattr(settings, "metadata_refresh_seconds", 3600.0)
    monkeypatch.setattr(metadata_sync, "_blob", lambda: blob)
    metadata_sync.reset()
    yield blob
    metadata_sync.reset()


def _names() -> list[str]:
    return [f.name for f in metadata_db.list_funds()]


def test_downloads_once_and_serves_from_local_copy(gcs):
    assert _names() == ["Versión 1"]
    assert _names() == ["Versión 1"]
    assert gcs.downloads == 1


def test_redownloads_only_when_generation_changes(gcs, monkeypatch):
    monkeypatch.setattr(settings, "metadata_refresh_seconds", 0.0)
    _names()
    _names()
    assert gcs.downloads == 1  # misma generation: solo se comprueba

    _make_db(gcs.src, "Versión 2")  # se sube una versión nueva al bucket
    gcs.generation = 2
    assert _names() == ["Versión 2"]
    assert gcs.downloads == 2


def test_keeps_serving_local_copy_if_gcs_fails(gcs, monkeypatch):
    _names()
    monkeypatch.setattr(settings, "metadata_refresh_seconds", 0.0)
    gcs.fail = True
    assert _names() == ["Versión 1"]


def test_fails_if_gcs_unavailable_and_no_copy(gcs):
    gcs.fail = True
    with pytest.raises(ConnectionError):
        _names()


def test_local_path_is_untouched(tmp_path, monkeypatch):
    local = tmp_path / "local.db"
    monkeypatch.setattr(settings, "metadata_db_path", str(local))
    assert metadata_sync.resolve_db_path() == local


def test_backend_opens_metadata_read_only():
    # El backend nunca escribe en el SQLite (solo lo escribe quien genera los datos).
    metadata_db.list_funds()  # siembra sintética si falta
    with metadata_db._connect() as conn, pytest.raises(sqlite3.OperationalError, match="readonly"):
        conn.execute("DELETE FROM funds")
