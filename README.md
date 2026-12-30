# Rakvor Tool Forge

Source of the `rakvor-tool-forge` skill: the procedure, scripts and reference project templates that turn "we need a
tool that does X" into a Rakvor DFIR tool that builds, passes its tests and meets the forensic contract from the
first commit. `SKILL.md` is the procedure; this repository is where its files live, versioned and pinned by commit.

```mermaid
flowchart LR
    REF["rv-hashinv<br/>(reference tool)"] -->|"generic fixes"| T["assets/template/rust"]
    T -->|"scripts/pack_templates.py"| B["assets/template-rust.tar.gz.b64<br/>(skill bundle)"]
    T -->|"scripts/scaffold.py"| NEW["new tool rv-x"]
    NEW -->|"scripts/validate_project.py --run --tests"| OK["80/80 checks"]
```

## Checking the explanation in a scaffold

The template supplies a working example from the inventory tool. A successful build can still leave
an explanation of the wrong domain. Start with one result a user will see. Follow it from the caller
through the core decision to the emitted record. Check these three documents together.

| File in the generated tool | Question to answer |
| --- | --- |
| `docs/theory.md` | Which observation supports the result, under what assumptions, and what remains unknown? |
| `docs/architecture.md` | Which module makes the decision and what does the next component receive? |
| `docs/development.md` | How can a developer reproduce the result with a small fixture? |

For example, the inventory tool can compare digests. A media tool must also explain what a container
tag says about a device and why that tag alone cannot identify the recorder. Follow each contents link
after replacing a domain section. Check the named test still runs and predict how its result changes
when one input is missing. The [validator](scripts/validate_project.py) checks for both audiences and
diagram count. Those checks cannot establish whether the explanation matches the code.

## Layout

| Path | What it is |
| --- | --- |
| `SKILL.md` | the procedure (phases 0–8); the saved skill fetches a pinned commit of this repo |
| `references/` | contracts and how-tos read by the phase agents |
| `scripts/scaffold.py` | copies a template and renames it (fresh installer AppId, case role, `cargo fmt`) |
| `scripts/validate_project.py` | the contract check (`--run --tests`, `--json`) |
| `scripts/decision_matrix.py` | language-council ADR |
| `scripts/pack_templates.py` | packs `assets/template/<profile>/` into `assets/template-<profile>.tar.gz.b64` (`--check` reports a stale bundle) |
| `assets/template/rust` | Profile A reference project (rv-hashinv, release state reset to 0.1.0) |
| `assets/template/python` | Profile B reference project |
| `evals/` | skill evals |
| `.github/workflows/ci.yml` | on every PR: bundles up to date, script tests, actionlint, and one new tool per template on Linux and Windows through the full validator |

## Using a pinned commit

| Version | Commit |
| --- | --- |
| v1.1.0 | `b8487c8cbba7b1af572112a34c15b8d8ae0d60d6` |
| v1.2.0 | `7c3a71ad601bf411a64c62aa9c237a787e54341f` (Python template: TSA signature and chain checks, pip-audit) |
| v1.2.1 | `168f10da27a397a87f6109d89c4309433048867d` (Rust template: `deny.toml` allows IJG, identical to the tool repos) |
| v1.3.0 | `40f55bb46e807a787e28937b17766708f52aed0e` (Windows clippy in CI, reproducible bundles, `--no-council`, scripts fixed for Windows) |
| v1.3.1 | `01175f8e25d3a4396019d61b5808d5d065a6cc9f` (deny.toml notes mail-auth's verify-only rsa use; lessons from rv-mailauth: containers, small worker options, toolchain bumps) |
| v1.4.0 | `77aad1c2c0f2605043542bc14b9fe8b7b2a3728e` (verify-log and verify-case re-hash the outputs the audit log records: shared `outputs.rs`) |
| v1.4.1 | `e6c9afc74801e7e4a68c955dbb384db125d51ae1` (the independent Python checker `tests/verify_chain.py` re-hashes recorded outputs too; identical in both templates) |
| v1.5.0 | `84748c6505f40a60bbf570bebd292dc36efff496` (validator `input_mode: collection` for live-response tools such as RV Triage: `--source`, package checked against `expected_hashes.csv`, no case folder) |
| v1.6.0 | `3d5284be2a523bad2ef4498cce6647b8388139f9` (Rust template off chrono: shared time.rs with an exact UTC formatter and chrono's RFC 3339 grammar, golden-tested; deny.toml drops RUSTSEC-2026-0555) |
| v1.7.0 | `ba7de0aecd20218794330ed327096d30cc75a2e4` (release check in both templates: shared update.rs / core/update.py, `update-check`, the GUI start-up banner; the validator checks the command and its off switch) |
| v1.8.0 | `8989610e1a887e346d351eaf1c5aef4c920e142f` (PolyForm Noncommercial licence; both templates: closing the window during a run ends the audit log, a finished run never shows under another case, actions pinned by commit, daily advisory check, no attestation step in private repositories, stricter timestamp checks; Rust template: skipped links and dead workers reported, in-app help, quick guide and ES/FR user docs; ECC review in phase 7 and for the team; the forge's own CI) |

```bash
git init -q <tmp>/forge && git -C <tmp>/forge fetch -q --depth 1 https://github.com/Panacota96/rakvor-tool-forge <commit>
git -C <tmp>/forge checkout -q FETCH_HEAD
python <tmp>/forge/scripts/scaffold.py --profile rust --name rv-x --title "RV X" --description "…" --out <parent>
python <tmp>/forge/scripts/validate_project.py <parent>/rv-x --run --tests
```

## Changing the forge

1. Fix the reference tool (rv-hashinv) or the template, keeping its tests green. Code shared by every tool
   (`src/core/src/trust.rs`, `src/core/src/outputs.rs`) is byte-identical in every tool repo and in the template: change them together.
2. Refresh `assets/template/<profile>` from the reference (`git archive`, then reset `version.txt` and
   `.release-please-manifest.json` to 0.1.0 and keep the template's CHANGELOG).
3. Scaffold a throwaway tool and run `validate_project.py --run --tests`, `cargo deny check`, `cargo clippy` and
   `cargo fmt --check` on it, and `python scripts/test_scaffold.py` (scaffold.py's own tests).
4. `python scripts/pack_templates.py`, commit, push, add the version and commit to the table above, and point
   `SKILL.md` ("Get the current forge first") at the new commit.

Tools are licensed under PolyForm Noncommercial 1.0.0 (`assets/licence/`, verbatim, under a `Required Notice:` line);
commercial use needs a licence from Rakvor (`COMMERCIAL.md`). Rakvor's licensing texts (`COMMERCIAL.md`, `NOTICE`) and
the admissibility texts are drafts pending a lawyer's review. Templates contain no
private keys: the signing root under `packaging/signing/` is the public certificate only.
