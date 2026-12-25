#!/usr/bin/env python3
"""Takes one case through all eleven Rakvor tools, as an examiner would, and checks what passes between them.

    Triage -> HashInv -> MailAuth, PdfAuth, ImgAuth, AvAuth, CertCheck, RSMF -> Timeline -> Report -> Hub,
    then one altered result and altered evidence

It checks content, not only that a tool ran: a known date of each piece of evidence must reach the timeline under its
evidence id, and every finding of the six analysis tools must reach the
report with its severity. Python standard library only. The evidence is
invented: a message written here and the samples that come with the releases.

Usage: python scripts/suite_test.py --bin DIR [--work DIR]
  --bin DIR   folder searched (with its subfolders) for the command-line programs; each release unpacked into its own
              subfolder, with its examples/sample
  --work DIR  new or empty folder to work in (default: a temporary one)
Exit code 0 when every step holds, 1 otherwise. A tool that is missing is a failure.
Not covered: the desktop windows, the timestamp service (switched off here), and how Hub finds installed tools (it is
given their paths).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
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
# Tool, command, its sample, and the event that must reach the timeline: kind, time, and how many of them.
ANALYSES = [
    ("rv-mailauth", "analyze", "message.eml", "mail.date", "2026-11-02T09:00:00+00:00", 1),
    ("rv-pdfauth", "analyze", "edited-incremental.pdf", "pdf.info.modified", "2026-03-11T14:15:00+00:00", 1),
    ("rv-imgauth", "analyze", "iphone-like.heic", "exif.original", "2026-04-02T13:10:44+00:00", 1),
    ("rv-avauth", "analyze", "camera-original.mov", "media.tag.created", "2026-03-01T10:00:00+00:00", 1),
    ("rv-certcheck", "analyze", "leaf.crt", "cert.not_after", "2028-01-01T00:00:00+00:00", 1),
    ("rv-rsmf", "convert", "telegram/result.json", "chat.message", "2026-03-02T09:05:00+00:00", 1),
]
CASE_TOOLS = ["rv-hashinv", *(a[0] for a in ANALYSES), "rv-timeline", "rv-report", "rv-hub"]
TOOLS = ["rv-triage", *CASE_TOOLS]


class Suite:
    def __init__(self, programs: dict[str, Path], work: Path):
        self.programs, self.work = programs, work
        self.failed: list[str] = []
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
        if p.is_file() and p.suffix in ("", ".exe") and p.stem in TOOLS:
            if p.stem in found:
                sys.exit(f"error: two programs named {p.stem}: {found[p.stem]} and {p}")
            found[p.stem] = p.resolve()
    return found


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def lines(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]


def findings_of_runs(s: Suite, case: Path) -> Counter:
    """(evidence id, code, severity) of every finding in the tools' own technical reports."""
    found: Counter = Counter()
    for tool, *_ in ANALYSES:
        for f in (s.last_run(case, tool) / "reports" / "items").glob("*/technical.json"):
            d = load(f)
            found.update((d["item"]["evidence_id"], x["code"], x["severity"]) for x in d["findings"])
    return found


