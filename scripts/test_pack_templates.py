#!/usr/bin/env python3
"""Tests of pack_templates.py --check (run: python scripts/test_pack_templates.py)."""

from __future__ import annotations

import base64
import gzip
import subprocess
import sys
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


if __name__ == "__main__":
    test_check_reports_every_kind_of_difference()
    print("ok")
