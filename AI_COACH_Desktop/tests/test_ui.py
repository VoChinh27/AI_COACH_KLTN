import os
from pathlib import Path
from time import monotonic

from PyQt5.QtCore import QEvent, QEventLoop, QPoint, QPointF, Qt, QTimer
from PyQt5.QtGui import QMouseEvent, QWheelEvent
from PyQt5.QtTest import QTest
from PyQt5.QtWidgets import QApplication
import pytest

from AI_COACH_Desktop.core.config_manager import APP_ROOT, ConfigManager, read_json
from AI_COACH_Desktop.core.result_schema import file_hash, session_uid, write_json
from AI_COACH_Desktop.database.repositories import save_person
from AI_COACH_Desktop.engines.badminton_engine import normalize_badminton
from AI_COACH_Desktop.ui.main_window import MainWindow
from AI_COACH_Desktop.ui.widgets.phase_review import PhaseReview
from AI_COACH_Desktop.ui.widgets.image_viewer import ImageItem, ImageViewer
from AI_COACH_Desktop.ui.pages.verification import SourceDialog


def until(predicate, timeout=10):
    loop = QEventLoop()
    timer = QTimer()
    timer.setInterval(25)
    start = monotonic()
    timer.timeout.connect(lambda: loop.quit() if predicate() or monotonic() - start >= timeout else None)
    timer.start()
    loop.exec_()
    timer.stop()
    return predicate()


@pytest.fixture(scope="session")
def qapp():
    app = QApplication.instance() or QApplication([])
    app.setStyle("Fusion")
    return app


@pytest.fixture
def window(tmp_path, qapp):
    cfg = ConfigManager(tmp_path / "settings.yaml")
    cfg.save({"data_dir": str(tmp_path / "data")})
    window = MainWindow(cfg)
    window.show()
    qapp.processEvents()
    yield window
    window.export_job.shutdown()
    window.analysis.job.shutdown()
    window.references.job.shutdown()
    window.close()
    qapp.processEvents()


def test_native_navigation_preview_sprint_availability_and_theme(window):
    for i in range(9):
        window.navigate(i)
        assert window.stack.currentIndex() == i and window.heading.text()
    assert until(lambda: bool(window.health))
    assert "sprint_start" in window.health
    analysis = window.analysis
    window.navigate(1)
    assert analysis.load_video(str(APP_ROOT.parent / "Badminton_3D/Input/coach_ready_04.mp4"))
    assert "FPS" in analysis.file_info.text() and analysis.player.count > 0
    analysis.sport.setCurrentIndex(analysis.sport.findData("badminton"))
    analysis.exercise.setCurrentIndex(analysis.exercise.findData("serve"))
    assert analysis.hand.isVisible()
    window.switch_theme()
    assert window.config.values["theme"] == "dark"


def test_sprint_review_requires_front_leg_and_preserves_edits(qapp):
    proposal = {"boundaries": [273, 292, 357, 382, 446], "valid_frames": list(range(454)),
                "meta": {"boundary_conf": [.8, .7, .8, .65, .9]}}
    review = PhaseReview(proposal, 454)
    approvals = []
    review.accepted.connect(approvals.append)
    assert not review.approve.isEnabled()
    review.move(1, 293)
    review.undo()
    assert review.boundaries[1] == 292
    review.redo()
    assert review.boundaries[1] == 293
    review.reset()
    assert review.boundaries == proposal["boundaries"]
    review.checks["drive_phase"].setChecked(True)
    review.foot.setCurrentIndex(review.foot.findData("left"))
    review.approve.click()
    assert approvals == [{"confirmed": True, "front_leg": "left", "boundaries": proposal["boundaries"],
                          "absent": ["drive_phase"]}]
    review.close()


