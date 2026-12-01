#!/usr/bin/env python3
"""Tests of scaffold.py itself (run: python -m pytest scripts/test_scaffold.py, or python scripts/test_scaffold.py).

The full checks of a scaffolded project (fmt, clippy, tests, deny, validator) stay in README "Changing the forge".
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

SCAFFOLD = Path(__file__).resolve().parent / "scaffold.py"
REPO_URL = "https://github.com/example-org/rv-review-example"


def scaffold(profile: str, out: Path, *extra: str) -> Path:
    subprocess.run(
        [sys.executable, str(SCAFFOLD), "--profile", profile, "--name", "rv-review-example",
         "--title", "RV Review Example", "--description", "Scaffold test project.", "--out", str(out), *extra],
        check=True, capture_output=True, text=True)
    return out / "rv-review-example"


def check_licence_urls(profile: str) -> None:
    with tempfile.TemporaryDirectory(prefix="forge-scaffold-test-") as tmp:
        custom = scaffold(profile, Path(tmp) / "custom", "--repo-url", REPO_URL)
        default = scaffold(profile, Path(tmp) / "default")
        for f in ("LICENSE", "COMMERCIAL.md"):
            text = (custom / f).read_text(encoding="utf-8")
            assert REPO_URL in text, f"{profile} {f}: --repo-url not written"
            assert "github.com/Panacota96/" not in text, f"{profile} {f}: reference URL left"
            assert "rv-hashinv" not in text, f"{profile} {f}: reference name left"
            assert "https://github.com/Panacota96/rv-review-example" in (default / f).read_text(encoding="utf-8"), \
                f"{profile} {f}: default URL changed"
        notice = (custom / "LICENSE").read_text(encoding="utf-8").splitlines()[0]
        assert notice == f"Required Notice: Copyright 2026 Rakvor ({REPO_URL})", notice
        assert (custom / "COMMERCIAL.md").read_text(encoding="utf-8").count(f"<{REPO_URL}/issues>") == 3


def test_repo_url_reaches_licence_files_python() -> None:
    check_licence_urls("python")


def test_repo_url_reaches_licence_files_rust() -> None:
    check_licence_urls("rust")


def check_community_files(profile: str) -> None:
    """Issue forms and PR template reach the project unchanged (byte-identical in both profiles), with no tool name
    inside, and the validator warns when one is missing (R-031)."""
    sys.path.insert(0, str(SCAFFOLD.parent))
    import validate_project as vp

    reference = SCAFFOLD.parent.parent / "assets" / "template" / "rust"
    with tempfile.TemporaryDirectory(prefix="forge-scaffold-test-") as tmp:
        project = scaffold(profile, Path(tmp))
        for rel in vp.COMMUNITY_FILES:
            data = (project / rel).read_bytes()
            assert data == (reference / rel).read_bytes(), f"{profile} {rel}: differs from the Rust template's copy"
            assert b"rv-review-example" not in data and b"\r\n" not in data, f"{profile} {rel}: not generic LF text"
        name = "issue forms and pull request template"
        r = vp.Report()
        vp.static_checks(project, r)
        assert not [w for w in r.warnings if w["name"].startswith(name)], r.warnings
        (project / vp.COMMUNITY_FILES[1]).unlink()
        r = vp.Report()
        vp.static_checks(project, r)
        warned = [w for w in r.warnings if w["name"].startswith(name)]
        assert warned and vp.COMMUNITY_FILES[1] in warned[0]["detail"], r.warnings
        assert not [c for c in r.failed if c["name"].startswith(name)], "must stay a warning"


def test_community_files_python() -> None:
    check_community_files("python")


def test_community_files_rust() -> None:
    check_community_files("rust")


if __name__ == "__main__":
    test_repo_url_reaches_licence_files_python()
    test_repo_url_reaches_licence_files_rust()
    test_community_files_python()
    test_community_files_rust()
    print("ok")
