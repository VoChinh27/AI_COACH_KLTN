import shutil
from pathlib import Path

from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QFileDialog, QHBoxLayout, QTabWidget, QVBoxLayout, QWidget

from ...core.config_manager import atomic_text
from ...workers.qt_process import ProcessJob
from ..widgets.common import button, fill_table, label, scroll, selected, table, translate
from ..widgets.layout import adjustable_splitter
from ..widgets.workspace import ReportBrowser, csv_rows, image_panel, workspace_panel


class BadmintonAggregate(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.job = ProcessJob(self)
        self.job.progress.connect(self.progress)
        self.job.result.connect(self.completed)
        self.job.failed.connect(self.progress)
        self.job.idle.connect(lambda: self.run_button.setEnabled(True))
        body, layout = workspace_panel("Thống kê & Báo cáo tổng hợp")
        controls = QHBoxLayout()
        self.run_button = button("Chạy đánh giá toàn bộ dữ liệu (Run & Evaluate)", self.run, True)
        controls.addWidget(self.run_button)
        controls.addWidget(button("Mở báo cáo tổng hợp", self.summary))
        controls.addWidget(button("Xuất báo cáo…", self.export))
        controls.addStretch()
        layout.addLayout(controls)
        self.notice = label("", "muted", True)
        layout.addWidget(self.notice)
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)
        self.setLayout(QVBoxLayout())
        self.layout().setContentsMargins(0, 0, 0, 0)
        self.layout().addWidget(body)
        self.refresh()

    def refresh(self):
        stored = sorted((self.window.db.storage / "badminton/evaluations").glob("*/Output/_tong_hop/index.html"),
                        key=lambda p: p.stat().st_mtime, reverse=True)
        if stored:
            self.load(stored[0].parent.parent, False)
        else:
            self.load(self.window.config.path_for("badminton_root") / "Output", True)

    def progress(self, text):
        self.notice.setText(text)
        self.window.status(text)

    def run(self):
        try:
            self.job.start("badminton_evaluation", {}, self.window.config.values)
            self.run_button.setEnabled(False)
        except (OSError, RuntimeError) as error:
            self.progress(str(error))

    def completed(self, value):
        self.load(Path(value["output"]), False)
        self.progress(f"{value['scored']}/{value['n']} {translate('video được chấm')} · {value['output']}")

    def load(self, output, archive):
        if getattr(self, "output", None) == output:
            return
        self.output = output
        self.directory = output / "_tong_hop"
        while self.tabs.count():
            widget = self.tabs.widget(0)
            self.tabs.removeTab(0)
            widget.deleteLater()
        self.notice.setText(translate("Báo cáo có sẵn từ engine gốc." if archive else "Kết quả lần đánh giá Desktop gần nhất."))
        data, grid = workspace_panel()
        self.report = ReportBrowser(output)
        self.grid = table(["Video"], 170)
        self.grid.cellDoubleClicked.connect(lambda *_: self.open_video_report())
        grid.addWidget(self.grid, 1)
        grid.addWidget(button("Mở báo cáo từng video", self.open_video_report))
        self.fill(self.grid, "results.csv", per_video=True)
        self.tabs.addTab(adjustable_splitter(Qt.Horizontal, self.window.db.storage, "badminton-summary",
                                             (data, self.report), [580, 490]), translate("Báo cáo từng video"))
        for title, csv_file, chart in (("Leave-One-Video-Out", "evaluation.csv", "scores_overview.png"),
                                       ("Độ phủ dữ liệu", "coverage_summary.csv", "coverage_heatmap_final.png")):
            grid = table(["Video"], 160)
            self.fill(grid, csv_file)
            panes = adjustable_splitter(Qt.Horizontal, self.window.db.storage, csv_file,
                                        (grid, scroll(image_panel(self.directory / chart, title))), [570, 490])
            self.tabs.addTab(panes, translate(title))
        references, area = workspace_panel()
        for exercise in ("ready", "serve"):
            chart = self.directory / f"reference_bands_{exercise}.png"
            area.addWidget(image_panel(chart, exercise))
        self.tabs.addTab(scroll(references), translate("Biểu đồ chuẩn tham chiếu"))
        self.summary_view = ReportBrowser(output)
        self.summary_view.load(self.directory / "index.html")
        self.tabs.addTab(self.summary_view, translate("Báo cáo tổng hợp"))
        self.tabs.setCurrentWidget(self.summary_view)

    def fill(self, grid, filename, per_video=False):
        path = self.directory / filename
        if path.is_file():
            headers, rows = csv_rows(path)
            grid.setColumnCount(len(headers))
            grid.setHorizontalHeaderLabels(headers)
            identifiers = None
            if per_video and "video" in headers:
                key = headers.index("session_uid") if "session_uid" in headers else headers.index("video")
                identifiers = [r[key] for r in rows]
            fill_table(grid, rows, identifiers)
            grid.resizeColumnsToContents()
            for i in range(grid.columnCount()):
                grid.setColumnWidth(i, min(260, max(80, grid.columnWidth(i))))

    def summary(self):
        self.tabs.setCurrentWidget(self.summary_view)
        self.summary_view.load(self.directory / "index.html")

    def open_video_report(self):
        if key := selected(self.grid):
            self.report.load(self.output / key / "report.html")

    def export(self):
        browser = self.report if self.tabs.currentIndex() == 0 else self.summary_view
        source = Path(browser.source().toLocalFile()) if browser.source().isLocalFile() else self.directory / "index.html"
        formats = "HTML (*.html);;CSV (*.csv)"
        path, selection = QFileDialog.getSaveFileName(self, translate("Xuất báo cáo…"), "tong-hop-cau-long", formats)
        if not path:
            return
        target = Path(path)
        try:
            if "CSV" in selection:
                csv_name = {1: "evaluation.csv", 2: "coverage_summary.csv"}.get(self.tabs.currentIndex(), "results.csv")
                shutil.copyfile(self.directory / csv_name, target if target.suffix else target.with_suffix(".csv"))
            else:
                from ...services.badminton_workspace import inline_report
                atomic_text(target if target.suffix else target.with_suffix(".html"), inline_report(source))
        except (OSError, ValueError) as error:
            self.window.message("Xuất báo cáo thất bại", str(error))

