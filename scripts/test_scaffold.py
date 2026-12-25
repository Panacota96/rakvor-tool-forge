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


def test_gui_help_is_checked_rust() -> None:
    """A scaffolded Rust tool passes the in-app help check (R-045); it fails when a GUI field loses its help in one
    language, when the form draws a field the registry does not list, or when an entry is orphaned."""
    import json
    sys.path.insert(0, str(SCAFFOLD.parent))
    import validate_project as vp

    name = "in-app help: every GUI field"

    def failed(project: Path) -> list[dict]:
        r = vp.Report()
        vp.static_checks(project, r)
        return [c for c in r.failed if c["name"].startswith(name)]

    with tempfile.TemporaryDirectory(prefix="forge-scaffold-test-") as tmp:
        project = scaffold("rust", Path(tmp))
        help_rs = project / "src/gui/src/help.rs"
        reference = SCAFFOLD.parent.parent / "assets/template/rust/src/gui/src/help.rs"
        assert help_rs.read_bytes() == reference.read_bytes(), "help.rs must stay generic (byte-identical)"
        assert not failed(project), failed(project)
        es = project / "i18n/es.json"
        original = es.read_text(encoding="utf-8")
        cat = json.loads(original)
        del cat["help"]["main"]["field"]["examiner"]["meaning"]
        es.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
        assert any("es: help.main.field.examiner.meaning" in c["detail"] for c in failed(project)), failed(project)
        cat = json.loads(original)
        cat["help"]["main"]["field"]["gone"] = cat["help"]["main"]["field"]["examiner"]
        es.write_text(json.dumps(cat, ensure_ascii=False, indent=2), encoding="utf-8")
        assert any("help.main.field.gone is orphaned" in c["detail"] for c in failed(project)), failed(project)
        es.write_text(original, encoding="utf-8")
        app = project / "src/gui/src/app.rs"
        extra = 'fn x(h: &crate::help::Help, r: egui::Response) { h.field_tip(r, "main", "new_field"); }'
        app.write_text(app.read_text(encoding="utf-8") + extra, encoding="utf-8")
        assert any("main.new_field" in c["detail"] for c in failed(project)), failed(project)


def check_pinned_actions(profile: str) -> None:
    """A scaffolded tool has every action pinned by commit; the validator names one that goes back to a tag."""
    sys.path.insert(0, str(SCAFFOLD.parent))
    import validate_project as vp

    def warned(project: Path) -> list[str]:
        r = vp.Report()
        vp.static_checks(project, r)
        return [w["detail"] for w in r.warnings if w["name"].startswith("workflow actions are pinned")]

    with tempfile.TemporaryDirectory(prefix="forge-scaffold-test-") as tmp:
        project = scaffold(profile, Path(tmp))
        assert not warned(project), warned(project)
        wf = project / ".github/workflows/advisories.yml"
        fine = ["example/action@" + "a" * 40 + " # v1", '"./local@v1"', "docker://alpine@sha256:" + "b" * 64]
        original = wf.read_text(encoding="utf-8")
        wf.write_text(original + "      # - uses: old/action@v1\n" + "".join(f"      - uses: {u}\n" for u in fine), encoding="utf-8")
        assert not warned(project), warned(project)
        bad = ["docker://alpine:3", "example/action@" + "a" * 40 + "-dev", "example/action@v1", "example/none"]
        wf.with_name("deploy.yaml").write_text("".join(f"      - uses: {u}\n" for u in bad), encoding="utf-8")
        assert warned(project) == [", ".join(bad)], warned(project)


def test_pinned_actions_python() -> None:
    check_pinned_actions("python")


def test_pinned_actions_rust() -> None:
    check_pinned_actions("rust")


def test_contracts_are_copied_unchanged_rust() -> None:
    """The shared formats page, its sample case and the release check keep their bytes and names in a new tool."""
    reference = SCAFFOLD.parent.parent / "assets" / "template" / "rust"
    with tempfile.TemporaryDirectory(prefix="forge-scaffold-test-") as tmp:
        project = scaffold("rust", Path(tmp))

        def shared(root: Path) -> dict[str, bytes]:
            files = [p for p in (root / "tests/contracts").rglob("*") if p.is_file()]
            files += [root / "docs/contracts.md", root / "scripts/check_timeline_version.py"]
            return {p.relative_to(root).as_posix(): p.read_bytes() for p in files}

        assert len(shared(reference)) > 50
        assert shared(project) == shared(reference)
        assert "rv_review_example_core" in (project / "src/core/tests/contracts.rs").read_text(encoding="utf-8")


def test_release_check_reads_every_row() -> None:
    sys.path.insert(0, str(SCAFFOLD.parent.parent / "assets/template/rust/scripts"))
    import check_timeline_version as check

    def table(rows: int, second: str) -> str:
        return ('const TABLE: [(&str, Versions, ReadFn); %d] = [\n    ("rv-hashinv", &[(0, 7)], a),\n    %s\n];\n' % (rows, second))

    assert check.known_versions(table(2, '("rv-mailauth", &[(0, 3), (0, 4)], b),')) == {
        "rv-hashinv": {(0, 7)}, "rv-mailauth": {(0, 3), (0, 4)}}
    assert check.known_versions(table(2, '("rv-mailauth", MAIL, b),')) == {}, "a row it cannot read"


if __name__ == "__main__":
    test_contracts_are_copied_unchanged_rust()
    test_release_check_reads_every_row()
    test_repo_url_reaches_licence_files_python()
    test_repo_url_reaches_licence_files_rust()
    test_community_files_python()
    test_community_files_rust()
    test_gui_help_is_checked_rust()
    test_pinned_actions_python()
    test_pinned_actions_rust()
    print("ok")