def test_saved_result_overlay_timeline_and_export_worker(window):
    student = save_person(window.db, "students", "QA", "Nguyễn Minh")
    source = APP_ROOT.parent / "Badminton_3D/Output/trainee_serve_01_20261205_151500"
    raw = read_json(source / "report.json")
    uid = session_uid()
    current = window.db.storage / "sessions" / uid
    import shutil
    shutil.copytree(source, current)
    shutil.copyfile(APP_ROOT.parent / "Badminton_3D/Input/trainee_serve_01.mp4", current / "input.mp4")
    result = normalize_badminton({"uid": uid, "student_id": student, "exercise": "serve",
                                  "video_metadata": {"frames": raw["n_frames"], "fps": raw["fps"]}}, raw, current, {})
    result.artifacts.update(input="input.mp4", raw="raw_result.json")
    write_json(current / "raw_result.json", raw)
    write_json(current / "report.json", result.to_dict())
    window.open_unsaved(uid)
    viewer = window.view
    assert viewer.player.count and viewer.timeline.spans
    viewer.player.seek(10)
    viewer.player.surface.set_zoom(2.)
    viewer.player.speed.setCurrentIndex(viewer.player.speed.findData(.5))
    viewer.inputs.setCurrentIndex(1)
    assert viewer.player.path.name == "overlay.mp4"
    assert viewer.player.frame == viewer.timeline.frame == 10
    assert viewer.player.surface.zoom == 2. and viewer.player.speed.currentData() == .5
    viewer.expand.click()
    assert viewer.detail_box.isHidden() and viewer.tabs.isHidden() and not viewer.timeline.isHidden()
    viewer.expand.click()
    finding = next(row for row in viewer.findings if row["frame"] is not None)
    viewer.show_finding(finding)
    assert viewer.player.frame == finding["frame"] and viewer.detail.text()
    viewer.save_result()
    window.navigate(4)
    assert window.pages[4].grid.rowCount() == 1
    window.open_saved(uid)
    assert window.view.persisted
    out = window.db.storage / "test.pdf"
    window.export_job.start("export", {"result": result.to_dict(), "directory": str(current),
                            "student": {"code": "QA", "name": "Nguyễn Minh"}, "format": "PDF", "target": str(out)},
                            window.config.values)
    assert until(lambda: not window.export_job.busy and out.is_file())


