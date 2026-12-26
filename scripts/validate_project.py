#!/usr/bin/env python3
"""Checks that a generated Rakvor tool meets the forge contract.

Usage:
  python validate_project.py <project-dir>              static checks (seconds)
  python validate_project.py <project-dir> --run        + builds and runs the CLI on examples/sample (minutes)
  python validate_project.py <project-dir> --run --tests  + the project's own test suite
  add --json for machine-readable output (used by graders / CI)

Exit code 0 when every check passes, 1 otherwise. Standard library only (jsonschema/blake3 used if installed).
The project's .forge.json (written by scaffold.py) says which profile it is and how to call the CLI.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REQUIRED_FILES = [
    "README.md", "CHANGELOG.md", "CONTRIBUTING.md", "LICENSE", "COMMERCIAL.md", "NOTICE", "SECURITY.md",
    ".gitattributes", ".gitignore", ".forge.json", ".github/workflows/ci.yml", ".github/workflows/release.yml", "packaging/windows/installer.iss",
    "release-please-config.json", ".release-please-manifest.json",
    "schemas/statistics.schema.json", "schemas/item-technical.schema.json", "schemas/item-summary.schema.json",
    "schemas/item-custody.schema.json", "schemas/case.schema.json", "schemas/registry.schema.json", "tests/fake_tsa.py",
    "docs/architecture.md", "docs/forensic-audit.md", "docs/reports.md", "docs/usage-cli.md", "docs/usage-gui.md",
    "docs/development.md", "docs/adr/0001-language.md", "docs/case-folder.md",
    "docs/theory.md", "docs/admissibility.md", "docs/installation.md", "docs/usage.md",
    "examples/README.md", "examples/sample/expected_hashes.csv", "examples/sample/run.sh", "examples/sample/run.ps1",
    "tests/verify_chain.py", "tests/validate_reports.py",
]
REQUIRED_DIRS = ["src", "docs", "tests", "examples", "examples/sample/evidence"]
# GitHub issue forms and PR template (R-031), byte-identical in every tool. A warning, not a failure, until the R-031
# rollout has put them in every tool; then they move into REQUIRED_FILES.
COMMUNITY_FILES = [
    ".github/ISSUE_TEMPLATE/bug_report.yml", ".github/ISSUE_TEMPLATE/wrong_signal.yml",
    ".github/ISSUE_TEMPLATE/feature_request.yml", ".github/ISSUE_TEMPLATE/documentation.yml",
    ".github/ISSUE_TEMPLATE/config.yml", ".github/pull_request_template.md",
]
# The formats the tools share, with the sample case every tool reads in its tests, and the check that RV Timeline
# reads this version before it is released. Byte-identical in every Rust tool; a warning until all of them have it.
CONTRACT_FILES = [
    "docs/contracts.md", "src/core/tests/contracts.rs", "tests/contracts/files.sha256",
    "tests/contracts/case/case.json", "scripts/check_timeline_version.py", ".github/workflows/timeline-version.yml",
]
# Collection tools (input_mode "collection", e.g. RV Triage) read a live system or a volume, not evidence files: their
# sample is a folder laid out like the source they read (examples/sample/source), and the main verb takes --source.
COLLECTION_SAMPLE = "examples/sample/source"
EVIDENCE_INPUT_FLAGS = ("--input", "--input-list", "--recursive", "--evidence")


def input_mode(forge: dict | None) -> str:
    """'evidence' (default: -i files/folders), 'case' (the verb works on a case folder) or 'collection'."""
    return (forge or {}).get("input_mode") or "evidence"


def sample_dir(root: Path, forge: dict | None) -> Path:
    return root / (COLLECTION_SAMPLE if input_mode(forge) == "collection" else "examples/sample/evidence")


def sample_input(root: Path, forge: dict | None, out: Path) -> list:
    """The input arguments of a standalone sample run writing to `out` (not used in case mode)."""
    if input_mode(forge) == "collection":
        return ["--source", sample_dir(root, forge), "-o", out]
    return ["-i", sample_dir(root, forge), "-r", "-o", out]
HELP_SECTIONS = ["DESCRIPTION:", "EXAMPLES:", "EXIT CODES:", "FILES WRITTEN:", "FORENSIC NOTES:"]
COMMON_FLAGS = ["--input", "--input-list", "--recursive", "--hash", "--out", "--lang", "--actor", "--case", "--progress",
                "--jurisdiction", "--tsa-url", "--no-timestamp", "--sign-cert", "--case-dir", "--evidence"]
CASE_FINDINGS = ["EVIDENCE_HASH_MISMATCH_WITH_CASE", "EVIDENCE_NOT_IN_CASE_REGISTRY"]
GENESIS = "0" * 64
SKIP_PARTS = {"target", ".venv", "dist", "node_modules", ".git"}


class Report:
    def __init__(self) -> None:
        self.checks: list[dict] = []
        self.warnings: list[dict] = []

    def add(self, name: str, passed: bool, detail: str = "") -> bool:
        self.checks.append({"name": name, "passed": bool(passed), "detail": detail})
        return bool(passed)

    def warn(self, name: str, passed: bool, detail: str = "") -> bool:
        """A check that is reported but does not fail the validation (yet)."""
        if not passed:
            self.warnings.append({"name": name, "detail": detail})
        self.add(name + ("" if passed else " (warning only)"), True, "")
        return bool(passed)

    @property
    def failed(self) -> list[dict]:
        return [c for c in self.checks if not c["passed"]]


POLYFORM_TITLE = "PolyForm Noncommercial License 1.0.0"


def licence_ok(text: str) -> bool:
    """LICENSE is the PolyForm Noncommercial 1.0.0 text, starting with its title line (`# ` optional) or with the
    licensor's `Required Notice:` line followed by it, and carrying a `Required Notice: Copyright …` line."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    # The licence body quotes an example notice ("> Required Notice: …"); the licensor's own is a line of its own.
    notice = any(line.startswith("Required Notice: Copyright") for line in lines)
    if lines and lines[0].startswith("Required Notice:"):
        lines = lines[1:]
    starts = bool(lines) and lines[0].lstrip("# ").strip() == POLYFORM_TITLE
    headings = {line.lstrip("# ").strip() for line in lines}
    whole = {"Acceptance", "Noncommercial Purposes", "Definitions"} <= headings  # first and last sections present
    return starts and whole and notice


def read(p: Path) -> str:
    try:
        return p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


# ---------------------------------------------------------------- in-app help (R-045)

HELP_PANEL_KEYS = ("open", "open_tip", "title", "close", "screens", "purpose", "steps", "fields", "required_note",
                   "col_field", "col_meaning", "col_required", "col_input", "col_validation", "yes", "no", "button",
                   "default", "outputs", "read_only", "guide", "guide_file", "guide_open", "guide_missing", "escape")
HELP_REGISTRY = "src/gui/src/help_fields.rs"
HELP_MODULE = "src/gui/src/help.rs"


def help_registry(text: str) -> list[tuple[str, list[tuple[str, str]]]]:
    """The screens of src/gui/src/help_fields.rs: [(screen id, [(field id, ui label key), ...]), ...]."""
    screens = []
    for chunk in re.split(r"\bScreen\s*\{", text)[1:]:
        sid = re.search(r'id:\s*"([^"]+)"', chunk)
        if sid:
            screens.append((sid.group(1), re.findall(r'\bfield\(\s*"([^"]+)"\s*,\s*"([^"]+)"\s*,?\s*\)', chunk)))
    return screens


def help_source_fields(src: str, calls: tuple[str, ...] = (".field_tip(", ".field_label(")) -> list[tuple[str, str]]:
    """(screen, id) of every `.field_tip(.., "screen", "id")` / `.field_label("screen", "id")` call (as help.rs)."""
    s = re.sub(r"\s+", "", src)
    out = []
    for call in calls:
        for m in re.finditer(re.escape(call), s):
            rest, depth, end = s[m.end():], 0, None
            for j, c in enumerate(rest):
                if c == "(":
                    depth += 1
                elif c == ")":
                    if depth == 0:
                        end = j
                        break
                    depth -= 1
            lits = rest[:end].split('"')[1::2]
            if len(lits) >= 2:
                out.append((lits[-2], lits[-1]))
    return out


