import os

import pytest
from PyQt5.QtWidgets import QFileDialog

from AI_COACH_Desktop.core.config_manager import APP_ROOT, ConfigManager, read_json, read_yaml
from AI_COACH_Desktop.core.result_schema import file_hash
from AI_COACH_Desktop.database.repositories import list_sessions, save_person
from AI_COACH_Desktop.services.badminton_workspace import inline_report
from AI_COACH_Desktop.ui.sports_window import SportsWindow
from AI_COACH_Desktop.tests.test_ui import qapp, until


@pytest.fixture
def sports(tmp_path, qapp):
    config = ConfigManager(tmp_path / "settings.yaml")
    config.save({**ConfigManager().values, "data_dir": str(tmp_path / "data"), "theme": "light", "language": "vi"})
    window = SportsWindow(config)
    window.resize(1200, 790)
    window.show()
    qapp.processEvents()
    yield window
    active = () if window.sprint is None else (window.sprint.job, window.sprint.yaml_job)
    if window.badminton:
        active += (window.video.job, window.live.job, window.references.job, window.references.cfg_job, window.aggregate.job)
    for job in active:
        job.shutdown()
    window.close()
    qapp.processEvents()


def test_sport_home_guide_reference_and_language(sports, qapp):
    assert sports.stack.currentWidget() is sports.home
    assert len(sports.home_labels) == 2
    assert not sports.history_button.isVisible()
    sports.open_sprint()
    sprint = sports.sprint
    qapp.processEvents()
    assert sprint.count() == 5 and sprint.currentIndex() == 0
    assert not sprint.isTabEnabled(1)
    assert len(sprint.guide.copy) >= 12
    assert not sprint.guide.consent.isEnabled()
    scrollbar = sprint.guide.scroller.verticalScrollBar()
    scrollbar.setValue(scrollbar.maximum())
    assert sprint.guide.consent.isEnabled()
    sprint.guide.consent.click()
    sprint.guide.next.click()
    assert sprint.currentIndex() == 1
    sprint.code.setText("HV-01")
    sports.language("en")
    assert sprint.code.text() == "HV-01"
    assert sprint.tabText(1).replace("&&", "&") == "① Video & Settings"
    assert sprint.guide.copy[0][0].text() == sprint.guide.copy[0][1][1]
    sports.toggle_theme()
    assert sports.config.values["sprint_theme"] == "dark" and sports.config.values["theme"] == "light"
    sports.go_home()
    sports.open_badminton()
    assert sports.badminton.count() == 5
    assert sports.badminton.tabText(0) == "Video scoring"
    sports.badminton.setCurrentWidget(sports.references)
    assert sports.references.places["ready"][1].rowCount() > 0
    assert sports.references.places["serve"][1].rowCount() > 0
    sports.badminton.setCurrentWidget(sports.aggregate)
    assert sports.aggregate.grid.rowCount() > 0
    assert sports.aggregate.summary_view.source().isLocalFile()
    assert not sports.aggregate.report.openExternalLinks()
    original = sports.aggregate.directory / "index.html"
    exported = inline_report(original)
    assert "data:image/png;base64," in exported and "file:///" in exported
    sports.badminton.setCurrentWidget(sports.lookup)
    assert sports.lookup.archive is not None
    sports.go_home()
    sports.open_sprint()
    assert sports.sprint is sprint
    assert sprint.code.text() == "HV-01"


def test_bad_local_sprint_yaml_is_blocked(sports, tmp_path, qapp):
    sports.open_sprint()
    page = sports.sprint
    assert until(lambda: page.validation is not None)
    bad = tmp_path / "bad.yaml"
    bad.write_text("missing: [", encoding="utf-8")
    page.set_yaml(bad)
    assert until(lambda: not page.yaml_job.busy)
    assert not page.next_phase.isEnabled()
    assert "log" in page.yaml_state.text()
    good = sports.config.path_for("sprint_root") / "config/sport_configs/sprint_start.yaml"
    page.set_yaml(good)
    assert until(lambda: page.validation is not None and not page.validation["errors"])


def test_badminton_scopes_and_local_config(sports, qapp):
    athlete = save_person(sports.db, "students", "RUNNER", "Runner")
    badminton = save_person(sports.db, "students", "PLAYER", "Player")
    with sports.db.connect() as conn:
        conn.execute("INSERT INTO app_settings VALUES (?,?)", (f"badminton.students.{badminton}", "1"))
    sports.open_badminton()
    sports.badminton.setCurrentWidget(sports.lookup)
    assert sports.lookup.students.persons[0]["id"] == badminton
    assert all(row["id"] != athlete for row in sports.lookup.students.persons)
    source = sports.config.path_for("badminton_root") / "config/badminton3d.yaml"
    checksum = file_hash(source)
    job = sports.references.cfg_job
    received = []
    job.result.disconnect(sports.references.config_read)
    job.result.connect(received.append)
    job.start("badminton_settings", {"changes": [{"keys": ["scoring", "critical_cap"], "value": 71}]}, sports.config.values)
    assert until(lambda: not job.busy)
    assert received and received[0]["groups"]
    target = sports.db.storage / "config/badminton3d.yaml"
    assert read_yaml(target)["scoring"]["critical_cap"] == 71
    assert file_hash(target.with_suffix(".yaml.bak")) == checksum == file_hash(source)


