#!/usr/bin/env python3
"""Tests of pack_templates.py --check (run: python scripts/test_pack_templates.py)."""

from __future__ import annotations

import base64
import gzip
import io
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pack_templates as pt


def test_check_reports_every_kind_of_difference() -> None:
    with tempfile.TemporaryDirectory(prefix="forge-pack-test-") as tmp:
        template = Path(tmp) / "demo"
        template.mkdir()
        (template / "a.txt").write_bytes(b"one\n")
        (template / "b.txt").write_bytes(b"two\n")

        def git(*args: str) -> None:
            subprocess.run(["git", *args], cwd=template, check=True, capture_output=True)

        def write_bundle(level: int) -> None:
            raw = gzip.compress(pt.tar_bytes(template), compresslevel=level, mtime=0)
            bundle.write_text(base64.encodebytes(raw).decode("ascii"), encoding="ascii")

        git("init", "-q")
        git("add", "-A")
        bundle = Path(tmp) / "template-demo.tar.gz.b64"
        assert pt.differences(template, bundle) == ["template-demo.tar.gz.b64 is missing"]
        for level in (1, 9):  # other compressed bytes, same files
            write_bundle(level)
            assert pt.differences(template, bundle) == []

        (template / "a.txt").write_bytes(b"changed\n")
        (template / "c.txt").write_bytes(b"new\n")
        (template / "b.txt").unlink()
        git("add", "-A")
        assert pt.differences(template, bundle) == [
            "a.txt: content differs", "b.txt: only in the bundle", "c.txt: not in the bundle"]

        write_bundle(9)
        git("update-index", "--chmod=+x", "a.txt")
        assert pt.differences(template, bundle) == ["a.txt: mode differs"]


def test_check_refuses_links_duplicates_and_damage() -> None:
    def bundle_with(*members: tarfile.TarInfo) -> bytes:
        buf = io.BytesIO()
        with tarfile.open(fileobj=buf, mode="w") as tar:
            for m in members:
                tar.addfile(m, io.BytesIO(b""))
        return buf.getvalue()

    link = tarfile.TarInfo("link")
    link.type, link.linkname = tarfile.SYMTYPE, "../outside"
    for data, why in ((bundle_with(link), "not a plain file"),
                      (bundle_with(tarfile.TarInfo("a"), tarfile.TarInfo("a")), "twice")):
        try:
            pt.read_bundle(data)
        except ValueError as e:
            assert why in str(e), e
        else:
            raise AssertionError(why)
    with tempfile.TemporaryDirectory(prefix="forge-pack-test-") as tmp:
        subprocess.run(["git", "init", "-q", tmp], check=True, capture_output=True)
        bundle = Path(tmp) / "template-demo.tar.gz.b64"
        bundle.write_text("bm90IGd6aXA=\n", encoding="ascii")
        assert "not a usable bundle" in pt.differences(Path(tmp), bundle)[0]


def test_untouched_files_keep_their_bytes() -> None:
    """-text files (sample evidence) are never normalised: a CRLF in one is a real change."""
    with tempfile.TemporaryDirectory(prefix="forge-pack-test-") as tmp:
        root = Path(tmp)
        (root / ".gitattributes").write_bytes(b"* text=auto eol=lf\nevidence.txt -text\n")
        (root / "evidence.txt").write_bytes(b"one\n")
        (root / "note.txt").write_bytes(b"one\n")
        for args in (["init", "-q"], ["add", "-A"]):
            subprocess.run(["git", *args], cwd=root, check=True, capture_output=True)
        for name in ("evidence.txt", "note.txt"):
            (root / name).write_bytes(b"one\r\n")
        files = pt.read_bundle(pt.tar_bytes(root))
        assert files["evidence.txt"][1] == b"one\r\n"
        assert files["note.txt"][1] == b"one\n"


if __name__ == "__main__":
    test_check_reports_every_kind_of_difference()
    test_check_refuses_links_duplicates_and_damage()
    test_untouched_files_keep_their_bytes()
    print("ok")
