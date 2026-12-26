# Quick guide

<!-- forge:domain -->
RV HashInv is the intake tool of the Rakvor suite. It reads each piece of evidence you give it (one file, a
folder or a list of files) without changing it. It hashes each file with one or two algorithms, detects the real
file type from the first bytes, and flags anomalies: empty files, extensions that do not match the content,
programs under another name, and duplicates. It writes reports for the examiner and for the client, and records
every action in a hash-chained audit log. Its findings are **signals, not verdicts**: each one says what it shows
and what it does not prove. A file without findings is not proven authentic, and a finding does not show who
changed a file, when, or why. This page covers the five common tasks. The full guide is [usage.md](usage.md), and
every option is in [usage-cli.md](usage-cli.md).
<!-- /forge:domain -->

```mermaid
flowchart LR
    E[/"Evidence<br/>file, folder or list"/] --> S["1 · scan"]
    E --> SC["2 · scan --case-dir"]
    S --> O[("rakvor-out/<br/>logs + reports")]
    SC --> C[("Case folder<br/>registry + case log + runs")]
    O --> VL["3 · verify-log"]
    C --> VC["4 · verify-case"]
    O -. "offline run" .-> TS["5 · timestamp"]
    TS --> VL
```

## Two ways to use it

| Mode | Program | When to use it |
| --- | --- | --- |
| Desktop app (GUI) | `rv-hashinv-gui.exe` (Start menu: *RV HashInv*) | Windows 10/11. You pick the evidence and the options in one window, then press **Start review**. |
| Command line (CLI) | `rv-hashinv.exe` | Scripts, batches, and the verification commands (`verify-log`, `verify-case`, `timestamp`). |

Both use the same engine. With the same evidence and options they give the same hashes and findings, and both
write the same files.

## Desktop app: what each button does

Nothing is written to disk until you press **Start review**. Each change you make before that is kept in memory,
then written to the run's audit log as a `ui_*` entry when the run starts.

