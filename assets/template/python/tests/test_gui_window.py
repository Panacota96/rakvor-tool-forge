"""Drives the real PySide6 window offscreen: add evidence, pick 2 hashes, run, check result."""

import os
import threading

import pytest

pytest.importorskip("PySide6", reason="install the [gui] extra to run window tests")

from PySide6.QtCore import QCoreApplication, QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from rv_hashinv.core import CASE_ROLE, RunConfig, run  # noqa: E402
from rv_hashinv.gui import app  # noqa: E402
from rv_hashinv.gui.app import MainWindow  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def wait_until(predicate, timeout_ms=20000):
    loop = QEventLoop()
    timer = QTimer(interval=50)
    timer.timeout.connect(lambda: loop.quit() if predicate() else None)
    QTimer.singleShot(timeout_ms, loop.quit)
    timer.start()
    loop.exec()
    timer.stop()
    return predicate()


def test_window_runs_a_review(qapp, tmp_path, sample):
    w = MainWindow([str(sample)])
    w.show()
    assert w.list.count() == 1
    w.algo_boxes["blake3"].click()
    assert not w.algo_boxes["md5"].isEnabled(), "third algorithm must be disabled"
    w.lang.setCurrentIndex(1)  # report language: Español
    w.ui_lang.setCurrentIndex(2)  # interface language: Français
    assert w.btn_start.text() == "Lancer l'analyse" and w.ev_box.title().startswith("1. Éléments")
    w.ui_lang.setCurrentIndex(1)  # Español
    assert w.btn_start.text() == "Iniciar revisión"
    w.chk_ts.setChecked(False)  # tests run offline: no timestamp
    w.out_edit.setText(str(tmp_path / "out"))
    assert w.btn_start.isEnabled()
    w.btn_start.click()
    assert wait_until(lambda: w.state.phase in ("finished", "failed"))
    assert w.state.phase == "finished", w.state.error
    assert w.state.outcome.items == 3 and w.btn_report.isVisible()
    assert w.state.outcome.report.name == "statistics.es.html" and w.state.outcome.report.is_file()
    log = (w.state.outcome.log_dir / "audit.jsonl").read_text("utf-8")
    assert '"ui_interface_language_changed"' in log and '"ui_timestamp_changed"' in log
    if os.environ.get("RV_SCREENSHOT"):
        w.grab().save(os.environ["RV_SCREENSHOT"])
    w.close()
    QCoreApplication.processEvents()


def test_window_case_folder_locks_output_and_lists_evidence_ids(qapp, tmp_path, sample):
    w = MainWindow([str(sample)])
    w.show()
    w.chk_ts.setChecked(False)  # offline
    w.case_dir_edit.setText(str(tmp_path / "CASE-W"))
    w.case_dir_edit.editingFinished.emit()
    assert not w.out_edit.isEnabled() and w.out_edit.text().endswith("<RUN-ID>")
    w.case_edit.setText("CASE-W")
    if CASE_ROLE == "analysis":  # an analysis tool needs a registry: seed it with an explicit intake run
        seed = RunConfig(inputs=[sample], out_dir=tmp_path, case_id="CASE-W", case_dir=tmp_path / "CASE-W", case_role="intake")
        run(seed, lambda e: None, threading.Event())
    w.btn_start.click()
    assert wait_until(lambda: w.state.phase in ("finished", "failed"))
    assert w.state.phase == "finished", w.state.error
    assert w.evidence_list.isVisible() and w.evidence_list.count() == 4  # heading + 3 items
    assert w.evidence_list.item(1).text().startswith("E0001")
    assert (tmp_path / "CASE-W" / "evidence" / "registry.json").is_file()
    w.statusBar().showMessage("about the previous case")
    w.case_edit.setText("CASE-X")
    assert not w.btn_report.isVisible() and not w.evidence_list.isVisible() and not w.result.text()
    assert not w.statusBar().currentMessage()
    w.close()
    QCoreApplication.processEvents()


def test_closing_during_a_run_cancels_it_and_waits(qapp, tmp_path, monkeypatch):
    """The window never goes away with its thread running, and the core gets the chance to end the audit log."""
    seen = []

    def slow_run(cfg, sink, cancel):
        seen.append("started")
        seen.append("cancelled" if cancel.wait(20) else "timeout")
        return RuntimeError("cancelled")

    monkeypatch.setattr("rv_hashinv.gui.app.run", slow_run)
    evidence = tmp_path / "a.txt"
    evidence.write_text("a", encoding="utf-8")
    w = MainWindow([str(evidence)])
    w.show()
    w.chk_ts.setChecked(False)
    w.out_edit.setText(str(tmp_path / "out"))
    w.btn_start.click()
    assert wait_until(lambda: seen == ["started"])
    thread = w.thread
    w.close()
    assert seen == ["started", "cancelled"] and w.thread is None and thread.isFinished()
    QCoreApplication.processEvents()  # the queued `done` arrives after the thread is gone


def test_release_banner_follows_the_interface_language(qapp):
    """The start-up release banner is rendered again when the interface language changes (no network: the
    check's result is set by hand; a window built by a test never starts the check)."""
    w = MainWindow([])
    assert not w.update_note.isVisibleTo(w)
    w.update_result = {
        "status": "available",
        "current": "0.1.0",
        "latest": "0.2.0",
        "url": "https://github.com/Panacota96/rv-hashinv/releases/tag/v0.2.0",
    }
    w.render_update()
    assert w.update_note.isVisibleTo(w) and "A new release" in w.update_note.text()
    w.ui_lang.setCurrentIndex([w.ui_lang.itemData(i) for i in range(w.ui_lang.count())].index("fr"))
    assert "Une nouvelle version" in w.update_note.text()
    w.update_result = {"status": "up_to_date", "current": "0.2.0", "latest": "0.2.0"}
    w.render_update()
    assert not w.update_note.isVisibleTo(w)


def test_window_stays_locked_until_the_worker_has_ended(qapp, tmp_path, monkeypatch):
    """run_finished comes before the case log is written: a late error still belongs to that run."""
    release = threading.Event()
    numbers = dict.fromkeys(("items", "errors", "high", "medium", "low", "info", "elapsed_ms"), 1)

    def slow_run(_cfg, emit, _cancel):
        emit({"event": "run_finished", "report_dir": "r", "log_dir": "l", "cancelled": False, **numbers})
        assert release.wait(20)
        emit({"event": "error", "path": None, "message": "case log not written"})

    monkeypatch.setattr(app, "run", slow_run)
    w = MainWindow([str(tmp_path)])
    w.show()
    w.chk_ts.setChecked(False)
    w.out_edit.setText(str(tmp_path / "out"))
    w.btn_start.click()
    assert wait_until(lambda: w.final_event is not None)
    assert w.state.running and not w.case_edit.isEnabled() and not w.btn_start.isEnabled()
    release.set()
    assert wait_until(lambda: not w.state.running)
    assert w.state.phase == "finished" and w.state.warnings == ["-: case log not written"]
    w.case_edit.setText("B")
    assert not w.state.warnings and w.warn_list.count() == 0
    w.close()
    QCoreApplication.processEvents()
