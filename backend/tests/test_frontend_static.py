"""Frontend compilado servido por el backend (como en el contenedor de Cloud Run)."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import mount_frontend


def _app_with_api() -> FastAPI:
    app = FastAPI()

    @app.get("/api/ping")
    def ping() -> dict[str, str]:
        return {"pong": "ok"}

    return app


def test_serves_index_and_assets_without_hiding_api(tmp_path):
    (tmp_path / "index.html").write_text("<html>fpb</html>", encoding="utf-8")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    app = _app_with_api()

    assert mount_frontend(app, str(tmp_path))
    client = TestClient(app)
    assert client.get("/").text == "<html>fpb</html>"
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/api/ping").json() == {"pong": "ok"}
    assert client.get("/no-existe").status_code == 404


def test_without_dist_only_api(tmp_path):
    app = _app_with_api()
    assert not mount_frontend(app, "")
    assert not mount_frontend(app, str(tmp_path))  # carpeta sin index.html
    client = TestClient(app)
    assert client.get("/").status_code == 404
    assert client.get("/api/ping").status_code == 200
