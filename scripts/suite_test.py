#!/usr/bin/env python3
"""Takes one case through the Rakvor tools together, as an examiner would, and checks what passes between them.

    Triage (sample folder) -> HashInv -> MailAuth -> Timeline -> Report -> Hub, then one altered file

Python standard library only. Evidence is invented and lives in the work folder.

Usage: python scripts/suite_test.py --bin DIR [--triage-source DIR] [--work DIR]
  --bin DIR            folder searched (with its subfolders) for the command-line programs rv-*.exe / rv-*
  --triage-source DIR  rv-triage's examples/sample/source; without it the collection step is left out and said so
  --work DIR           new or empty folder to work in (default: a temporary one)
Exit code 0 when every step holds, 1 otherwise. A step that did not run never counts as passed: it is listed.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

EML = """\
From: Ana Example <ana@example.org>
To: Luis Example <luis@example.net>
Subject: Synthetic message
Date: Mon, 02 Nov 2026 09:00:00 +0000
Message-ID: <1@example.org>
MIME-Version: 1.0
Content-Type: text/plain; charset=utf-8

This message was written for the test of the Rakvor tools together.
"""
TOOLS = ["rv-hashinv", "rv-mailauth", "rv-timeline", "rv-report", "rv-hub"]


class Suite:
    def __init__(self, programs: dict[str, Path], work: Path):
        self.programs, self.work = programs, work
        self.failed: list[str] = []
        self.skipped: list[str] = []
        self.env = {**os.environ, "RV_NO_TIMESTAMP": "1", "RV_NO_UPDATE_CHECK": "1",
                    "COMPUTERNAME": "SUITE-TEST", "USERNAME": "examiner", "RV_HUB_DATA_DIR": str(work / "hub-data")}

    def run(self, tool: str, *args: object) -> tuple[int, str]:
        p = subprocess.run([str(self.programs[tool]), *map(str, args)], cwd=self.work, env=self.env, timeout=300,
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        return p.returncode, p.stdout.decode("utf-8", "replace")

    def check(self, what: str, ok: bool, detail: str = "") -> bool:
        print(f"{'ok  ' if ok else 'FAIL'}  {what}")
        if not ok:
            self.failed.append(what)
            for line in detail.strip().splitlines()[-25:]:
                print(f"      | {line}")
        return ok

    def last_run(self, case: Path, tool: str) -> Path | None:
        runs = sorted(p for p in (case / "runs" / tool).glob("*") if p.is_dir())
        return runs[-1] if runs else None


def find_programs(folder: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    for p in sorted(folder.rglob("rv-*")):
        if p.is_file() and p.suffix in ("", ".exe") and p.stem in [*TOOLS, "rv-triage"]:
            if p.stem in found:
                sys.exit(f"error: two programs named {p.stem}: {found[p.stem]} and {p}")
            found[p.stem] = p.resolve()
    return found


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def the_way_of_a_case(s: Suite, triage_source: Path | None) -> None:
    evidence, case = s.work / "evidence", s.work / "case"
    evidence.mkdir()
    (evidence / "message.eml").write_text(EML, encoding="utf-8", newline="\n")
    inputs = ["-i", evidence]

    # 1. A collection and its log.
    package = None
    if triage_source is None or "rv-triage" not in s.programs:
        s.skipped.append("RV Triage: collection and its link to the case")
    else:
        code, out = s.run("rv-triage", "collect", "--source", triage_source, "--case", "SUITE-1", "--out",
                          s.work / "triage", "--progress", "none")
        packages = list((s.work / "triage" / "reports").glob("*/package"))
        if s.check("Triage collects a package", code == 0 and len(packages) == 1, out):
            package = packages[0]
            inputs += ["-i", package]

    # 2. Registration.
    code, out = s.run("rv-hashinv", "scan", *inputs, "-r", "--case-dir", case, "--case", "SUITE-1", "--jurisdiction",
                      "fr", "--progress", "none")
    if not s.check("HashInv creates the case and registers the evidence", code in (0, 3), out):
        return
    items = load(case / "evidence" / "registry.json")["items"]
    mail = [i["evidence_id"] for i in items if i["path"].endswith("message.eml")]
    s.check("the message has one evidence id", len(mail) == 1, str(mail))
    if package:
        audit = s.last_run(case, "rv-hashinv") / "logs" / "audit.jsonl"
        links = [e for e in map(json.loads, audit.read_text(encoding="utf-8").splitlines())
                 if e["action"] == "collection_linked"]
        s.check("HashInv recognises the Triage package and verifies its log",
                len(links) == 1 and '"intact"' in json.dumps(links[0]["details"]), json.dumps(links)[:2000])

    # 3. Analysis, against the registry.
    code, out = s.run("rv-mailauth", "analyze", "--case-dir", case, "--evidence", mail[0] if mail else "E0001",
                      "--progress", "none")
    s.check("MailAuth analyses the registered message", code in (0, 3) and "verified 1, mismatched 0" in out, out)

    # 4. Timeline: both runs are read, none is left out because of its version.
    code, out = s.run("rv-timeline", "build", "--case-dir", case, "--progress", "none")
    s.check("Timeline is built", code in (0, 3), out)
    s.check("Timeline reads every run", "excluded: " not in out and "verified 2, excluded 0" in out, out)
    run = s.last_run(case, "rv-timeline")
    events = load(run / "reports" / "statistics.json")["timeline"]["events"] if run else None
    s.check("Timeline has events", bool(events), out)

    # 5. Report: quotes the timeline with the same number of events.
    code, out = s.run("rv-report", "assemble", "--case-dir", case, "--progress", "none")
    s.check("Report is assembled from every run", code in (0, 3) and "verified 3, excluded 0" in out, out)
    run = s.last_run(case, "rv-report")
    expert = run / "reports" / "expert-report.json" if run else None
    if s.check("Report writes its data file", bool(expert and expert.is_file()), out):
        summary = find_key(load(expert), "events", lambda d: "runs_excluded" in d)
        s.check("Report shows Timeline's number of events", summary == events, f"{summary} instead of {events}")

    # 6. Every tool agrees that the case is intact.
    for tool in TOOLS:
        code, out = s.run(tool, "verify-case", case)
        s.check(f"{tool} verify-case: intact", code == 0, out)
    code, out = s.run("rv-hashinv", "verify-case", case, "--rehash")
    s.check("the evidence still matches the registry", code == 0, out)

    # 7. One altered result: everyone must say so, and nobody uses it.
    target = next(iter(sorted((s.last_run(case, "rv-mailauth") / "reports" / "items").glob("*/technical.json"))))
    original = target.read_bytes()
    target.write_bytes(original.replace(b"example.org", b"example.com", 1))
    s.check("the alteration changed the file", target.read_bytes() != original)
    for tool in TOOLS:
        code, out = s.run(tool, "verify-case", case)
        s.check(f"{tool} verify-case: reports the altered result", code == 3, out)
    code, out = s.run("rv-timeline", "build", "--case-dir", case, "--progress", "none")
    s.check("Timeline leaves the altered run out and says so", code == 3 and "digest_mismatch" in out, out)
    target.write_bytes(original)

    # 8. Altered evidence.
    message = evidence / "message.eml"
    message.write_text(EML.replace("09:00", "10:00"), encoding="utf-8", newline="\n")
    code, out = s.run("rv-hashinv", "verify-case", case, "--rehash")
    s.check("altered evidence is reported", code == 3 and "sha256 differs from the registry" in out, out)


def find_key(value: object, key: str, where) -> object:
    """The first `key` of a JSON object for which `where(object)` holds."""
    if isinstance(value, dict):
        if key in value and where(value):
            return value[key]
        value = list(value.values())
    for v in value if isinstance(value, list) else []:
        found = find_key(v, key, where)
        if found is not None:
            return found
    return None


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--bin", required=True, type=Path)
    ap.add_argument("--triage-source", type=Path)
    ap.add_argument("--work", type=Path)
    a = ap.parse_args()
    programs = find_programs(a.bin)
    missing = [t for t in TOOLS if t not in programs]
    if missing:
        print(f"error: not found in {a.bin}: {', '.join(missing)}")
        return 1
    if a.work and a.work.exists() and any(a.work.iterdir()):
        print(f"error: {a.work} is not empty")
        return 1
    with tempfile.TemporaryDirectory(prefix="rakvor-suite-", ignore_cleanup_errors=True) as tmp:
        work = (a.work or Path(tmp)).resolve()
        work.mkdir(parents=True, exist_ok=True)
        s = Suite(programs, work)
        for t in programs:
            code, out = s.run(t, "--version")
            s.check(f"{t} starts: {out.strip()}", code == 0 and out.startswith(t), out)
        the_way_of_a_case(s, a.triage_source.resolve() if a.triage_source else None)
    for x in s.skipped:
        print(f"NOT RUN  {x}")
    print(f"{'FAILED: ' + str(len(s.failed)) if s.failed else 'all steps held'}"
          f"{', ' + str(len(s.skipped)) + ' not run' if s.skipped else ''}")
    return 1 if s.failed or s.skipped else 0


if __name__ == "__main__":
    sys.exit(main())
