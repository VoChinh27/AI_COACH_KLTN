from PyQt5.QtGui import QColor, QFont, QPalette


PALETTES = {
    "light": dict(bg="#f2f2f6", surface="#ffffff", button="#e9e9ee", text="#1b1c20",
                  muted="#565b66", border="#b7bac4", accent="#1d4ed8", hover="#dfe3ec",
                  warn="#906010", err="#c0392b", ok="#1e8449", select="#c6d5fc"),
    "dark": dict(bg="#1e1f24", surface="#272930", button="#32353d", text="#e8e8ea",
                 muted="#a9abb4", border="#535661", accent="#3b82f6", hover="#3a3d46",
                 warn="#f1c40f", err="#ff796e", ok="#4bd786", select="#2f5fb3"),
}


def sprint_palette(theme):
    return PALETTES.get(theme, PALETTES["light"])


def apply_sprint_theme(app, theme, font_size):
    c = sprint_palette(theme)
    app.setFont(QFont("Segoe UI", font_size))
    palette = QPalette()
    for role, key in (
        (QPalette.Window, "bg"), (QPalette.Base, "surface"), (QPalette.AlternateBase, "button"),
        (QPalette.Button, "button"), (QPalette.WindowText, "text"), (QPalette.Text, "text"),
        (QPalette.ButtonText, "text"), (QPalette.Highlight, "select"), (QPalette.HighlightedText, "text"),
        (QPalette.ToolTipBase, "surface"), (QPalette.ToolTipText, "text"),
    ):
        palette.setColor(role, QColor(c[key]))
    app.setPalette(palette)
    bg, surface, btn, ink = (c[key] for key in ("bg", "surface", "button", "text"))
    muted, border, blue, hover = (c[key] for key in ("muted", "border", "accent", "hover"))
    select = c["select"]
    app.setStyleSheet(f"""
        QWidget {{ color: {ink}; }}
        QMainWindow, QDialog, QWidget#content, QTabWidget#sprintTabs {{ background: {bg}; }}
        QLabel {{ background: transparent; }}
        QLabel#sprintTitle {{ color: {blue}; font-weight: 700; font-size: {round(font_size * 1.9)}pt; }}
        QLabel#sprintSection {{ font-weight: 700; font-size: {round(font_size * 1.25)}pt; }}
        QLabel[role="warning"] {{ color: {c['warn']}; }}
        QLabel[role="muted"] {{ color: {muted}; }}
        QLabel#sprintScore {{ font-size: {round(font_size * 1.8)}pt; }}
        QLabel#sprintScore[tone="good"] {{ color: {c['ok']}; }}
        QLabel#sprintScore[tone="warn"] {{ color: {c['warn']}; }}
        QLabel#sprintScore[tone="error"] {{ color: {c['err']}; }}
        QLabel#sprintScore[tone="missing"] {{ color: {muted}; }}
        QFrame#sprintScoreCard, QFrame#sprintFindingCard {{
            background: {surface}; border: 1px solid {border}; border-radius: 8px; }}
        QFrame#sprintScoreCard[reference="true"] {{ border: 2px dashed {muted}; }}
        QGroupBox {{ border: 1px solid {border}; border-radius: 8px; margin-top: 1.5em; padding: 7px; }}
        QGroupBox::title {{ subcontrol-origin: margin; left: 11px; padding: 0 5px; }}
        QCheckBox, QRadioButton {{ spacing: 6px; }}
        QCheckBox::indicator {{ width: 17px; height: 17px; }}
        QRadioButton::indicator {{ width: 14px; height: 14px; }}
        QPushButton {{ background: {btn}; border: 1px solid {border}; border-radius: 6px;
                       padding: 5px 12px; min-height: 17px; }}
        QPushButton:hover {{ background: {hover}; border-color: {blue}; }}
        QPushButton:pressed, QPushButton:checked {{ color: white; background: {blue}; border-color: {blue}; }}
        QPushButton:disabled {{ color: {muted}; background: {surface}; border-color: {btn}; }}
        QPushButton[transport="true"] {{ padding: 5px 7px; }}
        QTabWidget::pane {{ background: {bg}; border: 1px solid {border}; border-radius: 5px; }}
        QTabBar::tab {{ background: {btn}; border: 1px solid {border}; padding: 7px 15px;
                        margin-right: 2px; border-top-left-radius: 6px; border-top-right-radius: 6px; }}
        QTabBar::tab:selected {{ color: white; background: {blue}; }}
        QTabBar::tab:disabled {{ color: {muted}; background: {surface}; }}
        QLineEdit, QPlainTextEdit, QTextBrowser, QComboBox, QDateTimeEdit, QSpinBox {{
            background: {surface}; border: 1px solid {border}; border-radius: 5px; padding: 3px 5px;
            selection-background-color: {select}; }}
        QLineEdit:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {blue}; }}
        QTableWidget, QTreeWidget {{ background: {surface}; border: 1px solid {border};
            gridline-color: {border}; selection-background-color: {select}; }}
        QHeaderView::section {{ background: {btn}; border: 1px solid {border}; font-weight: bold; padding: 5px; }}
        QScrollArea {{ background: {bg}; border: 0; }}
        QScrollArea > QWidget > QWidget {{ background: {bg}; }}
        QScrollBar:vertical {{ background: {bg}; width: 13px; }}
        QScrollBar:horizontal {{ background: {bg}; height: 13px; }}
        QScrollBar::handle {{ background: {border}; border-radius: 6px; min-height: 24px; min-width: 24px; }}
        QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
        QSlider::groove:horizontal {{ height: 5px; background: {border}; border-radius: 3px; }}
        QSlider::handle:horizontal {{ width: 15px; margin: -5px 0; border-radius: 7px; background: {blue}; }}
        QSplitter::handle {{ background: transparent; }}
        QSplitter::handle:hover {{ background: {border}; }}
        QStatusBar {{ background: {btn}; color: {muted}; }}
    """)

