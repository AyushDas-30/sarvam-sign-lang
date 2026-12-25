"""Phase 2 backend safety test for server-side sign clip serving."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from src.app.main import create_app
from src.sarvam.config import Settings


def test_sign_clips_serves_only_cleared_manifest_entries(tmp_path: Path) -> None:
    clips_dir = tmp_path / "clips"
    clips_dir.mkdir()
    ok_file = clips_dir / "help.mp4"
    ok_file.write_bytes(b"FAKE_MP4_HEADER_FOR_TEST")
    secret_file = tmp_path / "secret.txt"
    secret_file.write_text("do-not-expose", encoding="utf-8")

    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "manifest_version": "test-p2",
                "clips": {
                    "help_ok": {
                        "gloss": "HELP",
                        "asset_path": "clips/help.mp4",
                        "rights_cleared": True,
                        "attribution": "Consented demo",
                    },
                    "uncleared": {
                        "gloss": "WATER",
                        "asset_path": "clips/help.mp4",
                        "rights_cleared": False,
                    },
                    "traversal": {
                        "gloss": "BAD",
                        "asset_path": "../secret.txt",
                        "rights_cleared": True,
                    },
                },
            }
        ),
        encoding="utf-8",
    )

    cfg = Settings(
        sarvam_api_key="",
        mock_sarvam=True,
        offline_demo_mode=False,
        persist_audio=False,
        model_dir=tmp_path / "no_model",
        manifest_path=manifest,
    )
    client = TestClient(create_app(settings=cfg))

    ok_resp = client.get("/sign-clips/help_ok")
    assert ok_resp.status_code == 200
    assert ok_resp.content == b"FAKE_MP4_HEADER_FOR_TEST"

    assert client.get("/sign-clips/uncleared").status_code == 404
    assert client.get("/sign-clips/traversal").status_code == 404
    assert client.get("/sign-clips/missing").status_code == 404