def the_way_of_a_case(s: Suite) -> None:
    evidence, case = s.work / "evidence", s.work / "case"
    evidence.mkdir()
    (evidence / "message.eml").write_text(EML, encoding="utf-8", newline="\n")
    for tool, _, sample, *_ in ANALYSES[1:]:
        shutil.copy(s.programs[tool].parent / "examples" / "sample" / "evidence" / sample, evidence)

    # 1. A collection and its log.
    source = s.programs["rv-triage"].parent / "examples" / "sample" / "source"
    code, out = s.run("rv-triage", "collect", "--source", source, "--case", "SUITE-1", "--out", s.work / "triage",
                      "--progress", "none")
    packages = list((s.work / "triage" / "reports").glob("*/package"))
    if not s.check("Triage collects a package", code == 0 and len(packages) == 1, out):
        return

    # 2. Registration.
    code, out = s.run("rv-hashinv", "scan", "-i", evidence, "-i", packages[0], "-r", "--case-dir", case, "--case",
                      "SUITE-1", "--jurisdiction", "fr", "--progress", "none")
    if not s.check("HashInv creates the case and registers the evidence", code in (0, 3), out):
        return
    items = load(case / "evidence" / "registry.json")["items"]
    ids = {Path(i["path"]).name: i["evidence_id"] for i in items if Path(i["path"]).parent.name == "evidence"}
    if not s.check("every sample has an evidence id", len(ids) == len(ANALYSES), str(ids)):
        return
    links = [e["details"] for e in lines(s.last_run(case, "rv-hashinv") / "logs" / "audit.jsonl")
             if e["action"] == "collection_linked"]
    s.check("HashInv recognises the Triage package and verifies its log",
            len(links) == 1 and links[0]["verification"] == "intact" and links[0]["items"]["matched"] > 0, json.dumps(links)[:2000])

    # 3. Analysis, each against the registry.
    for tool, command, sample, *_ in ANALYSES:
        code, out = s.run(tool, command, "--case-dir", case, "--evidence", ids[Path(sample).name], "--progress", "none")
        if not s.check(f"{tool} analyses its registered evidence", code in (0, 3) and "verified 1, mismatched 0" in out,
                       out):
            return

    # 4. Timeline: every run is read, none is left out because of its version, and each tool's own dates are there.
    runs = 1 + len(ANALYSES)
    code, out = s.run("rv-timeline", "build", "--case-dir", case, "--progress", "none")
    if not s.check("Timeline reads every run", code in (0, 3) and f"verified {runs}, excluded 0" in out, out):
        return
    built = s.last_run(case, "rv-timeline") / "reports"
    events = Counter((e["rakvor_evidence_id"], e["rakvor_kind"], e["datetime"]) for e in lines(built / "timeline.jsonl"))
    for tool, _, sample, kind, at, count in ANALYSES:
        want = (ids[Path(sample).name], kind, at)
        s.check(f"Timeline has the {kind} that {tool} read", events[want] == count, f"{want}: {events[want]} of {count}")

    # 5. Report: every finding of every tool, and the timeline's number of events.
    code, out = s.run("rv-report", "assemble", "--case-dir", case, "--progress", "none")
    if not s.check("Report is assembled from every run", code in (0, 3) and f"verified {runs + 1}, excluded 0" in out, out):
        return
    report = load(s.last_run(case, "rv-report") / "reports" / "expert-report.json")
    quoted = Counter((item["evidence_id"], f["code"], f["severity"]) for item in report["results"] for entry in item["entries"]
                     for f in entry["findings"])
    found = findings_of_runs(s, case)
    s.check("at least five of the samples have findings", len({i for i, _, _ in found}) >= 5, str(found))
    s.check("Report quotes every finding under its evidence id", not found - quoted, f"missing: {found - quoted}")
    total = load(built / "statistics.json")["timeline"]["events"]
    shown = find_key(report["timeline"], "events", lambda d: "runs_excluded" in d)
    s.check("Report shows Timeline's number of events", shown == total, f"{shown} instead of {total}")

    # 6. Every tool agrees that the case is intact, and Hub asks each tool about its own run.
    for tool in CASE_TOOLS:
        code, out = s.run(tool, "verify-case", case)
        s.check(f"{tool} verify-case: intact", code == 0, out)
    code, out = s.run("rv-hashinv", "verify-case", case, "--rehash")
    s.check("the evidence still matches the registry", code == 0, out)
    hub = ["verify", "--case-dir", case, "--progress", "none"]
    for tool in CASE_TOOLS[:-1]:
        hub += ["--tool-exe", f"{tool}={s.programs[tool]}"]
    code, out = s.run("rv-hub", *hub)
    figures = load(s.last_run(case, "rv-hub") / "reports" / "statistics.json")
    codes, agreed = figures["findings_by_code"], find_key(figures, "crosscheck_agreed", lambda d: True)
    wrong = {"TOOL_VERIFY_DISAGREES", "CROSSCHECK_UNAVAILABLE", "RUN_OUTPUT_CHANGED"} & set(codes)
    s.check("Hub and each run's own tool agree", code in (0, 3) and not wrong and agreed == runs + 2,
            f"agreed {agreed} of {runs + 2}, {codes}\n{out}")

    # 7. One altered result: every tool says so, and neither Timeline nor Report uses it.
    altered = s.last_run(case, "rv-mailauth")
    target = next(iter(sorted((altered / "reports" / "items").glob("*/technical.json"))))
    original = target.read_bytes()
    target.write_bytes(original.replace(b"example.org", b"example.com", 1))
    s.check("the alteration changed the file", target.read_bytes() != original)
    for tool in CASE_TOOLS:
        code, out = s.run(tool, "verify-case", case)
        s.check(f"{tool} verify-case: reports the altered result", code == 3, out)
    code, out = s.run("rv-timeline", "build", "--case-dir", case, "--progress", "none")
    s.check("Timeline leaves the altered run out and says so", code == 3 and "digest_mismatch" in out, out)
    code, out = s.run("rv-report", "assemble", "--case-dir", case, "--progress", "none")
    report = load(s.last_run(case, "rv-report") / "reports" / "expert-report.json")
    left_out = [r["reason"] for r in report["annexes"]["runs"] if altered.name in r["run_id"]]
    s.check("Report leaves the altered run out and says so", code == 3 and left_out == ["digest_mismatch"],
            f"{left_out}\n{out}")
    target.write_bytes(original)

    # 8. Altered evidence: the registry's tool and the tool that analyses it both say so.
    message = evidence / "message.eml"
    message.write_text(EML.replace("09:00", "10:00"), encoding="utf-8", newline="\n")
    code, out = s.run("rv-hashinv", "verify-case", case, "--rehash")
    s.check("altered evidence is reported", code == 3 and "sha256 differs from the registry" in out, out)
    code, out = s.run("rv-mailauth", "analyze", "--case-dir", case, "--evidence", ids["message.eml"], "--progress", "none")
    s.check("MailAuth reports evidence that differs from the registry", "verified 0, mismatched 1" in out, out)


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
            tag = programs[t].parent / "RELEASE"  # written by the workflow: the release the program came from
            want = tag.read_text(encoding="utf-8").strip().lstrip("v") if tag.is_file() else None
            s.check(f"{t} starts: {out.strip()}", code == 0 and out.split()[:1] == [t], out)
            if want is None:
                print(f"note  {t}: version not compared with its release (no RELEASE file next to it)")
            else:
                s.check(f"{t} is the version of its release", out.split()[1:2] == [want], f"{out} instead of {want}")
        the_way_of_a_case(s)
    print(f"FAILED: {len(s.failed)}" if s.failed else "all steps held")
    return 1 if s.failed else 0


if __name__ == "__main__":
    sys.exit(main())
