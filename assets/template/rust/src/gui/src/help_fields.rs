//! This tool's help registry (R-045): the screens of the window and the fields and controls each one documents,
//! in the order the form shows them. Each entry is `field(id, ui label key)`; its words are in `i18n/<lang>.json`
//! under `help.<screen>.field.<id>` (checked by `help::problems` and the forge validator), and the form draws it
//! with `help.field_tip(.., "<screen>", "<id>")` (checked by `help::source_problems`). A new input in the form
//! needs an entry here and its help in the three languages.

use crate::help::{Screen, field};

pub const SCREENS: &[Screen] = &[Screen {
    id: "main",
    fields: &[
        field("ui_lang", "ui_lang"),
        field("evidence", "evidence"),
        field("remove_input", "remove_mark"),
        field("subfolders", "subfolders"),
        field("case_dir", "case_dir"),
        field("hashes", "hashes"),
        field("report_lang", "report_lang"),
        field("out_dir", "out_dir"),
        field("examiner", "examiner"),
        field("case_id", "case"),
        field("jurisdiction", "jurisdiction"),
        field("tsa", "tsa"),
        field("sign_cert", "sign_cert"),
        field("sign_pass", "sign_pass"),
        field("start", "start"),
        field("cancel", "cancel"),
        field("open_report", "open_report"),
        field("open_logs", "open_logs"),
    ],
}];