def help_problems(root: Path, cats: dict) -> list[str]:
    """What help::problems and help::source_problems check, for a project that may not run its own tests: every
    registered field has meaning, input and a required flag (yes/no/button, equal in every language; a default when
    optional, a validation when required) in en, es and fr, every screen its title, purpose, steps and outputs, no
    help entry is orphaned, and the registry matches the field_tip / field_label calls of the GUI source."""
    screens = help_registry(read(root / HELP_REGISTRY))
    out = [] if screens else [f"{HELP_REGISTRY}: no Screen {{ id, fields }} found"]
    nonempty = lambda v: isinstance(v, str) and v.strip() != ""  # noqa: E731
    for lang in ("en", "es", "fr"):
        cat = cats.get(lang, {})
        help_ = cat.get("help", {})
        out += [f"{lang}: help.panel.{k} missing" for k in HELP_PANEL_KEYS if not nonempty(help_.get("panel", {}).get(k))]
        for sid, fields in screens:
            h = help_.get(sid, {})
            out += [f"{lang}: help.{sid}.{k} missing" for k in ("title", "purpose") if not nonempty(h.get(k))]
            for k in ("steps", "outputs"):
                v = h.get(k)
                ref = cats.get("en", {}).get("help", {}).get(sid, {}).get(k)
                if not (isinstance(v, list) and v and all(nonempty(x) for x in v)):
                    out.append(f"{lang}: help.{sid}.{k} must be a list of texts")
                elif isinstance(ref, list) and len(ref) != len(v):
                    out.append(f"{lang}: help.{sid}.{k} has {len(v)} items, en has {len(ref)}")
            for fid, label in fields:
                e = h.get("field", {}).get(fid, {})
                at = f"{lang}: help.{sid}.field.{fid}"
                out += [f"{at}.{k} missing" for k in ("meaning", "input") if not nonempty(e.get(k))]
                req = e.get("required")
                en_req = cats.get("en", {}).get("help", {}).get(sid, {}).get("field", {}).get(fid, {}).get("required")
                if req not in ("yes", "no", "button"):
                    out.append(f"{at}.required must be yes, no or button")
                elif req != en_req:
                    out.append(f"{at}.required differs from en")
                if req == "no" and not nonempty(e.get("default")):
                    out.append(f"{at}.default missing (optional field)")
                if req == "yes" and not nonempty(e.get("validation")):
                    out.append(f"{at}.validation missing (required field)")
                if not nonempty(cat.get("ui", {}).get(label)):
                    out.append(f"{at}: label ui.{label} missing")
            out += [f"{lang}: help.{sid}.field.{fid} is orphaned" for fid in h.get("field", {})
                    if fid not in {f for f, _ in fields}]
        out += [f"{lang}: help.{k} is orphaned (not a registered screen)" for k in help_
                if k != "panel" and k not in {s for s, _ in screens}]
    gui = [p for p in sorted((root / "src/gui/src").rglob("*.rs")) if p.name not in ("help.rs", "help_fields.rs")]
    src = "\n".join(read(p) for p in gui)
    registered = {(s, f) for s, fields in screens for f, _ in fields}
    out += [f"GUI uses help field {s}.{f}, not in {HELP_REGISTRY}" for s, f in help_source_fields(src)
            if (s, f) not in registered]
    tips = set(help_source_fields(src, (".field_tip(",)))
    out += [f"{s}.{f} is registered but no input is drawn with field_tip" for s, f in sorted(registered - tips)]
    return out


# ---------------------------------------------------------------- static checks