def test_video_zoom_pan_keyboard_and_fullscreen_keep_frame(window, qapp):
    window.navigate(1)
    analysis = window.analysis
    asset = APP_ROOT.parent / "Badminton_3D/Input/coach_ready_04.mp4"
    assert analysis.load_video(str(asset))
    player, surface = analysis.player, analysis.player.surface
    file_before = file_hash(asset)
    player.seek(15)
    surface.set_zoom(1.)
    surface.step(1)
    assert surface.zoom == 1.25
    surface.step(-1)
    assert surface.zoom == 1.
    surface.fit()
    assert surface.zoom is None
    surface.set_zoom(2.)
    point = QPointF(surface.width() / 2, surface.height() / 2)
    wheel = QWheelEvent(point, surface.mapToGlobal(point.toPoint()), QPoint(), QPoint(0, 120), Qt.NoButton,
                        Qt.ControlModifier, Qt.NoScrollPhase, False)
    qapp.sendEvent(surface, wheel)
    assert surface.zoom == 3.
    surface.set_zoom(2.)
    rect = surface.image_rect()
    assert rect.width() / rect.height() == pytest.approx(surface.image.width() / surface.image.height())
    anchor = QPointF(surface.width() / 2 + 6, surface.height() / 2 + 6)
    before = (anchor.x() - rect.x()) / rect.width()
    surface.set_zoom(3., anchor)
    after = surface.image_rect()
    assert (anchor.x() - after.x()) / after.width() == pytest.approx(before)
    position = QPointF(surface.width() / 2, surface.height() / 2)
    press = QMouseEvent(QEvent.MouseButtonPress, position, Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    move = QMouseEvent(QEvent.MouseMove, position + QPointF(33, 21), Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
    release = QMouseEvent(QEvent.MouseButtonRelease, position, Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
    for action in (press, move, release):
        qapp.sendEvent(surface, action)
    assert surface.image_rect().x() > after.x() and surface.image_rect().y() > after.y()
    surface.setFocus()
    QTest.keyClick(surface, Qt.Key_Right)
    assert player.frame == 16 and surface.zoom == 3.
    player.toggle()
    player.advance()
    assert player.frame >= 17 and surface.zoom == 3.
    player.pause()
    frame = player.frame
    player.toggle_fullscreen()
    qapp.processEvents()
    assert player.fullscreen.dialog.isFullScreen()
    QTest.keyClick(player.fullscreen.dialog, Qt.Key_Escape)
    qapp.processEvents()
    assert player.fullscreen.dialog is None
    assert player.frame == frame and surface.zoom == 3.
    surface.setFocus()
    QTest.keyClick(surface, Qt.Key_0, Qt.ControlModifier)
    assert surface.zoom is None
    player.play_button.setFocus()
    QTest.keyClick(player.play_button, Qt.Key_Space)
    assert player.timer.isActive()
    player.pause()
    player.slider.setFocus()
    frame = player.frame
    QTest.keyClick(player.slider, Qt.Key_Right)
    assert player.frame == frame + 1
    assert file_hash(asset) == file_before


def test_image_viewer_uses_original_file_and_gallery(tmp_path, qapp):
    directory = APP_ROOT.parent / "Badminton_3D/Output/_tong_hop"
    first = directory / "coverage_heatmap_final.png"
    second = directory / "coverage_heatmap_raw.png"
    viewer = ImageViewer([ImageItem("Chất lượng khớp", first), ImageItem("Ảnh gốc", second)])
    viewer.show()
    qapp.processEvents()
    assert not viewer.surface.image.isNull()
    viewer.surface.set_zoom(4.)
    viewer.next.click()
    assert viewer.index == 1 and viewer.surface.zoom is None
    viewer.fullscreen()
    assert viewer.isFullScreen()
    QTest.keyClick(viewer, Qt.Key_Escape)
    assert not viewer.isFullScreen() and viewer.index == 1
    output = tmp_path / "goc.png"
    viewer.images[viewer.index].save(output, viewer.surface.image)
    assert output.read_bytes() == second.read_bytes()
    viewer.close()


def test_verification_page_sources_filters_and_export(window, tmp_path, qapp):
    window.open_verification()
    view = window.verification
    assert until(lambda: bool(view.catalog))
    assert view.tabs.count() == 6
    view.filters["sport"].setCurrentIndex(view.filters["sport"].findData("athletics"))
    view.filters["config"].setCurrentIndex(view.filters["config"].findData("V3.2"))
    assert len(view.visible()[0]) == 2
    view.tabs.setCurrentIndex(1)
    qapp.processEvents()
    source = next(b["source"] for b in view.visible()[0] if "phases" in b)
    popup = SourceDialog(Path(source), window)
    from PyQt5.QtWidgets import QPlainTextEdit
    assert "V001" in popup.findChild(QPlainTextEdit).toPlainText()
    popup.close()
    out = tmp_path / "validation.html"
    window.export_verification(str(out), {**view.catalog, "blocks": view.visible()[0], "filters": "Điền kinh · V3.2",
                                           "phase": "overall"})
    assert until(lambda: not window.export_job.busy and out.is_file(), 25)


@pytest.mark.skipif(os.environ.get("AI_COACH_REAL_E2E") != "1", reason="Run actual inference on request")
def test_real_ready_from_window_to_database_and_export(window):
    student = save_person(window.db, "students", "QA", "Học viên kiểm thử")
    assert until(lambda: window.health.get("ready", {}).get("ready"))
    window.navigate(1)
    analysis = window.analysis
    analysis.sport.setCurrentIndex(analysis.sport.findData("badminton"))
    analysis.refresh_students(student)
    assert analysis.load_video(str(APP_ROOT.parent / "Badminton_3D/Input/coach_ready_04.mp4"))
    assert analysis.start.isEnabled()
    analysis.start.click()
    completed = until(lambda: not analysis.job.busy, 170)
    assert completed and window.view, analysis.message.text()
    assert window.view.data["status"] == "SCORED"
    window.view.save_result()
    uid = window.view.data["session_uid"]
    window.navigate(4)
    window.open_saved(uid)
    assert window.view.persisted and window.view.asset("overlay").exists()
    path = window.db.storage / "real-ready.pdf"
    window.export_job.start("export", {"result": window.view.data, "directory": str(window.view.directory),
                            "student": {"code": "QA", "name": "Học viên kiểm thử"}, "format": "PDF", "target": str(path)},
                            window.config.values)
    assert until(lambda: not window.export_job.busy and path.is_file())

