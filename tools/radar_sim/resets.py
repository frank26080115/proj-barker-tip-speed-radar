"""Per-setting reset controls shared by the side panel and instrument views."""
from functools import partial

from PySide6 import QtCore as Q, QtGui as G, QtWidgets as W


def reset_icon():
    # Draw the arrow at double resolution so it works with the minimal
    # offscreen font set as well as on high-DPI Windows displays.
    pixmap = G.QPixmap(32, 32)
    pixmap.fill(Q.Qt.transparent)
    pixmap.setDevicePixelRatio(2)
    painter = G.QPainter(pixmap)
    painter.setRenderHint(G.QPainter.Antialiasing)
    painter.setPen(G.QPen(G.QColor("#99c9ee"), 1.6, Q.Qt.SolidLine, Q.Qt.RoundCap))
    painter.drawArc(Q.QRectF(3, 3, 10, 10), 205*16, 300*16)
    painter.drawLine(3, 2, 3, 6)
    painter.drawLine(3, 6, 7, 6)
    painter.end()
    return G.QIcon(pixmap)


class ResetButton(W.QToolButton):
    """Snapshot the editor after initialization, before any simulation runs."""

    def __init__(self, editor, action=None, label=None):
        super().__init__()
        if action is None:
            if isinstance(editor, W.QComboBox):
                action = partial(editor.setCurrentIndex, editor.currentIndex())
                label = editor.currentText()
            elif isinstance(editor, W.QAbstractButton):
                action = partial(editor.setChecked, editor.isChecked())
                label = "On" if editor.isChecked() else "Off"
            else:
                action = partial(editor.setValue, editor.value())
                label = editor.text() if isinstance(editor, W.QAbstractSpinBox) else str(editor.value())
        self.setObjectName("reset")
        self.setIcon(reset_icon())
        self.setFixedSize(21, 21)
        self.setToolTip(f"Reset to default · {label}")
        self.setAccessibleName(self.toolTip())
        self.clicked.connect(lambda: action())
        editor.reset_button = self
        editor.installEventFilter(self)
        self.setEnabled(editor.isEnabled())

    def eventFilter(self, editor, event):
        # Rate locks, hidden traces and the shared dual-rate panel change
        # after construction. Never leave a stale reset beside another field.
        if event.type() == Q.QEvent.EnabledChange:
            self.setEnabled(editor.isEnabled())
        elif event.type() == Q.QEvent.HideToParent:
            self.hide()
        elif event.type() == Q.QEvent.ShowToParent:
            self.show()
        return False


def with_reset(editor, action=None, label=None):
    layout = W.QHBoxLayout()
    layout.setSpacing(2)
    layout.addWidget(editor)
    layout.addWidget(ResetButton(editor, action, label))
    return layout
