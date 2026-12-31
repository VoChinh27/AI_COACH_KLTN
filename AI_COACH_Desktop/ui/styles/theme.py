from PyQt5.QtGui import QColor, QFont, QPalette


def apply_theme(app, dark, font_size):
    base = "#111C2E" if dark else "#F2F6FB"
    panel = "#192840" if dark else "#FFFFFF"
    text = "#ECF3FC" if dark else "#172B48"
    muted = "#B1C2D8" if dark else "#536A86"
    border = "#334661" if dark else "#DCE6F2"
    alt = "#21324D" if dark else "#F5F8FD"
    accent = "#80ABFF" if dark else "#145BDA"
    warning = "#F6CD72" if dark else "#815000"
    light_blue = "#243F6C" if dark else "#E6EFFF"

    app.setFont(QFont("Segoe UI", int(font_size)))
    palette = QPalette()
    for key, color in ((QPalette.Window, base), (QPalette.WindowText, text), (QPalette.Text, text),
                       (QPalette.Base, panel), (QPalette.AlternateBase, alt), (QPalette.Button, panel),
                       (QPalette.ButtonText, text), (QPalette.Highlight, "#2864D7"), (QPalette.HighlightedText, "#FFFFFF"),
                       (QPalette.ToolTipBase, panel), (QPalette.ToolTipText, text)):
        palette.setColor(key, QColor(color))
    app.setPalette(palette)
    app.setStyleSheet(f"""
        QWidget {{ color: {text}; }}
        QMainWindow, QDialog, QWidget#content {{ background: {base}; }}
        QScrollArea, QScrollArea > QWidget > QWidget {{ background: {base}; border: 0; }}
        QFrame[role="card"] {{ background: {panel}; border: 1px solid {border}; border-radius: 12px; }}
        QFrame#athleticsCard {{ border-top: 3px solid #3F79DA; }}
        QFrame#badmintonCard {{ border-top: 3px solid #238475; }}
        QFrame#header {{ background: {panel}; border-bottom: 1px solid {border}; }}
        QLabel[role="heading"] {{ font-size: 22pt; font-weight: 650; }}
        QLabel[role="section"] {{ font-size: 11pt; font-weight: 650; }}
        QLabel[role="muted"] {{ color: {muted}; }}
        QLabel[role="warning"] {{ color: {warning}; }}
        QLabel[role="kpi"] {{ font-size: 27pt; font-weight: 700; color: {accent}; }}
        QLabel[role="metric"] {{ font-size: 15pt; font-weight: 650; color: {accent}; }}
        QLabel[role="step"] {{ background: {alt}; border-radius: 8px; padding: 10px 7px; color: {muted}; }}
        QLabel[role="step"][active="true"] {{ background: {light_blue}; color: {accent}; font-weight: 650; }}
        QLabel[role="video"] {{ background: #0C1626; color: #B7C9E4; border-radius: 8px; }}
        QWidget#sidebar {{ background: #0E1B31; }}
        QLabel#brand {{ color: #F4F8FE; font-weight: 670; font-size: 11.5pt; }}
        QLabel#brandMark {{ background: #2864D7; color: #FFFFFF; font-weight: 720; font-size: 14pt; border-radius: 10px; }}
        QLabel#sideNote {{ color: #A9BDD8; }}
        QListWidget#navigation {{ background: #0E1B31; border: 0; color: #C2D1E8; outline: 0; }}
        QListWidget#navigation::item {{ padding: 11px 10px; margin: 2px 0; border-radius: 7px; }}
        QListWidget#navigation::item:hover {{ background: #1C3253; }}
        QListWidget#navigation::item:selected {{ background: #2355A9; color: #FFFFFF; font-weight: 600; }}
        QLineEdit, QPlainTextEdit, QComboBox, QSpinBox, QDateEdit, QDateTimeEdit, QListWidget {{
            background: {panel}; border: 1px solid {border}; border-radius: 6px; padding: 6px 8px;
            selection-background-color: #2864D7; min-height: 17px;
        }}
        QComboBox QAbstractItemView {{ background: {panel}; color: {text}; selection-background-color: #2864D7; }}
        QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDateEdit:focus {{ border-color: {accent}; }}
        QPushButton {{
            padding: 7px 11px; min-height: 18px; border: 1px solid {border}; border-radius: 7px;
            background: {panel}; font-weight: 550;
        }}
        QPushButton:hover {{ border-color: {accent}; color: {accent}; }}
        QPushButton:checked {{ background: {light_blue}; color: {accent}; border-color: {accent}; }}
        QPushButton:disabled {{ color: {muted}; background: {alt}; }}
        QPushButton[role="primary"] {{ background: #205ED0; border-color: #205ED0; color: #FFFFFF; }}
        QPushButton[role="primary"]:hover {{ background: #174CB0; }}
        QPushButton[role="primary"]:disabled {{ color: {muted}; background: {alt}; border-color: {border}; }}
        QPushButton#themeToggle {{ background: #162844; border-color: #304768; color: #D7E6FB; }}
        QTableWidget {{ background: {panel}; alternate-background-color: {alt}; border: 1px solid {border};
                        gridline-color: {border}; border-radius: 7px; }}
        QHeaderView::section {{ background: {alt}; padding: 7px 8px; border: 0; border-bottom: 1px solid {border};
                                border-right: 1px solid {border}; font-weight: 630; }}
        QTableWidget::item {{ padding: 4px 6px; }}
        QTabWidget::pane {{ background: {panel}; border: 1px solid {border}; border-radius: 7px; }}
        QTabBar::tab {{ background: {alt}; padding: 9px 12px; margin-right: 3px; border-radius: 5px; }}
        QTabBar::tab:selected {{ background: {light_blue}; color: {accent}; }}
        QSlider::groove:horizontal {{ height: 4px; background: {border}; border-radius: 2px; }}
        QSlider::handle:horizontal {{ width: 12px; margin: -4px 0; background: #3978EE; border-radius: 6px; }}
        QProgressBar {{ border: 0; border-radius: 3px; background: {alt}; max-height: 7px; }}
        QProgressBar::chunk {{ background: #3779EE; border-radius: 3px; }}
        QToolTip {{ color: {text}; background: {panel}; border: 1px solid {border}; }}
        QStatusBar {{ background: {panel}; color: {muted}; }}
    """)