def static_checks(root: Path, r: Report) -> dict:
    forge = {}
    try:
        forge = json.loads(read(root / ".forge.json"))
    except json.JSONDecodeError:
        pass
    profile = forge.get("profile") or ("rust" if (root / "Cargo.toml").exists() else "python" if (root / "pyproject.toml").exists() else "")
    forge.setdefault("profile", profile)
    r.add("profile detected", profile in ("rust", "python"), profile or "no Cargo.toml / pyproject.toml / .forge.json")

    missing = [f for f in REQUIRED_FILES if not (root / f).is_file()]
    th, adm = read(root / "docs/theory.md"), read(root / "docs/admissibility.md")
    r.add("theory doc has a plain-language part and an expert part with diagrams",
          bool(re.search(r"^#+ .*Part A", th, re.M)) and bool(re.search(r"^#+ .*Part B", th, re.M)) and th.count("```mermaid") >= 3)
    r.add("admissibility doc covers Colombia, France/EU, ISO/IEC 27037 and US/UK, with gaps and an examiner checklist",
          all(k in adm for k in ("Ley 906", "Ley 527", "procédure pénale", "eIDAS", "27037", "27041", "Daubert", "702"))
          and re.search(r"^#+ .*[Gg]ap", adm, re.M) is not None and re.search(r"^#+ .*[Cc]hecklist", adm, re.M) is not None)
    lic = read(root / "LICENSE")
    r.add("licence is PolyForm Noncommercial 1.0.0 with Rakvor's Required Notice, and COMMERCIAL.md exists",
          licence_ok(lic) and (root / "COMMERCIAL.md").is_file(),
          "" if licence_ok(lic) else "LICENSE must start with 'Required Notice: Copyright …' and/or the PolyForm title line")
    r.add("required files present", not missing, ", ".join(missing))
    no_forms = [f for f in COMMUNITY_FILES if not (root / f).is_file()]
    r.warn("issue forms and pull request template (.github/ISSUE_TEMPLATE/*, .github/pull_request_template.md)",
           not no_forms, ", ".join(no_forms))
    if profile == "rust":
        no_contracts = [f for f in CONTRACT_FILES if not (root / f).is_file()]
        r.warn("shared formats page, sample case and release check (docs/contracts.md, tests/contracts)",
               not no_contracts, ", ".join(no_contracts))
        guides = [f"docs/quick-guide{s}.md" for s in ("", ".es", ".fr")]
        no_guide = [g for g in guides if not (root / g).is_file()]
        # A warning, not a failure, until the R-003 rollout gives every Rust tool its quick guide; the rollout item
        # turns this into r.add(...) (required).
        r.warn("quick guide in English, Spanish and French (docs/quick-guide{,.es,.fr}.md)", not no_guide,
               ", ".join(no_guide))
    dirs = [COLLECTION_SAMPLE if d == "examples/sample/evidence" and input_mode(forge) == "collection" else d
            for d in REQUIRED_DIRS]
    missing_dirs = [d for d in dirs if not (root / d).is_dir()]
    r.add("src/ docs/ tests/ examples/ present", not missing_dirs, ", ".join(missing_dirs))

    lic = read(root / "LICENSE")
    r.add("CHANGELOG follows Keep a Changelog", "## [Unreleased]" in read(root / "CHANGELOG.md") and "keepachangelog" in read(root / "CHANGELOG.md").lower())

    no_mermaid = []
    for md in [root / "README.md", root / "CONTRIBUTING.md", *sorted((root / "docs").rglob("*.md"))]:
        if md.exists() and "```mermaid" not in read(md):
            no_mermaid.append(str(md.relative_to(root)))
    r.add("every docs page has a Mermaid diagram", not no_mermaid, ", ".join(no_mermaid))

    broken = []
    for md in [root / "README.md", *sorted((root / "docs").rglob("*.md")), root / "examples" / "README.md"]:
        for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", read(md)):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            if not (md.parent / target).exists():
                broken.append(f"{md.relative_to(root)} -> {target}")
    r.add("relative links in docs resolve", not broken, "; ".join(broken[:8]))

    ci, rel = read(root / ".github/workflows/ci.yml"), read(root / ".github/workflows/release.yml")
    r.add("CI tests on Linux and Windows", "ubuntu-latest" in ci and "windows-latest" in ci)
    r.add("CI has least-privilege permissions", re.search(r"^permissions:\s*\n\s+contents:\s*read", ci, re.M) is not None)
    r.add("release builds installer + portable zip", "ISCC.exe" in rel and "Compress-Archive" in rel)
    r.add("release publishes SHA256SUMS, SBOM and provenance",
          "SHA256SUMS" in rel and "sbom" in rel.lower() and "attest-build-provenance" in rel)
    rel_all = "".join(read(p) for p in sorted((root / ".github" / "workflows").glob("*.y*ml")))
    # A tag can be moved to other code; a commit cannot. Warning only until every tool repo is pinned (R-019).
    used = set(re.findall(r"""^\s*(?:-\s+)?uses:\s*["']?([^\s"'#]+)""", rel_all, re.M))
    floating = sorted(u for u in used if not u.startswith("./")
                      and not re.search(r"@sha256:[0-9a-f]{64}$" if u.startswith("docker://") else r"@[0-9a-f]{40}$", u))
    r.warn("workflow actions are pinned by commit", not floating, ", ".join(floating))
    rp = read(root / "release-please-config.json")
    if (root / "Cargo.toml").is_file():
        lib = "".join(read(p) for p in root.rglob("src/core/src/lib.rs"))
        r.add("release never changes the lockfile (product version from version.txt, crate version fixed)",
              'env!("RV_VERSION")' in lib and "Cargo.toml" not in rp)
    else:
        r.add("release never changes the lockfile (dynamic version, uv.lock does not pin the project)",
              'dynamic = ["version"]' in read(root / "pyproject.toml"))
    r.add("release has a guarded code-signing step", "signtool" in rel_all.lower() and "SIGN_" in rel_all)
    r.add("installer carries the Rakvor icon", "SetupIconFile=" in read(root / "packaging/windows/installer.iss"))
    tpls = [p for p in root.rglob("templates/*.html") if not SKIP_PARTS & set(p.parts)]
    joined = "".join(read(p) for p in tpls)
    r.add("HTML reports carry the brand band and a custody template",
          "brand" in joined and "logo_svg" in joined and any(p.name == "custody.html" for p in tpls))
    r.add("installer targets Windows 10+ per-user", "MinVersion=10.0" in read(root / "packaging/windows/installer.iss")
          and "PrivilegesRequired=lowest" in read(root / "packaging/windows/installer.iss"))

    # i18n: same keys in en/es/fr, every finding explains what it shows and does not prove
    cats = {}
    for lang in ("en", "es", "fr"):
        hits = list(root.glob(f"**/i18n/{lang}.json"))
        hits = [h for h in hits if "target" not in h.parts and ".venv" not in h.parts and "dist" not in h.parts]
        if hits:
            try:
                cats[lang] = json.loads(read(hits[0]))
            except json.JSONDecodeError:
                pass
    ok_langs = len(cats) == 3
    r.add("report wording in en, es, fr", ok_langs, ",".join(sorted(cats)))
    if ok_langs:
        def keys(v, p=""):
            return sorted(k for key, val in v.items() for k in (keys(val, f"{p}.{key}") if isinstance(val, dict) else [f"{p}.{key}"]))
        r.add("i18n catalogues have identical keys", keys(cats["en"]) == keys(cats["es"]) == keys(cats["fr"]))
        bad = [c for c, f in cats["en"].get("findings", {}).items() if not all(k in f for k in ("title", "shows", "does_not_prove"))]
        r.add("every finding has title / shows / does_not_prove", not bad and bool(cats["en"].get("findings")), ", ".join(bad))
        r.add("limitations are declared", bool(cats["en"].get("limitations")))
        missing_sections = [k for k in ("brand", "ui", "custody") if not cats["en"].get(k)]
        r.add("i18n has brand, GUI (ui) and custody wording", not missing_sections, ", ".join(missing_sections))
        r.add("Rakvor brand descriptor present in every language",
              all(bool(cats[lang].get("brand", {}).get("descriptor")) for lang in ("en", "es", "fr") if lang in cats))
        missing_case = [c for c in CASE_FINDINGS if c not in cats["en"].get("findings", {})]
        r.add("case-folder findings are worded (EVIDENCE_HASH_MISMATCH_WITH_CASE, EVIDENCE_NOT_IN_CASE_REGISTRY)",
              not missing_case, ", ".join(missing_case))

    # In-app "How to use" help (R-045): a warning until the rollout gives every Rust tool help.rs and its registry;
    # once a project has the registry, every GUI field must have its help in the three languages.
    if profile == "rust":
        has_help = (root / HELP_REGISTRY).is_file() and (root / HELP_MODULE).is_file()
        r.warn("in-app How to use help (src/gui/src/help.rs, help_fields.rs, i18n help.*)", has_help,
               "" if has_help else f"missing {HELP_MODULE} or {HELP_REGISTRY}")
        if has_help:
            problems = help_problems(root, cats if ok_langs else {})
            r.add("in-app help: every GUI field has meaning, input and required in en, es, fr; registry matches the GUI;"
                  " no orphan entry", not problems, "; ".join(problems[:8]) + (f" (+{len(problems) - 8})" if len(problems) > 8 else ""))

    # Case role: one constant in the code + "case_role" in .forge.json (the scaffold flips both)
    code_role = case_role_in_code(root, profile)
    r.add("CASE_ROLE constant is intake or analysis", code_role in ("intake", "analysis"),
          "Rust: pub const CASE_ROLE: CaseRole = CaseRole::Intake|Analysis in src/core/src/lib.rs; "
          "Python: CASE_ROLE = \"intake\"|\"analysis\" in core/__init__.py" if code_role is None else code_role)
    r.add(".forge.json case_role matches CASE_ROLE", forge.get("case_role") == code_role and code_role is not None,
          f".forge.json: {forge.get('case_role')!r}, code: {code_role!r}")
    forge["case_role_effective"] = code_role or forge.get("case_role") or "intake"

    # Architecture rules
    if profile == "rust":
        core = root / "src" / "core" / "src"
        prints = [str(p.relative_to(root)) for p in core.rglob("*.rs") if re.search(r"\b(e?println!|e?print!)\(", read(p).split("#[cfg(test)]")[0])]
        r.add("core never prints (events only)", core.is_dir() and not prints, ", ".join(prints))
        r.add("CLI and GUI crates exist", (root / "src/cli/src/main.rs").is_file() and (root / "src/gui/src/main.rs").is_file())
        # state.rs, or a state/ module folder (mod.rs plus submodules) when the GUI logic grows
        state_files = [root / "src/gui/src/state.rs"] if (root / "src/gui/src/state.rs").is_file() else sorted((root / "src/gui/src/state").glob("*.rs"))
        r.add("GUI logic in a testable state module", bool(state_files) and any("#[test]" in read(f) for f in state_files))
        r.add("static CRT for Windows builds", "crt-static" in read(root / ".cargo/config.toml"))
        r.add("Cargo.lock committed", (root / "Cargo.lock").is_file())
    elif profile == "python":
        pkg = next((p for p in (root / "src").iterdir() if p.is_dir() and (p / "core").is_dir()), None) if (root / "src").is_dir() else None
        prints = [str(p.relative_to(root)) for p in (pkg / "core").rglob("*.py") if re.search(r"(^|\s)print\(", read(p))] if pkg else ["no core package"]
        r.add("core never prints (events only)", pkg is not None and not prints, ", ".join(prints))
        r.add("CLI and GUI modules exist", bool(pkg) and (pkg / "cli.py").is_file() and (pkg / "gui" / "app.py").is_file())
        r.add("GUI logic in a testable state module", bool(pkg) and (pkg / "gui" / "state.py").is_file()
              and any("gui" in p.name for p in (root / "tests").glob("test_*.py")))
        r.add("uv.lock committed", (root / "uv.lock").is_file())
    return forge


def case_role_in_code(root: Path, profile: str) -> str | None:
    if profile == "rust":
        m = re.search(r"pub const CASE_ROLE:\s*CaseRole\s*=\s*CaseRole::(Intake|Analysis)\s*;", read(root / "src/core/src/lib.rs"))
        return m.group(1).lower() if m else None
    if profile == "python" and (root / "src").is_dir():
        for init in sorted((root / "src").glob("*/core/__init__.py")):
            m = re.search(r"^CASE_ROLE\s*=\s*[\"'](intake|analysis)[\"']", read(init), re.M)
            if m:
                return m.group(1)
    return None