| Button or box | What it does | What it writes |
| --- | --- | --- |
| **Add files…** | Opens the Windows file picker and adds the chosen files to the evidence list. | `ui_input_added` (one per file) |
| **Add folder…** | Adds a whole folder. | `ui_input_added` |
| **Add path** | Adds the path typed in the box next to it (pressing Enter does the same). | `ui_input_added` |
| Drag and drop | Files or folders dropped onto the window are added to the evidence list, as with **Add files…**. | `ui_input_added` |
| **x** (next to an entry) | Removes that entry from the evidence list. | `ui_input_removed` |
| **Include subfolders** | On by default: the folders are read with their subfolders. | `ui_recursive_changed` |
| **Browse…** next to **Case folder** | Chooses the shared case folder. The output folder then becomes `<case>/runs/rv-hashinv/<RUN-ID>` and you can no longer edit it. | `ui_case_dir_changed` |
| **Browse…** next to **Output folder** | Chooses where `logs/` and `reports/` are written (default `rakvor-out`). | Nothing until the run: the folder used is recorded in `environment.json` |
| **Trusted timestamp**: **Request it (sends only a hash to the server below)** (tick box) and **TSA address** | On by default. Asks the RFC 3161 authority at that address to timestamp the audit log. | `ui_timestamp_changed` |
| **Browse…** next to **Signing certificate (.p12/.pfx)** | Chooses your certificate. Each PDF report is then signed with it. Type the **Certificate password** in the field below it. The password is kept in memory only and is never logged. | `ui_signing_certificate_changed` (the path only) |
| **Start review** | Starts the run with the settings shown. | `ui_start_clicked`, then the whole run (see [Where the outputs go](#where-the-outputs-go)) |
| **Cancel** | Stops after the file being read and writes partial reports. | `item_cancelled`, `run_cancelled` |
| **Open report** | Opens the statistics report (`statistics.<LANG>.html`) of the finished run. | Nothing |
| **Open log folder** | Opens the run's `logs/<RUN-ID>` folder. | Nothing |
| **Examiner** and **Case ID** (text fields) | The examiner's name (default: your Windows user) and an optional case reference. | Nothing until the run: the examiner is written in every audit entry and report, the case ID on the reports |
| **Evidence IDs** (result panel) | After a run in a case folder, lists each item's evidence id (E0001…) and its status. Read-only. | Nothing |
| **Warnings** (result panel) | Lists the errors met during the run. Read-only. | Nothing here: the run logs each error as `item_error` |
| **How to use** (top bar, right) | Opens the help of this window: what it is for, the steps, every field (required or optional, default, what to enter, what makes it invalid) and what it writes. **Close** or Escape closes it; **Open the guide** opens this page from the install folder. Required fields are marked ` *` in the window, and every field shows its meaning when hovered. | `ui_help_opened`, `ui_help_guide_opened`, `ui_help_closed` |

The timestamp is eIDAS-qualified only if the TSA address is that of a qualified trust service provider (QTSP) on an EU
trusted list; the default address (DigiCert) is not one.

The selectors (hash algorithms, report language, interface language, custody form) are recorded too:
`ui_hash_selection_changed`, `ui_language_changed`, `ui_interface_language_changed` and `ui_jurisdiction_changed`.

## In-app help: the fields of the window

The same text as the **How to use** panel, generated from `i18n/en.json` (section `help`): a test fails when the two differ.

<!-- help:begin (generated from i18n help data: do not edit by hand) -->

### RV HashInv

Reviews the evidence you add (files or folders) without changing it: hashes, real file type and anomalies, with reports and a hash-chained audit log. With a case folder, it also registers the evidence in the case.

1. Add the evidence: Add files..., Add folder..., type a path and press Add path, or drag files onto the window.
2. Optional: fill Case folder to work inside a shared case folder (the output folder is then set by the case).
3. Tick one or two hash algorithms.
4. Check the report language, the output folder, the examiner and the optional case ID, then the custody form, the trusted timestamp and the optional signing certificate.
5. Press Start review, follow the progress bar (Cancel writes partial reports), then press Open report or Open log folder.

| Field (as shown) | What it means | Required? | What to enter | Invalid when |
| --- | --- | --- | --- | --- |
| **Interface language** | Language of the window's labels and of this help. It does not change the report language. | Optional (default: English) | Pick English, Español or Français in the list (top right). | - |
| **1. Evidence** | The files and folders to review. They are only read, never changed. | Required | Add files..., Add folder..., a path typed in the box (for example E:\evidence\photo.jpg) with Add path or Enter, or files dropped on the window. | Nothing added and no case folder (Start review stays disabled); a path that does not exist is reported as an error. |
| **x** | Removes that entry from the evidence list (the file is not touched). | Button | Click x next to the entry. | - |
| **Include subfolders** | Reads the folders with their subfolders. | Optional (default: ticked) | Tick or untick. | - |
| **Case folder** | A shared case folder that links the tools of one case. The run is then written into it and the evidence is registered there. | Optional (default: empty (no case)) | A folder path, for example E:\CASE-014, or Browse...; leave empty for a run without a case. | A folder that is not a case for an analysis tool, or a Case ID of another case: the start is refused with a message. |
| **2. Hash algorithms (choose 1 or 2)** | The hash algorithms computed for every file. | Required | Tick one or two of md5, sha1, sha256, sha512, sha3-256, blake3 (sha256 at start); with two ticked the others are disabled. | No algorithm or more than two (the last box cannot be unticked). |
| **Report language** | Language of the reports: English, Español, Français or all three. | Optional (default: the interface language) | Pick in the list. | - |
| **Output folder** | Where logs\&lt;RUN-ID&gt; and reports\&lt;RUN-ID&gt; are written. With a case folder it is set by the case and cannot be edited. | Required | A folder path, for example D:\rakvor-out, or Browse... (prefilled with rakvor-out). | Empty without a case folder (Start review stays disabled), or a folder that cannot be written. A folder inside an evidence folder is refused before anything is written. |
| **Examiner** | Your name as recorded in the audit log and the reports. | Optional (default: your Windows user name) | Free text, for example Examiner 1. | - |
| **Case ID** | A case reference printed on the reports; for a new case folder it is written once to case.json. | Optional (default: empty) | Text, for example CASE-2026-014. | With a case folder, an id of another case is refused. |
| **Custody form** | The custody form written with the reports: Colombia (Fiscalia) or France (scelle). | Optional (default: Colombia) | Pick in the list. | - |
| **Trusted timestamp** | Asks the server at the TSA address shown for a trusted timestamp (RFC 3161) of the audit log. Only a hash is sent. | Optional (default: ticked, DigiCert's TSA address) | Tick, and keep or type the TSA address (an http:// or https:// URL). | While ticked, an empty address disables Start review. TSA unreachable: the run goes on and a warning says the timestamp is missing (add it later with the timestamp command). |
| **Signing certificate (.p12/.pfx)** | Your PKCS#12 certificate (.p12 or .pfx): every PDF report is signed with it. The file must contain an RSA private key. | Optional (default: empty (PDFs not signed)) | A file path or Browse...; leave empty for unsigned PDFs. | A file that does not exist: the start is refused with a message. |
| **Certificate password** | The password of the signing certificate. Kept in memory only, never written to a log. | Optional (default: empty) | The certificate's password. | A wrong password: the certificate cannot be opened and an error is shown. |
| **Start review** | Starts the review with the settings shown; they are locked while it runs. | Button | Click (enabled once evidence is added or a case folder is set). | - |
| **Cancel** | Stops after the file being read; partial reports are written and the cancellation is in the audit log. | Button | Click (shown while it runs). | - |
| **Open report** | Opens the statistics report (HTML) of the finished run. | Button | Click after the run. | - |
| **Open log folder** | Opens the run's log folder. | Button | Click after the run. | - |

What it writes and shows:

- Without a case folder: &lt;out&gt;\logs\&lt;RUN-ID&gt; (audit.jsonl, audit.log, hashes.csv, environment.json, timestamp-SEQ.tsr/.json) and &lt;out&gt;\reports\&lt;RUN-ID&gt; (statistics.json, .html and .pdf per language, one folder per item).
- With a case folder: &lt;CASE&gt;\runs\rv-hashinv\&lt;RUN-ID&gt;\logs and \reports, plus case.json, case-log.jsonl and evidence\registry.json/.csv in the case folder.
- On screen: progress, elapsed and remaining time, counts by severity, the evidence ids of a case run and the warnings.
- Your choices are written to the run's audit log as ui_\* entries when the run starts.

The evidence is never modified: Rakvor tools only read it. Every result is a signal, not a verdict: it says what was observed, not what it proves.
<!-- help:end -->

## Task 1: Scan a file or a folder

1. Check the build once on this PC: `rv-hashinv self-test` must print `PASS` for every algorithm (exit code 0).
2. Run the scan on a verified copy of the evidence, never on the original media. Leave out `--no-timestamp` when the
   PC can reach the TSA: the run then also obtains the timestamp (`timestamp: ok …`).

   ```powershell
   rv-hashinv scan -i D:\evidence -r --hash sha256,md5 --lang es --case CASE-2026-014 --actor "Ana Ruiz" --no-timestamp
   ```

3. Read the summary. On the sample evidence, offline (`--no-timestamp`), the command above prints:

   ```text
   DONE  run 20261125T201247Z-464fbc
     items: 3  bytes: 234  errors: 0  elapsed: 0.1 s
     findings: high 0, medium 1, low 0, info 2
     timestamp: off
     report: rakvor-out\reports\20261125T201247Z-464fbc\statistics.es.html
     logs:   rakvor-out\logs\20261125T201247Z-464fbc
   ```

4. Open the `report:` file. Then, for each item, open `technical.<LANG>.html` (for the examiner) or
   `summary.<LANG>.html` (for the client).

**What it writes:** `rakvor-out/logs/<RUN-ID>/` (audit log, `hashes.csv`, `environment.json`) and
`rakvor-out/reports/<RUN-ID>/` (statistics report, and per item a technical review, a summary and a custody form).

**How to read the result:** `DONE` with exit code 0 means no high-severity finding. `DONE (high-severity findings)`
with exit code 3 is a normal outcome for evidence, not an error: open the items whose status is `problem`. Each
finding states what it shows and what it does not prove. `timestamp: pending` means that the authority could not be
reached (see Task 5).

<!-- forge:domain -->
Scan options:

| Option | What it sets |
| --- | --- |
| `--input` (`-i`) | A file or folder to review. Repeat it for several. |
| `--input-list` (`-L`) | A text file with one path per line. |
| `--recursive` (`-r`) | Also read subfolders. |
| `--hash` (`-H`) | One or two of md5, sha1, sha256, sha512, sha3-256, blake3 (default sha256). |
| `--out` (`-o`) | Output folder (default `rakvor-out`). A folder inside an evidence folder is refused before anything is written. |
| `--lang` (`-l`) | Report language: en, es, fr or all. |
| `--actor` (`-a`) | Examiner name in the audit log and the reports. |
| `--case` (`-c`) | Case identifier printed on the reports. |
| `--progress` (`-p`) | bar, jsonl (one JSON event per line) or none. |
| `--jurisdiction` (`-j`) | Custody form: co (Colombia) or fr (France). |
| `--tsa-url` | RFC 3161 authority (default `http://timestamp.digicert.com`). |
| `--no-timestamp` | No timestamp request (offline labs). |
| `--sign-cert` | Your `.p12`/`.pfx` certificate: each PDF report is signed with it. |
| `--sign-pass-env` | The environment variable that holds its password (default `RV_SIGN_PASSWORD`). |
| `--case-dir` | The shared case folder (Task 2). |
| `--evidence` (`-E`) | Registered evidence ids to examine again (Task 2). |
<!-- /forge:domain -->

## Task 2: Scan into a case folder

<!-- forge:domain -->
1. Choose one folder for the case, on the case volume, for example `D:\cases\CASE-2026-014`.
2. Run the intake. The first run creates the case, so give `--case` and `--jurisdiction`:

   ```powershell
   rv-hashinv scan --case-dir D:\cases\CASE-2026-014 --case CASE-2026-014 --jurisdiction co -i E:\export -r
   ```

3. Read the last line of the summary:

   ```text
     case:   CASE-2026-014 (intake) registered 3 (new 3), verified 0, mismatched 0, not in registry 0
   ```

4. Later, to examine some registered items again, give their ids:
   `rv-hashinv scan --case-dir D:\cases\CASE-2026-014 --evidence E0001,E0002`.

**What it writes:** `case.json` (only once, at creation), `case-log.jsonl`, `evidence/registry.json` and `.csv`
(ids `E0001`, `E0002`, …), and the run under `runs/rv-hashinv/<RUN-ID>/logs` and `/reports`.

**How to read the result:** `new` counts the files registered for the first time. A file at a registered path whose
content changed gets a new id and the finding `REGISTRY_PATH_CONTENT_CHANGED`. Exit code 3 before anything is read
means that the case folder failed verification: nothing was written to it (run Task 4). Exit code 2 means a usage
error, for example a folder that belongs to another case.
<!-- /forge:domain -->

## Task 3: Verify a run's audit log

1. Point `verify-log` at the run's log folder (or at the `audit.jsonl` in it):

   ```powershell
   rv-hashinv verify-log rakvor-out\logs\20261125T201247Z-464fbc
   ```

2. Read the output:

   ```text
   OK  19 entries, chain intact: rakvor-out\logs\20261125T201247Z-464fbc\audit.jsonl
       truncation not detectable without a timestamp or case record
       outputs: 38 verified of 38 recorded (md5, sha256)
   ```

3. If the run has a timestamp, add `--tsa-ca <TSA roots.pem>` to also check the TSA certificate chain against the
   TSA's own root certificates.

**What it writes:** nothing. It only reads.

**How to read the result:** `OK` (exit code 0) means that no entry was edited, deleted or re-ordered, that each
timestamp token matches, and that each report, `hashes.csv` and `environment.json` still has the digest the log
recorded. `BROKEN` (exit code 3) lists one problem per line. The `truncation` line says what proves the log is
complete; with neither a timestamp nor a case record, removed final entries cannot be detected. Revocation of the
TSA certificate is never checked.

## Task 4: Verify a whole case

1. Run `verify-case` on the folder that holds `case.json`:

   ```powershell
   rv-hashinv verify-case D:\cases\CASE-2026-014 --rehash
   ```

2. Read the output:

   ```text
   OK  case CASE-2026-014: 4 case-log entries, 3 registered items, 1 runs verified: D:\cases\CASE-2026-014
       outputs: 38 verified of 38 recorded by the runs' audit logs
       re-hashed 3 of 3 registered items: 3 match the registry
       final case-log entry: #4 9f2c…
       note: a case whose logs were all rewritten, or cut at the end with their run folders, cannot be told from an original: compare the final hash with a copy kept elsewhere
   ```

**What it writes:** nothing. It only reads.

**How to read the result:** `OK` (exit code 0) means that the case log, the registry, every run's audit log and
the runs' recorded outputs are intact. Warnings (for example a run still in progress) are printed but do not fail
the check. `--rehash` reads each registered file again; a file that is not reachable from this PC is a warning. A file
that differs from the registry is a problem. A run folder that the case log does not announce, or a finished run whose end
is missing there, is a problem too. Items registered on a network path are named, not opened, unless you add
`--allow-network-paths`: whoever made the case wrote that path. Add
`--tsa-ca <CA bundle>` to check who issued the timestamps too; without it, that is a warning. `BROKEN` (exit code 3) lists each failed check. Exit code 1 means that
the folder is not a case folder (no `case.json`).

## Task 5: Add the timestamp after offline work

1. Offline, run the scan as usual, or with `--no-timestamp` (or `RV_NO_TIMESTAMP=1`) so that no request is sent.
   Without `--no-timestamp`, the summary shows `timestamp: pending`.
2. Once the network is back, timestamp the run's log folder:

   ```powershell
   rv-hashinv timestamp rakvor-out\logs\20261125T181941Z-86dd6e
   ```

3. Read the result: `OK  timestamp 2026-11-25T18:20:10Z by <TSA> covers entry #20`. Use `--tsa-url` to choose
   another authority, and `--actor` to name the examiner in the new audit entry.
4. Run Task 3 on the same folder. It now shows the timestamp line and `TSA signature valid`.

**What it writes:** `timestamp-<SEQ>.tsr` (the RFC 3161 token) and `timestamp-<SEQ>.json` in the log folder, and
the `timestamp_obtained` entry in `audit.jsonl`.

**How to read the result:** exit code 0 means that the timestamp was obtained and logged. Exit code 1 means that the
authority could not be reached; nothing changed, so try again later. Exit code 3 means that the log is missing or
broken; no timestamp is added to a log whose chain is broken. The timestamp proves when the log existed, not that the evidence is
authentic.

## Other commands

| Command | What it does |
| --- | --- |
| `rv-hashinv self-test` | Checks every hash algorithm against published test values. |
| `rv-hashinv update-check` | Tells you whether a newer release is published. It only notifies: nothing is downloaded. `RV_NO_UPDATE_CHECK=1` turns it off. |
| `rv-hashinv describe --json` | Prints the tool's description for RV Hub. It reads and writes nothing. |

## Exit codes

| Code | Meaning | Returned by |
| --- | --- | --- |
| 0 | Completed; no high-severity finding (verification commands: everything checked is intact). | every command |
| 1 | Runtime error: input not found, output not writable, case log locked, TSA unreachable (`timestamp` only; `scan` shows `timestamp: pending` and goes on), not a case folder, a failed self-test, or an update check that could not be made. | `scan`, `verify-log`, `verify-case`, `timestamp`, `self-test`, `update-check` |
| 2 | Usage error: unknown option, bad value, more than two algorithms, case folder of another case. | every command (unknown option); `scan` |
| 3 | At least one high-severity finding, a broken or truncated log, a failed case check, or (for `update-check`) a newer release. | `scan`, `verify-log`, `verify-case`, `timestamp`, `update-check` |
| 130 | Cancelled with Ctrl+C: partial reports are written and the cancellation is in the audit log. | `scan` |

## Where the outputs go

```mermaid
flowchart TB
    OUT["--out (default rakvor-out)"] --> L["logs/&lt;RUN-ID&gt;/<br/>audit.jsonl · audit.log · hashes.csv<br/>environment.json · timestamp-SEQ.tsr/.json"]
    OUT --> R["reports/&lt;RUN-ID&gt;/<br/>statistics.json/.LANG.html/.LANG.pdf"]
    R --> I["items/NNNNN-name/<br/>technical · summary · custody"]
    CASE["--case-dir CASE"] --> CJ["case.json · case-log.jsonl"]
    CASE --> EV["evidence/registry.json · registry.csv"]
    CASE --> RUN["runs/rv-hashinv/&lt;RUN-ID&gt;/<br/>logs/ + reports/"]
```

Without `--case-dir`, each run creates `logs/<RUN-ID>/` and `reports/<RUN-ID>/` under `--out` (default
`.\rakvor-out`, relative to the current folder). With `--case-dir`, they go to `<CASE>/runs/rv-hashinv/<RUN-ID>/`.
Keep the log folder with the reports: it is the proof of what was done.