@pytest.mark.skipif(os.getenv("AI_COACH_REDESIGN_REAL") != "1", reason="Run native real-media flows explicitly")
def test_real_ready_serve_and_lookup(sports, qapp, tmp_path, monkeypatch):
    sports.open_badminton()
    page = sports.video
    athlete = save_person(sports.db, "students", "LIVE1", "Học viên QA")
    with sports.db.connect() as conn:
        conn.execute("INSERT INTO app_settings VALUES (?,?)", (f"badminton.students.{athlete}", "1"))
    page.refresh()
    page.student.setCurrentIndex(page.student.findData(athlete))
    sample = sports.config.path_for("badminton_root") / "Input"
    for exercise, name in (("ready", "trainee_ready_04.mp4"), ("serve", "trainee_serve_01.mp4")):
        page.exercise.setCurrentIndex(page.exercise.findData(exercise))
        page.load_video(sample / name)
        page.analyze()
        assert until(lambda: not page.job.busy, 220)
        assert page.result_host is not None, page.progress.text()
        result = page.result_host.data
        assert result["exercise"] == exercise
        assert result["overall_score"] == pytest.approx(37.42 if exercise == "ready" else 65, abs=.025)
        assert result["overall_score"] == pytest.approx(read_json(page.result_host.directory / "raw_result.json")["score"]["overall"])
        assert page.result_host.asset("overlay").is_file()
        assert page.result_host.tabs.count() == 6
        page.back()
    sports.badminton.setCurrentWidget(sports.lookup)
    students = sports.lookup.students
    students.directory.selectRow(0)
    students.links.selectRow(0)
    students.open_link()
    assert students.inline.cap and students.sources.count() == 2
    assert len(list_sessions(sports.db, sport="badminton", student=athlete)) == 2


@pytest.mark.skipif(os.getenv("AI_COACH_REDESIGN_REAL") != "1", reason="Run native real-media flows explicitly")
def test_real_sprint_gate_redesign_and_export(sports, qapp, tmp_path, monkeypatch):
    candidates = list((APP_ROOT / "storage/sessions").glob("*/input/IMG_7029.MOV"))
    candidates += list((APP_ROOT / ".qa/sprint-img7029/sessions").glob("*/input/IMG_7029.MOV"))
    if not candidates:
        pytest.skip("The real test clip IMG_7029.MOV is missing")
    source = candidates[0]
    source_sha = file_hash(source)
    sports.open_sprint()
    sprint = sports.sprint
    assert until(lambda: sprint.validation is not None)
    sprint.guide.scroller.verticalScrollBar().setValue(sprint.guide.scroller.verticalScrollBar().maximum())
    sprint.guide.consent.click()
    sprint.guide.next.click()
    sprint.code.setText("S001")
    sprint.name.setText("Vận động viên QA")
    sprint.load_video(source)
    sprint.next_phase.click()
    sprint.extract.click()
    assert until(lambda: not sprint.job.busy, 480), sprint.phase_status.text()
    assert sprint.review is not None, sprint.phase_status.text()
    assert not sprint.review.approve.isEnabled() and not sprint.isTabEnabled(3)
    suggested = sprint.review.proposal["front_leg"]
    assert sprint.review.radios[suggested].isChecked()
    assert sprint.review.foot.currentData() == suggested
    assert not sprint.review.foot_confirmation.isChecked()
    assert not sprint.review.approve.isEnabled()
    sprint.review.foot_confirmation.click()
    assert sprint.review.approve.isEnabled()
    sprint.review.approve.click()
    assert until(lambda: not sprint.job.busy, 240), sprint.phase_status.text()
    assert sprint.result is not None, sprint.phase_status.text()
    result = sprint.result.data
    assert result["overall_score"] == pytest.approx(73.8797582050046)
    assert sprint.isTabEnabled(4)
    assert file_hash(source) == source_sha == file_hash(sprint.result.asset("input"))
    assert len(list_sessions(sports.db, sport="athletics")) == 1
    sprint.unlock(4)
    target = tmp_path / "bao-cao.txt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(target), "TXT"))
    sprint.export("TXT")
    assert until(lambda: not sports.export_job.busy)
    assert sprint.exported and "73.88" in target.read_text(encoding="utf-8")
    target = tmp_path / "bao-cao.pdf"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_: (str(target), "PDF"))
    sprint.export("PDF")
    assert until(lambda: not sports.export_job.busy, 45)
    assert target.read_bytes().startswith(b"%PDF")
    sports.show_history()
    assert sports.history.view.rowCount() == 1

