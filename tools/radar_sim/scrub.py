"""Horizontal value scrubbing for numeric editors and stepped numeric choices."""
from PySide6 import QtCore as Q, QtWidgets as W


class Scrubber(Q.QObject):
    finished = Q.Signal()

    def __init__(self, window):
        super().__init__(window)
        self.active = None
        self.dragging = False
        self.targets = {}
        for box in window.findChildren(W.QAbstractSpinBox):
            self.watch(box.lineEdit(), box)
        for box in window.findChildren(W.QComboBox):
            # A numeric combobox (FFT size, oversampling, etc.) steps through
            # its legal choices. Preserve ordinary menu behavior on click.
            if box.count() and all(box.itemText(i)[0].isdigit() for i in range(box.count())):
                self.watch(box, box)

    def watch(self, obj, box):
        self.targets[obj] = box
        obj.installEventFilter(self)
        obj.setCursor(Q.Qt.SizeHorCursor)
        tip = "Drag left/right to adjust · Shift fine · Ctrl coarse"
        obj.setToolTip((box.toolTip() + "\n" + tip).strip())

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind == Q.QEvent.MouseButtonPress and event.button() == Q.Qt.LeftButton:
            box = self.targets[obj]
            if not box.isEnabled():
                return False
            box.setFocus(Q.Qt.MouseFocusReason)
            self.active = obj
            self.dragging = False
            self.x = event.globalPosition().x()
            self.combo = isinstance(box, W.QComboBox)
            self.value = box.currentIndex() if self.combo else box.value()
            return True
        if obj is not self.active:
            return False
        if kind == Q.QEvent.MouseMove:
            delta = event.globalPosition().x() - self.x
            if not self.dragging and abs(delta) < 4:
                return True
            self.dragging = True
            self.x += delta
            box = self.targets[obj]
            mod = event.modifiers()
            gain = .1 if mod & Q.Qt.ShiftModifier else 10 if mod & Q.Qt.ControlModifier else 1
            if self.combo:
                self.value = min(box.count()-1, max(0, self.value + delta * gain / 24))
                box.setCurrentIndex(round(self.value))
            else:
                step = box.property("dragStep") or box.singleStep()
                self.value = min(box.maximum(), max(box.minimum(), self.value + delta * gain * step / 4))
                box.setValue(round(self.value) if isinstance(box, W.QSpinBox) else self.value)
            return True
        if kind == Q.QEvent.MouseButtonRelease and event.button() == Q.Qt.LeftButton:
            box = self.targets[obj]
            self.active = None
            if self.dragging:
                self.dragging = False
                self.finished.emit()
            elif self.combo:
                box.showPopup()
            else:
                box.selectAll()
            return True
        return False
