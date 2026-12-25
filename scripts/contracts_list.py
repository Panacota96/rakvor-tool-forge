#!/usr/bin/env python3
"""The list of fingerprints of the shared formats page and its sample case (tests/contracts/files.sha256).

    python scripts/contracts_list.py            write the list of the Rust template
    python scripts/contracts_list.py --check    exit 1 when it no longer matches the files (CI)

Every tool compares its own copy with the list in its test `contracts`.
"""

import argparse
import hashlib
import sys
from pathlib import Path

TEMPLATE = Path(__file__).resolve().parent.parent / "assets/template/rust"


def listing(root: Path) -> bytes:
    folder = root / "tests/contracts"
    files = {p.relative_to(folder).as_posix(): p.read_bytes() for p in (folder / "case").rglob("*") if p.is_file()}
    # Text, whose line endings may differ in a Windows checkout.
    files["docs/contracts.md"] = (root / "docs/contracts.md").read_bytes().replace(b"\r\n", b"\n")
    return "".join(f"{hashlib.sha256(files[k]).hexdigest()}  {k}\n" for k in sorted(files)).encode()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    target = TEMPLATE / "tests/contracts/files.sha256"
    fresh = listing(TEMPLATE)
    if not args.check:
        target.write_bytes(fresh)
        print(len(fresh.splitlines()), "files listed")
        return 0
    if target.read_bytes().replace(b"\r\n", b"\n") != fresh:
        print("tests/contracts/files.sha256 does not match: run python scripts/contracts_list.py, then pack_templates.py")
        return 1
    print("contracts list: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
