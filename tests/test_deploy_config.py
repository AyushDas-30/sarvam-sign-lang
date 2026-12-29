"""Deployment configuration and same-origin SPA serving tests."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

import src.app.main as main_mod
from src.sarvam.config import Settings, load_settings


def test_render_external_url_added_to_allowed_origins(monkeypatch) -> None:
    monkeypatch.delenv("ALLOWED_ORIGINS", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_URL", "https://signsetu-demo.onrender.com/")
    cfg = load_settings(dotenv_path=Path("does-not-exist.env"))
    assert "https://signsetu-demo.onrender.com" in cfg.allowed_origins
    assert "http://localhost:5173" in cfg.allowed_origins


def test_spa_serving_and_origin_enforcement(tmp_path: Path, monkeypatch) -> None:
    dist_dir = tmp_path / "frontend" / "dist"
    assets_dir = dist_dir / "assets"
    assets_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html>SignSetu SPA</html>", encoding="utf-8")
    (assets_dir / "app.js").write_text("console.log('ok');", encoding="utf-8")

    monkeypatch.setattr(main_mod, "PROJECT_ROOT", tmp_path)
    cfg = Settings(
        mock_sarvam=True,
        model_dir=tmp_path / "no-model",
        allowed_origins=("https://signsetu-demo.onrender.com",),
    )
    app = main_mod.create_app(settings=cfg)
    with TestClient(app) as client:
        assert "SignSetu SPA" in client.get("/").text
        assert "console.log" in client.get("/assets/app.js").text
        assert "SignSetu SPA" in client.get("/help-desk").text
        assert client.get("/documents/missing-job?session_id=s1").status_code == 404
        assert client.get("/vision/nope").status_code == 404
        assert client.get("/api-unknown/nope").status_code == 200  # SPA fallback

        # Same-origin POST allowed when Origin matches RENDER_EXTERNAL_URL.
        ok = client.post(
            "/concepts",
            json={"caption": "hello"},
            headers={"Origin": "https://signsetu-demo.onrender.com"},
        )
        assert ok.status_code == 200

        # Unknown Origin rejected.
        bad = client.post(
            "/concepts",
            json={"caption": "hello"},
            headers={"Origin": "https://evil.example"},
        )
        assert bad.status_code == 403
