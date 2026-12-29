r"""Phase 6 repository hygiene, secret-scan, Markdown link, and PII audit.

Checks:
1. Tracked files contain no forbidden artifacts (.env, real audio/video, .npz, weights, raw/private dirs).
2. Tracked text files contain no hard-coded real Sarvam keys or private tokens.
3. Public metadata JSON files (`data/metadata/`) contain no email addresses.
4. All relative links in root & `docs/` Markdown files resolve (flags missing targets honestly).
5. Git history contains no committed `.env` files.

Usage:
    .\.venv\Scripts\python.exe scripts\audit_repo.py --report models\reports\phase6_repo_audit.json
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]

FORBIDDEN_PATH_RE = re.compile(
    r"(^|/)\.env$|\.(wav|mp3|webm|ogg|mp4|avi|mov|npz|joblib|pkl|pt|pth|onnx|task)$"
    r"|^(data/raw|data/private|data/landmarks|models/current|models/mediapipe)/",
    re.IGNORECASE,
)

SECRET_PATTERNS = (
    ("non_empty_sarvam_key", re.compile(r"SARVAM_API_KEY\s*=\s*['\"]?[A-Za-z0-9_\-]{12,}['\"]?")),
    ("sk_secret_token", re.compile(r"\bsk-[A-Za-z0-9_\-]{20,}\b")),
    ("github_pat", re.compile(r"\bghp_[A-Za-z0-9]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
)

EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)#]+)(?:#[^)]*)?\)")


def _git_lines(*args: str) -> list[str]:
    proc = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def run_audit(include_untracked: bool = False) -> dict[str, Any]:
    tracked = _git_lines("ls-files")
    candidate = set(tracked)
    if include_untracked:
        candidate.update(_git_lines("ls-files", "--others", "--exclude-standard"))
    files = sorted(candidate)

    forbidden_tracked = [p for p in files if FORBIDDEN_PATH_RE.search(p.replace("\\", "/"))]

    secret_hits: list[dict[str, str]] = []
    text_exts = {".py", ".ts", ".tsx", ".js", ".json", ".md", ".css", ".html", ".example", ".txt", ".yml", ".yaml"}
    for rel in files:
        if rel == "scripts/audit_repo.py":
            continue
        p = ROOT / rel
        if not p.is_file() or (p.suffix.lower() not in text_exts and p.name != ".env.example"):
            continue
        raw = p.read_bytes()
        content = raw.decode("utf-16" if raw.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig", errors="replace")
        for name, rx in SECRET_PATTERNS:
            if rx.search(content):
                secret_hits.append({"file": rel, "pattern": name})

    metadata_emails: list[str] = []
    for rel in files:
        if not rel.startswith("data/metadata/") or not rel.endswith(".json"):
            continue
        content = (ROOT / rel).read_text(encoding="utf-8", errors="ignore")
        if EMAIL_RE.search(content):
            metadata_emails.append(rel)

    history_env = [
        line for line in _git_lines("log", "--all", "--full-history", "--name-only", "--pretty=format:")
        if re.search(r"(^|/)\.env$", line.replace("\\", "/"))
    ]

    broken_links: list[dict[str, str]] = []
    md_files = [ROOT / r for r in files if r.endswith(".md")]
    for md in md_files:
        text = md.read_text(encoding="utf-8", errors="ignore")
        for match in MD_LINK_RE.finditer(text):
            target = match.group(1).strip()
            if not target or target.startswith(("http://", "https://", "mailto:", "file://")):
                continue
            resolved = (md.parent / target).resolve()
            if not resolved.exists():
                broken_links.append(
                    {"file": str(md.relative_to(ROOT)).replace("\\", "/"), "target": target}
                )

    passed = (
        len(forbidden_tracked) == 0
        and len(secret_hits) == 0
        and len(metadata_emails) == 0
        and len(history_env) == 0
    )

    return {
        "report_type": "phase6_repo_security_and_link_audit",
        "tracked_file_count": len(tracked),
        "audited_file_count": len(files),
        "includes_untracked": include_untracked,
        "forbidden_tracked_files": forbidden_tracked,
        "secret_pattern_hits": secret_hits,
        "metadata_email_hits": metadata_emails,
        "git_history_env_files": sorted(set(history_env)),
        "broken_markdown_links": broken_links,
        "security_checks_passed": passed,
        "all_links_resolved": len(broken_links) == 0,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit SignSetu repo for secrets, forbidden files, PII, and links.")
    parser.add_argument("--report", type=Path, default=ROOT / "models" / "reports" / "phase6_repo_audit.json")
    parser.add_argument("--include-untracked", action="store_true", help="Also scan non-ignored candidate files before staging.")
    args = parser.parse_args()

    report = run_audit(include_untracked=args.include_untracked)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0 if report["security_checks_passed"] and report["all_links_resolved"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
