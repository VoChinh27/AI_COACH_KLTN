from PyQt5.QtCore import QByteArray, QSettings
from PyQt5.QtWidgets import QSplitter


def adjustable_splitter(orientation, storage, name, widgets, sizes):
    splitter = QSplitter(orientation)
    splitter.setChildrenCollapsible(False)
    splitter.setHandleWidth(8)
    for widget in widgets:
        splitter.addWidget(widget)
    prefs = QSettings(str(storage / "viewer-layout.ini"), QSettings.IniFormat, splitter)
    state = prefs.value(name)
    if not isinstance(state, QByteArray) or not splitter.restoreState(state):
        splitter.setSizes(sizes)
    splitter.splitterMoved.connect(lambda *_: prefs.setValue(name, splitter.saveState()))
    return splitter

