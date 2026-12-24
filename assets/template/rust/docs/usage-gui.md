# Using the desktop app (Windows 10/11)

Start **RV HashInv** from the Start menu (installer) or double-click `rv-hashinv-gui.exe` (portable zip).
No installation of other software is required; the app also runs on virtual machines without a graphics
driver (software rendering).

![Main window](images/gui-main.png)

## How to use (help in the app)

The **How to use** button (top bar, right) opens a panel over the window: what the window is for, the steps in
order, a table of every field and button (its label as shown, what it means, whether it is required, and the default
when it is optional, what to enter, what makes it invalid), what the run writes and where, and the path of the full
guide in the install folder (`docs\quick-guide.md`, in the interface language). **Close** or Escape closes it. In the
form, required fields end with ` *`, and hovering over a field shows the same meaning. Opening and closing the panel
are recorded with your other choices (`ui_help_opened`, `ui_help_guide_opened`, `ui_help_closed`). The same text,
generated from the same data, is in [quick-guide.md](quick-guide.md) ("In-app help").

```mermaid
flowchart LR
    B["How to use<br/>(top bar)"] --> P["Help panel"]
    P --> S["purpose · steps"]
    P --> F["fields table<br/>label · meaning · required/default · input · invalid when"]
    P --> O["outputs<br/>logs + reports or runs/TOOL/RUN-ID"]
    P --> G["docs\quick-guide*.md<br/>in the install folder"]
    D[("i18n/LANG.json<br/>section help")] --> P
    D --> Q["quick guide tables<br/>(generated, tested)"]
    D --> T["hover text and * on<br/>required fields"]
```

Folder scans skip symbolic links, junctions and special files. The warning and the statistics report show the count. The app lists up to three examples and `audit.jsonl` records every skipped entry. While a run is in progress the window ignores dropped files and folders and displays a notice. If the worker stops unexpectedly, the app marks the run as failed. Its folder is incomplete.

## Workflow

```mermaid
flowchart TD
    A["1 · Evidence<br/>Add files… / Add folder… / drag & drop / type a path"] --> B
    B["2 · Hash algorithms<br/>tick 1 or 2 (a third box is disabled)"] --> C
    C["3 · Reports<br/>language · output folder · examiner · case ID"] --> D
    D["Start review"] --> E{"Running"}
    E -->|progress bar, elapsed, remaining| E
    E -->|Cancel| F["Partial reports + run_cancelled in the log"]
    E -->|done| G["Open report · Open log folder"]
```

## The window

| Area | What it does |
| --- | --- |
| **1. Evidence** | *Add files…* and *Add folder…* open the Windows pickers. You can also drag files or folders onto the window (or onto the `rv-hashinv-gui.exe` icon before it starts), or paste a path and press Enter. *Include subfolders* is on by default. Remove an entry with **x**. |
| **2. Hash algorithms** | Tick one or two. When two are ticked, the others are disabled; you cannot untick the last one. |
| **3. Reports** | Language (English, Español, Français, or all three; the interface language until you choose), output folder (never inside an evidence folder), examiner name (defaults to your Windows user), optional case ID. |
| **4. Trust** | *Trusted timestamp*: *Request it (sends only a hash to the server below)*, on by default; *TSA address* can be edited, *Certificate…* to pick your `.p12`/`.pfx` and its password (kept in memory only, never logged) so every PDF is signed, and *Jurisdiction* (Colombia / France) for the custody form. |
| **Interface language** | Top-right selector: English, Español, Français. Changes every label immediately; independent of the report language. |
| **Start review / Cancel** | Start is enabled once evidence is added. During a run the settings are locked and the button becomes *Cancel*. Closing the window during a run also cancels it: the window stays until the partial reports and the audit log are complete (a pending timestamp request can take up to 15 seconds, and a file on a storage device that does not answer, longer). If the run itself fails or the case log cannot be completed, the error is shown and you close the window again. |
| **Progress** | Bar by bytes processed, `files done / total`, elapsed time (always moving) and estimated time remaining. The file being read is shown below. |
| **Result** | Counts by severity, each high- and medium-severity finding with its file, the timestamp state and the log folder, **Open report** (statistics page in your language) and **Open log folder**. |

## Case folder

Fill **Case folder** in section 1 to work inside a shared case folder (see [case-folder.md](case-folder.md)).
For a new folder, also fill **Case ID** (and the custody form's jurisdiction): they are written once to
`case.json`. While a case folder is set, the **Output folder** shows `<case>/runs/rv-hashinv/<RUN-ID>` and cannot
be edited, and you may start without adding evidence (every registered item is examined). After the run, the
result panel lists the **evidence id** of every item (E0001…) and its status (registered, verified, mismatch, not in
registry). The change is audited as `ui_case_dir_changed`.

RV Hub opens the app with the case folder already filled: `rv-hashinv-gui.exe --case-dir <CASE> [FILES...]` (or
`--case-dir=<CASE>`). The audit log then starts with `ui_case_dir_from_launcher` (the path and `at_utc`); a
`--case-dir` without a folder is ignored, shown in the window and logged as `ui_launch_argument_ignored`.

## What the GUI records

Your choices are part of the evidence record. Before the run starts, the GUI writes them to the audit log:

| Action | Logged as |
| --- | --- |
| Add / remove evidence | `ui_input_added`, `ui_input_removed` |
| Change hash selection | `ui_hash_selection_changed` |
| Change language / subfolders | `ui_language_changed`, `ui_recursive_changed` |
| Opened by RV Hub with `--case-dir` | `ui_case_dir_from_launcher`, `ui_case_dir_changed` (or `ui_launch_argument_ignored`) |
| Press Start | `ui_start_clicked` (final settings) |
| Press Cancel | `item_cancelled`, `run_cancelled` |
| Close the window during a run | `run_cancelled` if files were still being processed, then `run_finished` |

Errors during the run appear under **Warnings** and in the log as `item_error`.
Validation messages shown *before* a run (e.g. "Add at least one file or folder") are not logged, because no run — and
therefore no log — exists yet.

## Same results as the command line

The GUI calls the same engine as `rv-hashinv scan`. A GUI run with the same evidence, algorithms and language gives
identical hashes and findings; `environment.json` records `"frontend": "gui"` and the settings used.
