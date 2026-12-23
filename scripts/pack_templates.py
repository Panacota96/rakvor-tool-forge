#!/usr/bin/env python3
"""Packs assets/template/<profile>/ into assets/template-<profile>.tar.gz.b64 (one text file per profile).

Run before packaging the skill: skill uploads accept at most 200 files and no nested zip files, while each template
is a complete project of ~90 files. scaffold.py unpacks the text file on demand when assets/template/<profile>/ is
absent (as in an installed skill).

Usage: python scripts/pack_templates.py [--check | --stage DIR]
  --check      write nothing; exit 1 when a bundle does not hold exactly the files of its template (used by CI)
  --stage DIR  also copy the skill to DIR/<skill-name>/ without the unpacked templates, ready for package_skill.py
"""

from __future__ import annotations

import argparse
import base64
import gzip
import io
import shutil
import subprocess
import tarfile
import textwrap
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
PROFILES = ("python", "rust")


def tracked_files(profile_dir: Path) -> dict[str, int]:
    """Git-tracked files under profile_dir -> tar mode (0o775 if git records it executable, else 0o664).

    Packing only tracked files keeps caches (.ruff_cache, target/, .venv) out of the bundle, and taking the mode from
    the git index instead of the file system makes the bundle identical whether it is packed on Windows or Linux."""
    out = subprocess.run(["git", "ls-files", "-s", "-z", "--", "."], cwd=profile_dir, capture_output=True, check=True).stdout
    files = {}
    for entry in filter(None, out.decode("utf-8").split("\0")):
        meta, path = entry.split("\t", 1)
        files[path] = 0o775 if meta.split()[0] == "100755" else 0o664
    return files


def checkout_eol(profile_dir: Path) -> dict[str, bytes]:
    """Line ending each tracked text file gets in a plain (Linux, autocrlf off) checkout.

    That is what the bundle stores: CRLF where .gitattributes says eol=crlf (installer, PowerShell), LF otherwise.
    A Windows checkout with core.autocrlf=true holds CRLF copies of everything, so the working tree alone would give
    a different bundle on each OS. Files git stores with CRLF or as binary are packed as they are."""
    out = subprocess.run(["git", "ls-files", "--eol", "-z", "--", "."], cwd=profile_dir, capture_output=True, check=True).stdout
    eol = {}
    for entry in filter(None, out.decode("utf-8").split("\0")):
        meta, path = entry.split("\t", 1)
        # -text files (sample evidence) are packed byte for byte, as git keeps them.
        if meta.split()[0] == "i/lf" and "attr/-text" not in meta:
            eol[path] = b"\r\n" if "eol=crlf" in meta else b"\n"
    return eol


def bundle_path(profile_dir: Path) -> Path:
    return HERE / "assets" / f"template-{profile_dir.name}.tar.gz.b64"


def tar_bytes(profile_dir: Path) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tar:
        eol = checkout_eol(profile_dir)
        for rel, mode in sorted(tracked_files(profile_dir).items()):
            data = (profile_dir / rel).read_bytes()
            if rel in eol:
                data = data.replace(b"\r\n", b"\n").replace(b"\n", eol[rel])
            info = tarfile.TarInfo(rel)
            info.size, info.mode = len(data), mode
            info.mtime, info.uid, info.gid, info.uname, info.gname = 0, 0, 0, "", ""
            tar.addfile(info, io.BytesIO(data))
    return buf.getvalue()


def read_bundle(data: bytes) -> dict[str, tuple[int, bytes]]:
    """Path -> (mode, content) of each file in a tar. pack() writes only plain files, each once: refuse the rest,
    because scaffold.py would extract it."""
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:") as tar:
        for m in tar.getmembers():
            if not m.isreg():
                raise ValueError(f"{m.name}: not a plain file")
            if m.name in files:
                raise ValueError(f"{m.name}: in the bundle twice")
            files[m.name] = (m.mode, tar.extractfile(m).read())
    return files


def differences(profile_dir: Path, bundle: Path) -> list[str]:
    """What differs between a template and its bundle; empty when they match.

    Compares the files, not the compressed bytes: zlib builds (and zlib-ng in newer Pythons) compress differently."""
    if not bundle.is_file():
        return [f"{bundle.name} is missing"]
    want = read_bundle(tar_bytes(profile_dir))
    try:
        have = read_bundle(gzip.decompress(base64.b64decode(bundle.read_text(encoding="ascii"))))
    except (ValueError, OSError, EOFError, tarfile.TarError) as e:
        return [f"{bundle.name} is not a usable bundle: {e}"]
    out = [f"{p}: not in the bundle" for p in want.keys() - have.keys()]
    out += [f"{p}: only in the bundle" for p in have.keys() - want.keys()]
    out += [f"{p}: {'content' if want[p][1] != have[p][1] else 'mode'} differs"
            for p in want.keys() & have.keys() if want[p] != have[p]]
    return sorted(out)


def pack(profile_dir: Path) -> Path:
    buf = io.BytesIO()
    # mtime=0 in the gzip header too, so packing twice gives the same bytes.
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        gz.write(tar_bytes(profile_dir))
    out = bundle_path(profile_dir)
    out.write_text("\n".join(textwrap.wrap(base64.b64encode(buf.getvalue()).decode(), 76)) + "\n",
                   encoding="ascii", newline="\n")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--check", action="store_true")
    group.add_argument("--stage", type=Path)
    a = ap.parse_args()
    profiles = [d for d in sorted((HERE / "assets" / "template").iterdir()) if d.is_dir()]
    if a.check:
        stale = 0
        have = {p.name for p in profiles}
        packed = {p.name[len("template-"):-len(".tar.gz.b64")] for p in (HERE / "assets").glob("template-*.tar.gz.b64")}
        # scaffold.py falls back to the bundle, so a profile without its folder would go on being used unnoticed.
        for name in sorted((set(PROFILES) | packed) - have):
            print(f"assets/template/{name}/ is missing")
            stale += 1
        for d in profiles:
            diffs = differences(d, bundle_path(d))
            stale += bool(diffs)
            print(f"{bundle_path(d).name}: {'STALE' if diffs else 'ok'}")
            for line in diffs[:20]:
                print(f"  {line}")
            if len(diffs) > 20:
                print(f"  ... (+{len(diffs) - 20})")
        if stale:
            print("run: python scripts/pack_templates.py, then commit the bundles")
        return 1 if stale else 0
    for d in profiles:
        print(f"packed {pack(d).name}")
    if a.stage:
        dest = a.stage / HERE.name
        shutil.rmtree(dest, ignore_errors=True)
        shutil.copytree(HERE, dest, ignore=shutil.ignore_patterns("__pycache__", "template"))
        n = sum(1 for p in dest.rglob("*") if p.is_file())
        print(f"staged {dest} ({n} files)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
