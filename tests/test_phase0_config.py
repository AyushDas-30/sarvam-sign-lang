"""Phase 0 repository, config, metadata, and safety checks."""

from __future__ import annotations

import json
from pathlib import Path

from src.sarvam.config import PROJECT_ROOT, load_settings
from src.sarvam.validators import load_clip_manifest


def test_phase0_repo_layout_exists() -> None:
    required = [
        ".gitignore",
        ".env.example",
        "requirements.txt",
        "data/metadata/labels.json",
        "data/metadata/golden_cases.json",
        "assets/sign_cards/manifest.json",
        "docs/what_we_build.md",
        "docs/futher_features.md",
        "docs/arch_graph.md",
        "src/app/main.py",
        "src/sarvam/client.py",
        "src/pipeline/conversation.py",
        "scripts/smoke_conversation.py",
    ]
    missing = [rel for rel in required if not (PROJECT_ROOT / rel).exists()]
    assert not missing, f"Missing Phase 0 files: {missing}"


def test_env_example_has_blank_secret_and_safe_defaults() -> None:
    text = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")
    assert "SARVAM_API_KEY=\n" in text or "SARVAM_API_KEY=\r\n" in text
    assert "MOCK_SARVAM=true" in text
    assert "PERSIST_AUDIO=false" in text


def test_gitignore_protects_secrets_media_and_weights() -> None:
    text = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8")
    for pattern in (".env", "data/raw/", "*.wav", "models/current/", ".venv/"):
        assert pattern in text


def test_golden_cases_cover_20_synthetic_scenarios() -> None:
    data = json.loads((PROJECT_ROOT / "data/metadata/golden_cases.json").read_text(encoding="utf-8"))
    cases = data["cases"]
    assert len(cases) == 20
    categories = {c["category"] for c in cases}
    assert "negation" in categories
    assert "room_number" in categories
    assert "proper_name" in categories
    assert "contradiction" in categories
    assert "unknown_token" in categories


def test_manifest_blocks_uncleared_and_traversal_paths(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "manifest_version": "test-1",
                "clips": {
                    "ok_help": {
                        "gloss": "HELP",
                        "asset_path": "clips/help.mp4",
                        "rights_cleared": True,
                        "attribution": "Consented demo signer",
                    },
                    "uncleared": {
                        "gloss": "WATER",
                        "asset_path": "clips/water.mp4",
                        "rights_cleared": False,
                    },
                    "escape": {
                        "gloss": "NO",
                        "asset_path": "../secret.mp4",
                        "rights_cleared": True,
                    },
                },
            }
        ),
        encoding="utf-8",
    )
    version, clips = load_clip_manifest(manifest)
    assert version == "test-1"
    assert list(clips.keys()) == ["ok_help"]


def test_default_settings_safe_without_env(monkeypatch) -> None:
    monkeypatch.delenv("SARVAM_API_KEY", raising=False)
    monkeypatch.delenv("MOCK_SARVAM", raising=False)
    monkeypatch.delenv("OFFLINE_DEMO_MODE", raising=False)
    settings = load_settings(dotenv_path=Path("nonexistent.env"))
    assert settings.active_mode == "mock"
    assert settings.has_api_key is False
    assert settings.persist_audio is False