# ---------------------------------------------------------------- dynamic checks

def cli_command(root: Path, forge: dict) -> list[str]:
    if forge.get("cli_command"):
        return list(forge["cli_command"])
    if forge["profile"] == "rust":
        # No manifest: pick the first binary target that is not the GUI.
        try:
            meta = json.loads(subprocess.run(["cargo", "metadata", "--no-deps", "--format-version", "1"], cwd=root,
                                             capture_output=True, text=True, timeout=300).stdout)
            bins = [(p["name"], t["name"]) for p in meta["packages"] for t in p["targets"] if "bin" in t["kind"]]
            pkg, binary = next((b for b in bins if "gui" not in b[1].lower()), bins[0])
            return ["cargo", "run", "-q", "-p", pkg, "--bin", binary, "--"]
        except (ValueError, KeyError, IndexError, StopIteration, subprocess.SubprocessError, OSError):
            return ["cargo", "run", "-q", "--"]
    scripts = re.search(r"\[project\.scripts\]\s*\n\s*\"?([\w.-]+)\"?\s*=", read(root / "pyproject.toml"))
    name = scripts.group(1) if scripts else forge.get("name", root.name)
    return ["uv", "run", "-q", name]


def run_cli(root: Path, base: list[str], *args, timeout=900, env_extra: dict | None = None) -> subprocess.CompletedProcess:
    # RV_NO_TIMESTAMP=1: contract runs must not depend on a public TSA; trust_checks() uses a local one.
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1", "RV_NO_TIMESTAMP": "1"}
    for k, v in (env_extra or {}).items():
        if v is None:
            env.pop(k, None)
        else:
            env[k] = v
    return subprocess.run([*base, *map(str, args)], cwd=root, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, env=env)


