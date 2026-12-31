from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import (QAbstractItemView, QApplication, QComboBox, QFrame, QHeaderView, QLabel, QPushButton,
                             QScrollArea, QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..i18n import ENGLISH


def translate(value):
    app = QApplication.instance()
    return ENGLISH.get(value, value) if app and app.property("ui_language") == "en" else value


def caption(value):
    return translate(value).replace(" & ", " && ")


def label(text="", role="", wrap=False):
    item = QLabel(translate(text))
    item.setTextFormat(Qt.PlainText)
    item.setWordWrap(wrap)
    if role:
        item.setProperty("role", role)
    return item


def button(caption, fn=None, primary=False):
    item = QPushButton(translate(caption).replace(" & ", " && "))
    item.setCursor(Qt.PointingHandCursor)
    if primary:
        item.setProperty("role", "primary")
    if fn:
        item.clicked.connect(fn)
    return item


def card(title=None):
    panel = QFrame()
    panel.setProperty("role", "card")
    box = QVBoxLayout(panel)
    box.setContentsMargins(16, 14, 16, 14)
    box.setSpacing(10)
    if title:
        box.addWidget(label(title, "section"))
    return panel, box


def scroll(body):
    area = QScrollArea()
    area.setFrameShape(QFrame.NoFrame)
    area.setWidgetResizable(True)
    area.setWidget(body)
    return area


def page():
    widget = QWidget()
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(24, 19, 24, 22)
    layout.setSpacing(14)
    return widget, layout


def combo(items=()):
    field = QComboBox()
    field.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
    field.setMinimumContentsLength(10)
    for name, value in items:
        field.addItem(translate(name), value)
    return field


def populate(field, items, current=None):
    if current is None:
        current = field.currentData()
    field.blockSignals(True)
    field.clear()
    for name, value in items:
        field.addItem(translate(name), value)
    field.setCurrentIndex(max(0, field.findData(current)))
    field.blockSignals(False)


def table(headers, minimum=140):
    view = QTableWidget(0, len(headers))
    view.setHorizontalHeaderLabels([translate(h) for h in headers])
    view.setSelectionBehavior(QAbstractItemView.SelectRows)
    view.setSelectionMode(QAbstractItemView.SingleSelection)
    view.setEditTriggers(QAbstractItemView.NoEditTriggers)
    view.setAlternatingRowColors(True)
    view.verticalHeader().hide()
    view.verticalHeader().setDefaultSectionSize(35)
    view.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    view.horizontalHeader().setStretchLastSection(True)
    view.setMinimumHeight(minimum)
    view.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
    return view


def fill_table(view, rows, ids=None):
    view.blockSignals(True)
    view.setRowCount(len(rows))
    for row, values in enumerate(rows):
        for column, val in enumerate(values):
            item = QTableWidgetItem(str(val) if val is not None else "—")
            item.setToolTip(item.text())
            if ids is not None and column == 0:
                item.setData(Qt.UserRole, ids[row])
            view.setItem(row, column, item)
    view.blockSignals(False)


def selected(view):
    row = view.currentRow()
    return view.item(row, 0).data(Qt.UserRole) if row >= 0 and view.item(row, 0) else None