def file_digest(path: Path, algo: str) -> str:
    if algo == "blake3":
        import blake3  # type: ignore

        h = blake3.blake3()
    else:
        h = hashlib.new(algo.replace("-", "_"))
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def chain_ok(path: Path) -> bool:
    prev, seq = GENESIS, 1
    for line in read(path).splitlines():
        if not line.strip():
            continue
        e = json.loads(line)
        stored = e.pop("entry_hash", "")
        canon = json.dumps(e, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
        if e.get("seq") != seq or e.get("prev_entry_hash") != prev or hashlib.sha256(canon).hexdigest() != stored:
            return False
        prev, seq = stored, seq + 1
    return seq > 1


def dynamic_checks(root: Path, forge: dict, r: Report, run_tests: bool) -> None:
    base = cli_command(root, forge)
    command = forge.get("run_command", "scan")
    build = run_cli(root, base, "--help")
    if not r.add("CLI builds and starts", build.returncode == 0, (build.stderr or "")[-600:]):
        return

    h = run_cli(root, base, command, "--help").stdout
    missing = [s for s in HELP_SECTIONS + ["Usage:"] if s not in h]
    r.add(f"`{command} --help` has every required section", not missing, ", ".join(missing))
    # input_mode "case" (.forge.json): the main verb works on a case folder (e.g. RV Hub's whole-case verify), not on
    # evidence files, so the evidence-input options are not expected and the sample is a copy of examples/sample/case.
    case_mode = input_mode(forge) == "case"
    collection = input_mode(forge) == "collection"
    # A collection takes --source instead of the evidence inputs and hands its package to the intake tool, so it
    # takes no case folder either.
    flags = [f for f in COMMON_FLAGS if not ((case_mode or collection) and f in EVIDENCE_INPUT_FLAGS)
             and not (collection and f == "--case-dir")] + (["--source"] if collection else [])
    missing_flags = [f for f in flags if f not in h]
    r.add(f"`{command} --help` documents the common options", not missing_flags, ", ".join(missing_flags))
    r.add("every option shows a Default and an Example", h.count("Default:") >= len(flags) and h.count("Example:") >= len(flags),
          f"Default: x{h.count('Default:')}, Example: x{h.count('Example:')}")
    for sub in ("verify-log", "self-test", "timestamp", "verify-case", "update-check"):
        r.add(f"`{sub}` subcommand exists", run_cli(root, base, sub, "--help").returncode == 0)
    r.add("self-test passes", run_cli(root, base, "self-test").returncode == 0)
    # The release check honours its off switch without contacting the network (no network is used here).
    off = run_cli(root, base, "update-check", "--json", env_extra={"RV_NO_UPDATE_CHECK": "1"})
    try:
        off_status = json.loads(off.stdout).get("status")
    except (json.JSONDecodeError, AttributeError):
        off_status = None
    r.add("`update-check` is off with RV_NO_UPDATE_CHECK=1 (exit 0, status disabled)",
          off.returncode == 0 and off_status == "disabled", f"exit {off.returncode}, status {off_status}")

    with tempfile.TemporaryDirectory(prefix="forge-refuse-") as refuse:
        target = ["--case-dir", "."] if case_mode else (sample_input(root, forge, Path(refuse) / "out") if collection
                                                         else ["-i", "."])
        r.add("three hash algorithms are refused (exit 2)",
              run_cli(root, base, command, *target, "--hash", "md5,sha1,sha256").returncode == 2)
        r.add("unknown language is refused (exit 2)", run_cli(root, base, command, *target, "--lang", "xx").returncode == 2)
        if collection:
            r.add("a refused collection writes nothing", not (Path(refuse) / "out").exists())

    docs = run_cli(root, base, "docs-cli")
    r.add("docs/usage-cli.md matches --help (no drift)", docs.returncode == 0 and docs.stdout == read(root / "docs/usage-cli.md"),
          "regenerate with the hidden `docs-cli` command" if docs.returncode == 0 else docs.stderr[-300:])

    evidence = sample_dir(root, forge)
    before = {p: file_digest(p, "sha256") for p in evidence.rglob("*") if p.is_file()}
    with tempfile.TemporaryDirectory(prefix="forge-validate-") as tmp:
        out = Path(tmp) / "out"
        if case_mode:
            copy = sample_case_copy(root, forge, Path(tmp) / "case")
            res = run_cli(root, base, command, "--case-dir", copy, "--hash", "sha256,md5", "--lang", "all",
                          "--actor", "validator", "--progress", "jsonl", *forge.get("sample_args", []))
            out = latest_case_run(copy, forge) or out
        else:
            res = run_cli(root, base, command, *sample_input(root, forge, out), "--hash", "sha256,md5", "--lang", "all",
                          "--case", "VALIDATE-1", "--actor", "validator", "--progress", "jsonl", *forge.get("sample_args", []))
        r.add("sample run completes (exit 0 or 3)", res.returncode in (0, 3), f"exit {res.returncode}: {res.stderr[-400:]}")
        events = []
        for line in res.stdout.splitlines():
            try:
                events.append(json.loads(line))
            except json.JSONDecodeError:
                pass
        # A collection reports its phases and artifacts before run_started (the item count is known only after
        # the copy); nothing else may come first.
        lead = next((i for i, e in enumerate(events) if e.get("event") == "run_started"), None)
        early_ok = lead is not None and all(e.get("event") in (("phase", "artifact", "progress") if collection else ())
                                            for e in events[:lead])
        r.add("--progress jsonl emits run_started ... run_finished", bool(events) and early_ok
              and events[-1].get("event") == "run_finished")
        elapsed = [e.get("elapsed_ms", 0) for e in events if e.get("event") == "progress"]
        r.add("progress events carry monotonic elapsed_ms", bool(elapsed) and elapsed == sorted(elapsed))
        r.add("progress events carry done/total/bytes", all({"done", "total", "bytes_done", "bytes_total", "eta_ms"} <= e.keys()
                                                             for e in events if e.get("event") == "progress") and bool(elapsed))

        if case_mode:
            # <CASE>/runs/<tool>/<RUN-ID>/{logs,reports} hold the files directly
            logs = [out / "logs"] if (out / "logs" / "audit.jsonl").is_file() else []
            reports = [out / "reports"] if (out / "reports").is_dir() else []
        else:
            logs = sorted((out / "logs").glob("*")) if (out / "logs").exists() else []
            reports = sorted((out / "reports").glob("*")) if (out / "reports").exists() else []
        if not r.add("logs/<run-id>/ and reports/<run-id>/ created", bool(logs) and bool(reports)):
            return
        log, rep = logs[-1], reports[-1]
        need = ["audit.jsonl", "audit.log", "hashes.csv", "environment.json"]
        r.add("log folder complete", all((log / f).is_file() for f in need), ", ".join(f for f in need if not (log / f).is_file()))
        r.add("audit chain verifies (independent re-implementation)", chain_ok(log / "audit.jsonl"))
        r.add("`verify-log` accepts the intact log", run_cli(root, base, "verify-log", log).returncode == 0)
        tampered = Path(tmp) / "tampered.jsonl"
        tampered.write_text(read(log / "audit.jsonl").replace('"actor":"validator"', '"actor":"mallory"', 1), encoding="utf-8")
        r.add("`verify-log` detects an edited entry (exit 3)", run_cli(root, base, "verify-log", tampered).returncode == 3)
        actions = [json.loads(line).get("action") for line in read(log / "audit.jsonl").splitlines() if line.strip()]
        r.add("audit log records start, per-item actions and finish",
              actions[:1] == ["run_started"] and actions[-1:] == ["run_finished"] and sum(a.startswith("item_") for a in actions) >= 2)

        rows = list(csv.DictReader(read(log / "hashes.csv").splitlines()))
        mismatch = []
        for row in rows:
            p = Path(row.get("path", ""))
            if not p.is_absolute() and case_mode:
                p = (copy / p) if (copy / p).exists() else p
            for algo in ("sha256", "md5"):
                if p.is_file() and row.get(algo) and file_digest(p, algo) != row[algo]:
                    # An append-only log (the case log) read before the tool appended to it: the register's size says
                    # how many bytes were read, and that prefix must still hash to the recorded value.
                    size = int(row.get("size") or -1)
                    if p.name == "case-log.jsonl" and 0 <= size < p.stat().st_size and \
                            getattr(hashlib, algo.replace("-", "_"))(p.read_bytes()[:size]).hexdigest() == row[algo]:
                        continue
                    mismatch.append(f"{p.name}:{algo}")
        r.add("hash register matches an independent computation", (bool(rows) or case_mode) and not mismatch, ", ".join(mismatch))
        exp = list(csv.DictReader(read(root / "examples/sample/expected_hashes.csv").splitlines()))
        if collection:
            # Collection: expected_hashes.csv lists package paths (relative to reports/<RUN-ID>/package): every one
            # must be in the package with the expected size and digests.
            package = rep / "package"
            exp_bad = [e.get("package_path", "?") for e in exp
                       if not (package / e.get("package_path", "")).is_file()
                       or file_digest(package / e["package_path"], "sha256") != e.get("sha256")
                       or (e.get("md5") and file_digest(package / e["package_path"], "md5") != e["md5"])]
            r.add("the package matches examples/sample/expected_hashes.csv", bool(exp) and not exp_bad, ", ".join(exp_bad[:5]))
        else:
            exp_bad = [e["file"] for e in exp if (evidence / e["file"]).is_file() and file_digest(evidence / e["file"], "sha256") != e.get("sha256")]
            r.add("examples/sample/expected_hashes.csv is correct", bool(exp) and not exp_bad, ", ".join(exp_bad))

        stats = ["statistics.json"] + [f"statistics.{lang}.{ext}" for lang in ("en", "es", "fr") for ext in ("html", "pdf")]
        r.add("statistics report in JSON + HTML + PDF (en/es/fr)", all((rep / f).is_file() for f in stats),
              ", ".join(f for f in stats if not (rep / f).is_file()))
        items = sorted((rep / "items").glob("*")) if (rep / "items").is_dir() else []
        per_item = ["technical.json", "summary.json", "custody.json"] + \
            [f"{k}.{lang}.{ext}" for k in ("technical", "summary") for lang in ("en", "es", "fr") for ext in ("html", "pdf")] + \
            [f"custody.{lang}.{ext}" for lang in ("es", "en") for ext in ("html", "pdf")]
        incomplete = [i.name for i in items if not all((i / f).is_file() for f in per_item)]
        r.add("one folder per item with technical + customer reports + custody form",
              # a collection also reports the targets it could not collect (no register row)
              bool(items) and (case_mode or len(items) == len(rows) or (collection and len(items) >= len(rows)))
              and not incomplete,
              f"{len(items)} folders for {len(rows)} items; incomplete: {', '.join(incomplete)}")
        # A collection's package holds collected source files: they are checked for preservation (hashes above),
        # never as generated reports.
        def generated(p: Path) -> bool:
            return p.is_file() and not (collection and (rep / "package") in p.parents)

        pdfs = [p for p in rep.rglob("*.pdf") if generated(p)]
        bad_pdf = [p.name for p in pdfs if not (p.read_bytes()[:5] == b"%PDF-" and b"%%EOF" in p.read_bytes()[-32:])]
        r.add("PDFs are well-formed", bool(pdfs) and not bad_pdf, ", ".join(bad_pdf[:5]))
        r.add("languages really differ (es/fr vs en)", read(rep / "statistics.es.html") != read(rep / "statistics.en.html")
              and read(rep / "statistics.fr.html") != read(rep / "statistics.en.html"))
        # A collection's uncollected targets have reports but no hashes: check a collected item.
        tech = next((i for i in items if not collection
                     or json.loads(read(i / "technical.json") or "{}").get("hashes")), None)
        if tech:
            tj = json.loads(read(tech / "technical.json") or "{}")
            r.add("technical JSON has schema, hashes, findings, limitations",
                  tj.get("schema", "").startswith("rakvor.item-technical/") and (case_mode or len(tj.get("hashes", {})) == 2)
                  and "findings" in tj and bool(tj.get("limitations")))
        try:
            import jsonschema  # type: ignore

            schemas = {n: json.loads(read(root / "schemas" / f"{s}.schema.json")) for n, s in
                       (("statistics.json", "statistics"), ("technical.json", "item-technical"), ("summary.json", "item-summary"), ("custody.json", "item-custody"))
                       if (root / "schemas" / f"{s}.schema.json").is_file()}
            invalid = []
            for j in [p for p in rep.rglob("*.json") if generated(p)][:300]:
                try:
                    if j.name not in schemas:
                        continue
                    jsonschema.validate(json.loads(read(j)), schemas[j.name])
                except jsonschema.ValidationError as e:
                    invalid.append(f"{j.name}: {e.message[:80]}")
            r.add("JSON reports validate against schemas/", not invalid, "; ".join(invalid[:3]))
        except ImportError:
            pass
        after = {p: file_digest(p, "sha256") for p in evidence.rglob("*") if p.is_file()}
        r.add("collection source unchanged after the run" if collection else "evidence unchanged after the run", before == after)

    trust_checks(root, base, command, evidence, r, forge)
    if case_mode:
        case_input_checks(root, base, command, forge, r)
    elif collection:
        with tempfile.TemporaryDirectory(prefix="forge-nocase-") as tmp:
            res = run_cli(root, base, command, *sample_input(root, forge, Path(tmp) / "out"), "--case-dir", Path(tmp) / "case")
            r.add("collection takes no case folder (its package goes to the intake tool)",
                  res.returncode == 2 and not (Path(tmp) / "case").exists() and not (Path(tmp) / "out").exists(),
                  f"exit {res.returncode}")
    else:
        case_checks(root, base, command, evidence, forge, r)

    if run_tests:
        cmd = ["cargo", "test", "--workspace", "-q"] if forge["profile"] == "rust" else ["uv", "run", "-q", "pytest", "-q"]
        t = subprocess.run(cmd, cwd=root, capture_output=True, text=True, timeout=1800,
                           env={**os.environ, "QT_QPA_PLATFORM": "offscreen"})
        # The exit code and the failing tests first: a crash at exit names no test, and warnings can fill the tail.
        named = [ln for ln in t.stdout.splitlines() if re.match(r"FAILED|ERROR |test .* FAILED$", ln)][:20]
        r.add("project test suite passes", t.returncode == 0,
              "\n".join([f"exit {t.returncode} ({t.returncode & 0xFFFFFFFF:#x})", *named, (t.stdout + t.stderr)[-600:]]))


def sample_case_copy(root: Path, forge: dict, dest: Path) -> Path:
    """A fresh copy of the committed sample case (input_mode "case"), so validation never writes into the repo."""
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(root / forge.get("sample_case", "examples/sample/case"), dest)
    return dest


def latest_case_run(case: Path, forge: dict) -> Path | None:
    runs = sorted((case / "runs" / forge.get("name", "")).glob("*")) if (case / "runs" / forge.get("name", "")).is_dir() else []
    return runs[-1] if runs else None


def case_input_checks(root: Path, base: list[str], command: str, forge: dict, r: Report) -> None:
    """input_mode "case": the main verb on a copy of the sample case writes its run inside the case and links it;
    verify-case still accepts the case; an edited case log gives exit 3 and the case is not extended."""
    with tempfile.TemporaryDirectory(prefix="forge-case-") as tmp:
        case = sample_case_copy(root, forge, Path(tmp) / "CASE")
        before = {p.relative_to(case): file_digest(p, "sha256") for p in case.rglob("*")
                  if p.is_file() and p.name != "case-log.jsonl" and not p.is_relative_to(case / "runs" / forge.get("name", ""))}
        res = run_cli(root, base, command, "--case-dir", case, "--actor", "validator", "--progress", "jsonl", *forge.get("sample_args", []))
        r.add("case run (case input) completes (exit 0 or 3)", res.returncode in (0, 3), f"exit {res.returncode}: {res.stderr[-400:]}")
        run = latest_case_run(case, forge)
        if not r.add("run written to <CASE>/runs/<tool>/<RUN-ID>/logs and reports",
                     bool(run) and (run / "logs" / "audit.jsonl").is_file() and (run / "reports").is_dir()):
            return
        actions = [json.loads(line).get("action") for line in read(run / "logs" / "audit.jsonl").splitlines() if line.strip()]
        r.add("run audit starts with run_started, case_linked", actions[:2] == ["run_started", "case_linked"], ", ".join(map(str, actions[:3])))
        probs = case_problems(case)
        r.add("case log, registry digest and run links verify (independent re-implementation)", not probs, "; ".join(probs[:4]))
        after = {p.relative_to(case): file_digest(p, "sha256") for p in case.rglob("*")
                 if p.is_file() and p.name != "case-log.jsonl" and not p.is_relative_to(case / "runs" / forge.get("name", ""))}
        r.add("nothing outside the tool's own run folder and the case log changed", before == after,
              ", ".join(str(k) for k in set(before) ^ set(after) | {k for k in before if before.get(k) != after.get(k)})[:300])
        v = run_cli(root, base, "verify-case", case)
        r.add("`verify-case` accepts the case (exit 0)", v.returncode == 0, said(v))
        broken = sample_case_copy(root, forge, Path(tmp) / "BROKEN")
        log = broken / "case-log.jsonl"
        lines = read(log).splitlines(keepends=True)
        lines[0] = lines[0].replace('"case_id":"', '"case_id":"X', 1) if '"case_id":"' in lines[0] else lines[0].replace('"seq":0', '"seq":0 ', 1)
        log.write_text("".join(lines), encoding="utf-8")
        b = run_cli(root, base, "verify-case", broken)
        r.add("`verify-case` detects an edited case log (exit 3)", b.returncode == 3, said(b))
        n_runs = len(list(broken.glob("runs/*/*")))
        x = run_cli(root, base, command, "--case-dir", broken, "--progress", "none", "-o", Path(tmp) / "out-broken")
        r.add("a broken case is never extended (exit 3, no new run folder)", x.returncode == 3 and len(list(broken.glob("runs/*/*"))) == n_runs,
              f"exit {x.returncode}")


# ---------------------------------------------------------------- case folder (independent re-implementation)

VALIDATOR = "forge-validator"  # the intake tool that the pre-created case names


def said(p) -> str:
    """The start of what `verify-case` printed: the problems come first, the summary last."""
    return (p.stderr + p.stdout)[:600]


def _canon(entry: dict) -> bytes:
    return json.dumps(entry, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _entries(path: Path) -> list[dict]:
    return [json.loads(line) for line in read(path).splitlines() if line.strip()]


def _chain(run_id: str, now: str, rows: list[tuple], prev: str = GENESIS, first: int = 1) -> list[dict]:
    """Hash-chained log entries from (action, item, details) rows."""
    out = []
    for seq, (action, item, details) in enumerate(rows, first):
        e = {"seq": seq, "ts_utc": now, "run_id": run_id, "actor": "validator", "action": action, "details": details,
             "prev_entry_hash": prev}
        if item is not None:
            e["item"] = item
        e["entry_hash"] = prev = hashlib.sha256(_canon(e)).hexdigest()
        out.append(e)
    return out


def write_case_with_registry(case: Path, files: list[Path], algos: tuple[str, ...] = ("sha256", "md5"), announced: bool = True) -> int:
    """Pre-creates a case the way an intake tool would (for analysis-role projects), written independently of the
    tool: case.json, evidence/registry.json + .csv, a hash-chained case log (case_created, run_started,
    evidence_registered, run_finished) and the audit log of the intake run it names. `announced=False` leaves the
    run out of the case log. Returns the number of registered items."""
    from datetime import datetime, timezone

    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    (case / "evidence").mkdir(parents=True, exist_ok=True)
    pretty = lambda v: (json.dumps(v, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")  # noqa: E731
    # Bytes, not text: the files are the same on Windows and Linux.
    jsonl = lambda es: "".join(json.dumps(e, sort_keys=True, separators=(",", ":"), ensure_ascii=False) + "\n" for e in es).encode("utf-8")  # noqa: E731
    run_id, run_dir = "VALIDATOR-INTAKE", f"runs/{VALIDATOR}/VALIDATOR-INTAKE"
    tool = {"tool": VALIDATOR, "version": "1"}
    case_json = pretty({"schema": "rakvor.case/1", "case_id": "VALIDATE-CASE", "jurisdiction": "co", "created_utc": now,
                        "created_by": {**tool, "run_id": run_id, "actor": "validator"}})
    (case / "case.json").write_bytes(case_json)
    items = []
    for n, f in enumerate(sorted(files, key=str), 1):
        # The run's audit log: run_started, case_linked, then one item_hashed for each file (entry 2 + n).
        items.append({"evidence_id": f"E{n:04d}", "path": os.path.normpath(os.path.abspath(f)), "size": f.stat().st_size,
                      "hashes": {a: file_digest(f, a) for a in algos},
                      "registered_by": {**tool, "run_id": run_id, "audit_seq": 2 + n}, "registered_utc": now})
    ids = [i["evidence_id"] for i in items]
    reg = pretty({"schema": "rakvor.registry/1", "items": items})
    reg_digest = hashlib.sha256(reg).hexdigest()
    (case / "evidence" / "registry.json").write_bytes(reg)
    cols = [a for a in ("md5", "sha1", "sha256", "sha512", "sha3-256", "blake3") if a in algos]
    (case / "evidence" / "registry.csv").write_bytes((
        "evidence_id,path,size," + ",".join(cols) + ",run_id\n" +
        "".join(f"{i['evidence_id']},{i['path']},{i['size']}," + ",".join(i["hashes"][a] for a in cols) + f",{run_id}\n" for i in items)
    ).encode("utf-8"))
    log = _chain(run_id, now, [
        ("case_created", None, {"case_id": "VALIDATE-CASE", "jurisdiction": "co", "schema": "rakvor.case/1",
                                "case_json_sha256": hashlib.sha256(case_json).hexdigest(), "registry_sha256": None, **tool}),
        *([("run_started", None, {**tool, "role": "intake", "frontend": "cli", "run_dir": run_dir, "evidence_ids": []})] if announced else []),
        ("evidence_registered", None, {**tool, "evidence_ids": ids, "added": ids, "registry_items": len(items),
                                       "registry_sha256": reg_digest}),
    ])
    audit = _chain(run_id, now, [
        ("run_started", None, {**tool, "case_id": "VALIDATE-CASE"}),
        ("case_linked", None, {"case_id": "VALIDATE-CASE", "case_created": True, "role": "intake", "run_dir": run_dir,
                               "case_log_seq_at_start": 2, "case_log_head_at_start": log[1]["entry_hash"]}),
        *(("item_hashed", i["path"], {"index": n, "bytes_read": i["size"], "hashes": i["hashes"]}) for n, i in enumerate(items, 1)),
        *(("evidence_registered", i["path"], {"index": n, "evidence_id": i["evidence_id"], "new": True, "case_log_seq": len(log),
                                              "registry_sha256": reg_digest}) for n, i in enumerate(items, 1)),
        ("run_finished", None, {"cancelled": False, "items": len(items)}),
    ])
    log += [] if not announced else _chain(run_id, now, [
        ("run_finished", None, {**tool, "run_dir": run_dir, "status": "completed", "timestamp_status": "off",
                                "audit_entries": len(audit), "audit_head": audit[-1]["entry_hash"]}),
    ], log[-1]["entry_hash"], len(log) + 1)
    logs = case / run_dir / "logs"
    logs.mkdir(parents=True)
    (logs / "audit.jsonl").write_bytes(jsonl(audit))
    (case / "case-log.jsonl").write_bytes(jsonl(log))
    return len(items)


def case_problems(case: Path) -> list[str]:
    """Independent verify-case: case-log chain, case.json and registry digests, every run's audit chain, the
    case_linked -> run_started link and the run_finished -> final audit entry link."""
    problems = []
    log = case / "case-log.jsonl"
    if not chain_ok(log):
        return ["case-log.jsonl chain broken or empty"]
    entries = _entries(log)
    if entries[0].get("action") != "case_created":
        problems.append("first case-log entry is not case_created")
    rec_case = entries[0].get("details", {}).get("case_json_sha256")
    if rec_case and hashlib.sha256((case / "case.json").read_bytes()).hexdigest() != rec_case:
        problems.append("case.json differs from its recorded digest")
    rec_reg = next((e["details"]["registry_sha256"] for e in reversed(entries) if isinstance(e.get("details", {}).get("registry_sha256"), str)), None)
    reg = case / "evidence" / "registry.json"
    if (rec_reg is None) != (not reg.is_file()) or (rec_reg and hashlib.sha256(reg.read_bytes()).hexdigest() != rec_reg):
        problems.append("registry.json does not match the digest recorded in the case log")
    finished = {e["run_id"]: e["details"] for e in entries if e.get("action") == "run_finished"}
    for e in (x for x in entries if x.get("action") == "run_started"):
        audit = case / e["details"]["run_dir"] / "logs" / "audit.jsonl"
        if not chain_ok(audit):
            problems.append(f"{e['run_id']}: audit chain broken or missing")
            continue
        run = _entries(audit)
        linked = next((x for x in run if x.get("action") == "case_linked"), {})
        if linked.get("details", {}).get("case_log_head_at_start") != e["entry_hash"]:
            problems.append(f"{e['run_id']}: case_linked does not point to its run_started entry")
        fin = finished.get(e["run_id"])
        if fin is None:
            problems.append(f"{e['run_id']}: no run_finished in the case log")
        elif fin.get("audit_entries") and next((x["entry_hash"] for x in run if x["seq"] == fin["audit_entries"]), None) != fin.get("audit_head"):
            problems.append(f"{e['run_id']}: run_finished audit head is not the run's final entry")
    return problems


def case_checks(root: Path, base: list[str], command: str, evidence: Path, forge: dict, r: Report) -> None:
    """Shared case folder end to end: intake-role tools register the sample, analysis-role tools verify a registry
    pre-created here; then verify-case (exit 0), tampering (exit 3), and for analysis a modified copy -> mismatch."""
    role = forge.get("case_role_effective", "intake")
    with tempfile.TemporaryDirectory(prefix="forge-case-") as tmp:
        case = Path(tmp) / "CASE"
        copies = Path(tmp) / "evidence"
        shutil.copytree(evidence, copies)
        files = [p for p in copies.rglob("*") if p.is_file()]
        if role == "analysis":
            n = write_case_with_registry(case, files)
            res = run_cli(root, base, command, "--case-dir", case, "--actor", "validator", "--progress", "jsonl", *forge.get("sample_args", []))
        else:
            n = len(files)
            res = run_cli(root, base, command, "-i", copies, "-r", "--case-dir", case, "--case", "VALIDATE-CASE", "--hash", "sha256,md5",
                          "--actor", "validator", "--progress", "jsonl", *forge.get("sample_args", []))
        r.add(f"case run ({role} role) completes (exit 0 or 3)", res.returncode in (0, 3), f"exit {res.returncode}: {res.stderr[-400:]}")
        try:
            cj = json.loads(read(case / "case.json") or "{}")
        except json.JSONDecodeError:
            cj = {}
        r.add("case.json written (schema rakvor.case/1)", cj.get("schema") == "rakvor.case/1" and cj.get("case_id") == "VALIDATE-CASE")
        probs = case_problems(case) if (case / "case-log.jsonl").is_file() else ["case-log.jsonl missing"]
        r.add("case log, registry digest and run links verify (independent re-implementation)", not probs, "; ".join(probs[:4]))
        # The run of the project, not the intake run written here.
        audits = sorted(p for p in case.glob("runs/*/*/logs/audit.jsonl") if p.parents[2].name != VALIDATOR)
        if not r.add("run written to <CASE>/runs/<tool>/<RUN-ID>/logs and reports", bool(audits) and (audits[-1].parent.parent / "reports").is_dir()):
            return
        actions = [json.loads(line).get("action") for line in read(audits[-1]).splitlines() if line.strip()]
        r.add("run audit starts with run_started, case_linked", actions[:2] == ["run_started", "case_linked"], ", ".join(map(str, actions[:3])))
        try:
            registry = json.loads(read(case / "evidence" / "registry.json") or "{}").get("items", [])
        except json.JSONDecodeError:
            registry = []
        if role == "analysis":
            ok = sum(1 for line in read(audits[-1]).splitlines() if line.strip() and json.loads(line).get("action") == "evidence_verified_against_case"
                     and json.loads(line)["details"].get("match") is True)
            r.add("every registered item verified against the case (evidence_verified_against_case)", ok == n, f"{ok} of {n}")
        else:
            r.add("every sample item registered (registry.json + evidence_registered in the audit)",
                  len(registry) == n and actions.count("evidence_registered") == n, f"registry {len(registry)}, audit {actions.count('evidence_registered')}, files {n}")
        techs = list((audits[-1].parent.parent / "reports").rglob("technical.json"))
        missing_ids = [t.parent.name for t in techs if not json.loads(read(t) or "{}").get("item", {}).get("evidence_id")]
        r.add("reports carry the evidence id of each item", bool(techs) and not missing_ids, ", ".join(missing_ids[:5]))
        v = run_cli(root, base, "verify-case", case)
        r.add("`verify-case` accepts the case (exit 0)", v.returncode == 0, said(v))
        if role == "analysis" and forge.get("profile") == "rust":
            gap = Path(tmp) / "GAP"
            write_case_with_registry(gap, files, announced=False)
            g = run_cli(root, base, "verify-case", gap)
            r.add("`verify-case` detects evidence registered by a run that the case log does not announce (exit 3)",
                  g.returncode == 3 and "does not announce" in g.stdout + g.stderr, said(g))
        if role == "analysis" and files:
            victim = sorted(files, key=str)[0]
            victim.write_bytes(victim.read_bytes() + b"tampered")
            t = run_cli(root, base, command, "--case-dir", case, "--progress", "none", *forge.get("sample_args", []))
            audits2 = sorted((p for p in case.glob("runs/*/*/logs/audit.jsonl") if p.parents[2].name != VALIDATOR), key=lambda p: p.stat().st_mtime)
            text = read(audits2[-1]) if audits2 else ""
            r.add("analysis: a modified evidence copy gives EVIDENCE_HASH_MISMATCH_WITH_CASE (exit 3)",
                  t.returncode == 3 and "EVIDENCE_HASH_MISMATCH_WITH_CASE" in text, f"exit {t.returncode}")
        broken = Path(tmp) / "BROKEN"
        shutil.copytree(case, broken)
        log = broken / "case-log.jsonl"
        log.write_text(read(log).replace('"VALIDATE-CASE"', '"OTHER-CASE"', 1), encoding="utf-8")
        b = run_cli(root, base, "verify-case", broken)
        r.add("`verify-case` detects an edited case log (exit 3)", b.returncode == 3, said(b))
        before = len(list(broken.glob("runs/*/*")))
        x = run_cli(root, base, command, "--case-dir", broken, "--progress", "none", *forge.get("sample_args", []))
        r.add("a broken case is never extended (exit 3, no new run folder)", x.returncode == 3 and len(list(broken.glob("runs/*/*"))) == before,
              f"exit {x.returncode}")


def find_python_with_pyhanko(root: Path) -> str | None:
    cands = [root / ".venv" / "bin" / "python", root / ".venv" / "Scripts" / "python.exe", Path(sys.executable)]
    if os.environ.get("RV_TEST_PYTHON"):
        cands.insert(0, Path(os.environ["RV_TEST_PYTHON"]))
    for cand in cands:
        if cand.is_file() and subprocess.run([str(cand), "-c", "import pyhanko"], capture_output=True).returncode == 0:
            return str(cand)
    return None


def trust_checks(root: Path, base: list[str], command: str, evidence: Path, r: Report, forge: dict | None = None) -> None:
    """Timestamp + signed PDFs + jurisdiction custody form, end to end against tests/fake_tsa.py."""
    py = find_python_with_pyhanko(root)
    if not py or not (root / "tests" / "fake_tsa.py").is_file():
        r.add("trust features with the test PKI (skipped: no Python with pyhanko; set RV_TEST_PYTHON)", True)
        return
    with tempfile.TemporaryDirectory(prefix="forge-trust-") as tmp:
        pki, out = Path(tmp) / "pki", Path(tmp) / "out"
        srv = subprocess.Popen([py, str(root / "tests" / "fake_tsa.py"), "serve", str(pki)], stdout=subprocess.PIPE, text=True)
        try:
            url = (srv.stdout.readline() if srv.stdout else "").strip()
            env = {"RV_NO_TIMESTAMP": None, "RV_SIGN_PASSWORD": "test", "NO_PROXY": "127.0.0.1,localhost", "no_proxy": "127.0.0.1,localhost"}
            case_mode = input_mode(forge) == "case"
            if case_mode:
                case = sample_case_copy(root, forge, Path(tmp) / "case")
                res = run_cli(root, base, command, "--case-dir", case, "--tsa-url", url, "--sign-cert", pki / "examiner.p12",
                              "--jurisdiction", "fr", "--progress", "none", *forge.get("sample_args", []), env_extra=env)
                out = latest_case_run(case, forge) or out
                logs = [out / "logs"] if (out / "logs").is_dir() else []
            else:
                res = run_cli(root, base, command, *sample_input(root, forge, out), "--tsa-url", url, "--sign-cert",
                              pki / "examiner.p12", "--jurisdiction", "fr", "--progress", "none",
                              *(forge or {}).get("sample_args", []), env_extra=env)
                logs = sorted((out / "logs").glob("*")) if (out / "logs").exists() else []
            log = logs[-1] if logs else None
            ok_ts = bool(log) and '"timestamp_obtained"' in read(log / "audit.jsonl") and any(log.glob("timestamp-*.tsr"))
            r.add("RFC 3161 timestamp obtained and stored with the log (local test TSA)", res.returncode in (0, 3) and ok_ts,
                  f"exit {res.returncode}: {res.stderr[-300:]}")
            # Only the reports are signed; derived evidence (extracted revisions, attachments) must stay byte-exact.
            pdfs = [p for p in out.rglob("*.pdf") if p.is_file() and p.name.split(".")[0] in ("statistics", "technical", "summary", "custody")]
            unsigned = [p.name for p in pdfs if b"/ByteRange" not in p.read_bytes()]
            r.add("every PDF report is signed with the examiner certificate", bool(pdfs) and not unsigned, ", ".join(unsigned[:5]))
            # A case's own jurisdiction overrides --jurisdiction (case-folder rules): expect that one in case mode.
            j = "fr"
            if case_mode:
                try:
                    j = json.loads(read(case / "case.json") or "{}").get("jurisdiction", "fr")
                except json.JSONDecodeError:
                    pass
            form = {"fr": "custody.fr.pdf", "co": "custody.es.pdf"}.get(j, "custody.fr.pdf")
            r.add(f"custody form follows the {'case' if case_mode else 'chosen'} jurisdiction ({j} + en)",
                  any(out.rglob(form)) and any(out.rglob("custody.en.pdf")))
            if log:
                v = run_cli(root, base, "verify-log", log, env_extra=env)
                r.add("`verify-log` validates the timestamp token", v.returncode == 0 and "timestamp" in (v.stdout + v.stderr).lower(),
                      said(v))
            off = Path(tmp) / "off"
            if case_mode:
                case2 = sample_case_copy(root, forge, Path(tmp) / "case-off")
                pending = run_cli(root, base, command, "--case-dir", case2, "--tsa-url", "http://127.0.0.1:9/", "--progress", "none",
                                  *forge.get("sample_args", []), env_extra={"RV_NO_TIMESTAMP": None})
                run2 = latest_case_run(case2, forge)
                off_logs = [run2 / "logs"] if run2 and (run2 / "logs").is_dir() else []
            else:
                pending = run_cli(root, base, command, *sample_input(root, forge, off), "--tsa-url", "http://127.0.0.1:9/",
                                  "--progress", "none", *(forge or {}).get("sample_args", []),
                                  env_extra={"RV_NO_TIMESTAMP": None})
                off_logs = sorted((off / "logs").glob("*")) if (off / "logs").exists() else []
            r.add("unreachable TSA: run still finishes and logs timestamp_pending", pending.returncode in (0, 3) and bool(off_logs)
                  and '"timestamp_pending"' in read(off_logs[-1] / "audit.jsonl"), f"exit {pending.returncode}: {pending.stderr[-200:]}")
        finally:
            srv.terminate()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project", type=Path)
    ap.add_argument("--run", action="store_true", help="build and run the CLI on examples/sample")
    ap.add_argument("--tests", action="store_true", help="also run the project's own test suite")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    a = ap.parse_args()
    root = a.project.resolve()
    r = Report()
    forge = static_checks(root, r)
    if a.run and forge.get("profile"):
        tool = "cargo" if forge["profile"] == "rust" else "uv"
        if shutil.which(tool):
            dynamic_checks(root, forge, r, a.tests)
        else:
            r.add(f"{tool} available for --run", False, f"install {tool}")
    if a.json:
        print(json.dumps({"project": str(root), "profile": forge.get("profile"), "passed": len(r.checks) - len(r.failed),
                          "failed": len(r.failed), "warnings": r.warnings, "checks": r.checks}, indent=2))
    else:
        for c in r.checks:
            print(f"[{'PASS' if c['passed'] else 'FAIL'}] {c['name']}" + (f"  — {c['detail']}" if c["detail"] and not c["passed"] else ""))
        for w in r.warnings:
            print(f"[WARN] {w['name']}" + (f"  — {w['detail']}" if w["detail"] else ""))
        print(f"\n{len(r.checks) - len(r.failed)}/{len(r.checks)} checks passed")
    return 0 if not r.failed else 1


if __name__ == "__main__":
    sys.exit(main())
