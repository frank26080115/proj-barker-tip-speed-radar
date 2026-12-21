"""Top-down target, slowed playback and coherent-field diagnostics.

Animation is purely a view. Changing its angle, speed, or display exaggeration
never resamples the measurement or mutates the scattering mesh.
"""

from math import cos, degrees, radians, sin, tau
from time import perf_counter

import numpy as np
from PySide6 import QtWidgets as W
from PySide6.QtCore import QPointF, QRectF, QSignalBlocker, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF, QImage
import pyqtgraph as pg

import scattering
from plots import SpectrumStyle
from resets import with_reset


TEAL = "#43dfc2"
BLUE = "#78b4ff"
GOLD = "#ffbc58"
MUTED = "#93abc1"
BACKGROUND = "#0d1622"

MODES = (
    "Radial velocity", "Material", "Incident amplitude", "Reflected magnitude",
    "Reflected phase", "IF contribution", "Visibility",
)


def _color_ramp(*colors):
    """Cache small color tables so the animation only indexes them per segment."""
    anchors = np.array([QColor(c).getRgb()[:3] for c in colors])
    x = np.linspace(0, len(colors) - 1, 257)
    rgb = np.stack([np.interp(x, np.arange(len(colors)), a) for a in anchors.T], axis=1)
    return [QColor(*color) for color in rgb.astype(int).tolist()]


_DIVERGING = _color_ramp("#2981ff", "#e0ecf6", "#ff4358")
_MAGNITUDE = _color_ramp("#435673", "#138b9c", TEAL, "#ffe294")
_PHASE = _color_ramp("#ff5882", "#ffe28a", TEAL, "#5ea6ff", "#a489ff", "#ff5882")
_VISIBILITY = [QColor(c) for c in ("#667b96", "#424449", TEAL)]


def _surface_colors(mode, result, shot):
    """Return per-element color indices plus labels for the drawing key."""
    field = shot.contributions
    magnitude = abs(field)
    if mode == "Visibility":
        indices = np.where(shot.visible, 2, shot.front.astype(int))
        return _VISIBILITY, indices, ("Back", "Blocked", "Visible")
    if mode == "Material":
        return [QColor("#c1d4eb")], np.zeros(len(field), dtype=int), ("Uniform metal",)
    if mode in ("Incident amplitude", "Reflected magnitude"):
        v = shot.incident if mode == "Incident amplitude" else magnitude
        peak = np.max(v)
        idx = v / peak if peak else v
        return _MAGNITUDE, (256 * idx).astype(int), ("0", f"{peak:.3g} rel.")
    if mode == "Reflected phase":
        idx = (np.angle(field) + np.pi) * (256 / tau)
        # A surface element returning no field has no meaningful phase.
        return _PHASE, np.where(magnitude > 0, idx, -1).astype(int), ("−π", "+π")
    if mode == "IF contribution":
        v = (field * np.exp(1j * result.config.receiver.phase)).real
        peak = np.max(abs(v))
        labels = (f"−{peak:.2g}", f"+{peak:.2g}")
    else:
        v = shot.velocity
        peak = result.mesh.radius * abs(result.omega)
        labels = (f"Toward  −{peak:.3g}", f"+{peak:.3g} m/s  Away")
    idx = np.clip(v / peak, -1, 1) if peak else v
    return _DIVERGING, np.rint(128 * (1 + idx)).astype(int), labels


class TargetView(W.QWidget):
    """Slowed turntable. Angle signal in world radians, counterclockwise positive."""

    angleChanged = Signal(float)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.result = None
        self.snapshot = None
        self.angle = 0.0
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        self.mode = W.QComboBox()
        self.mode.addItems(MODES)
        self.period = W.QDoubleSpinBox()
        self.period.setRange(1, 60)
        self.period.setDecimals(1)
        self.period.setSingleStep(.5)
        self.period.setValue(4)
        self.period.setSuffix(" s/turn")
        self.period.setToolTip("Playback only. Physical RPM is unchanged.")
        top = W.QHBoxLayout()
        top.addLayout(with_reset(self.mode), 1)
        top.addLayout(with_reset(self.period))
        layout.addLayout(top)

        self.canvas = _TargetCanvas(self)
        self.full = W.QCheckBox("Full scene")
        self.full.toggled.connect(self.canvas.update)
        self.aim = W.QLabel()
        self.aim.setObjectName("subtle")
        framing = W.QHBoxLayout()
        framing.addLayout(with_reset(self.full))
        framing.addStretch()
        framing.addWidget(self.aim)
        layout.addLayout(framing)
        layout.addWidget(self.canvas, 1)
        self.mode.currentIndexChanged.connect(self.canvas.update)

        self.mesh = W.QCheckBox("Mesh")
        self.normals = W.QCheckBox("Normals")
        self.rays = W.QCheckBox("Rays")
        self.exaggerate = W.QCheckBox("Roughness ×6")
        self.exaggerate.setToolTip("Magnify surface height in the drawing only.")
        toggles = W.QHBoxLayout()
        for box in (self.mesh, self.normals, self.rays, self.exaggerate):
            toggles.addLayout(with_reset(box))
            box.toggled.connect(self.canvas.update)
        layout.addLayout(toggles)

        self.pause = W.QPushButton("Pause")
        self.pause.setCheckable(True)
        self.pause.setToolTip("Pause, then hover over the perimeter to inspect an individual segment.")
        self.pause.toggled.connect(self._pause_changed)
        back, forward = W.QPushButton("−1°"), W.QPushButton("+1°")
        for button, amount in ((back, -1), (forward, 1)):
            button.setAutoRepeat(True)
            button.clicked.connect(lambda _, step=amount: self._seek(degrees(self.angle) + step))
        self.scrub = W.QSlider(Qt.Orientation.Horizontal)
        self.scrub.setRange(0, 3599)
        self.scrub.sliderPressed.connect(lambda: self.pause.setChecked(True))
        self.scrub.valueChanged.connect(lambda value: self._seek(value / 10))
        self.position = W.QDoubleSpinBox()
        self.position.setDecimals(1)
        self.position.setRange(0, 359.9)
        self.position.setSuffix("°")
        self.position.setWrapping(True)
        self.position.setButtonSymbols(W.QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.position.editingFinished.connect(lambda: self._seek(self.position.value()))
        self.position.valueChanged.connect(self._seek)
        self.position.setKeyboardTracking(False)
        controls = W.QHBoxLayout()
        controls.addLayout(with_reset(self.pause, lambda: self.pause.setChecked(False), "Play"))
        for control in (back, self.scrub, forward):
            controls.addWidget(control)
        controls.addLayout(with_reset(self.position, lambda: self._seek(0), "0°"))
        layout.addLayout(controls)

        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._advance)

    def set_result(self, result):
        if self.result is None or self.result.config.initial != result.config.initial:
            self.angle = result.config.initial % tau
        self.result = result
        p = result.config.physical
        along = p.ground_distance*cos(p.pointing) - p.offset*sin(p.pointing)
        miss = abs(p.offset*cos(p.pointing) + p.ground_distance*sin(p.pointing))
        self.aim.setText(f"Axis to shaft {miss*1000:.1f} mm   /   R {result.mesh.radius*1000:.1f} mm"
                         if along > 0 else "Beam facing away")
        self.exaggerate.setEnabled(bool(result.config.physical.roughness))
        self._refresh()
        if not self.timer.isActive() and not self.pause.isChecked():
            self._pause_changed(False)

    def _pause_changed(self, paused):
        self.pause.setText("Play" if paused else "Pause")
        if paused:
            self.timer.stop()
            self.canvas.update()
        elif self.result is not None:
            self.last_tick = perf_counter()
            self.timer.start()

    def _seek(self, value):
        self.pause.setChecked(True)
        self.angle = radians(value) % tau
        self._refresh()

    def _advance(self):
        now = perf_counter()
        dt, self.last_tick = now - self.last_tick, now
        if self.position.hasFocus():
            self.pause.setChecked(True)
            return
        sign = -1 if self.result.omega < 0 else 1
        self.angle = (self.angle + sign * dt * tau / self.period.value()) % tau
        self._refresh()

    def _refresh(self):
        reading = round(degrees(self.angle) * 10) % 3600
        with QSignalBlocker(self.scrub):
            self.scrub.setValue(reading)
        with QSignalBlocker(self.position):
            self.position.setValue(reading / 10)
        if self.result is not None:
            r = self.result
            self.snapshot = scattering.inspect(r.config.physical, r.mesh, self.angle, r.omega)
            self.canvas.update()
            self.angleChanged.emit(self.angle)


def plan_view(p, radius, w, h, full):
    """Keep one scale for the rotor, radar and rays even when cropped."""
    delta = np.array([-p.offset, p.ground_distance])
    lo, hi = np.full(2, -radius), np.full(2, radius)
    if full:
        lo = np.minimum(lo, delta - [p.baseline/2, 0])
        hi = np.maximum(hi, delta + [p.baseline/2, 0])
    pixels = min((w-54)/(hi[0]-lo[0]), (h-52)/(hi[1]-lo[1]))
    origin = np.array([w, h])/2 - pixels*(lo+hi)/2
    return origin, origin + pixels*delta, pixels


class _TargetCanvas(W.QWidget):
    """Top-down plan, optionally cropped around the swept circle."""
    beam_key = None

    def __init__(self, view):
        super().__init__(view)
        self.view = view
        self.setMinimumHeight(188)
        self.setMouseTracking(True)
        self.midpoints = None

    def mouseMoveEvent(self, event):
        # At a paused pose the user can interrogate a particular facet without
        # confusing a display color with an absolute scattering strength.
        if not self.view.pause.isChecked() or self.midpoints is None:
            return
        mouse = np.array([event.position().x(), event.position().y()])
        shot = self.view.snapshot
        if len(self.midpoints) != len(shot.xy):
            return
        d2 = np.sum((self.midpoints - mouse) ** 2, axis=1)
        i = np.argmin(d2)
        if d2[i] > 12**2:
            W.QToolTip.hideText()
            return
        status = "Visible" if shot.visible[i] else "Blocked" if shot.front[i] else "Back face"
        field = shot.contributions[i]
        phase = self.view.result.config.receiver.phase
        text = (f"Segment {i + 1}   ·   {status}\n"
                f"Radial velocity   {shot.velocity[i]:+.3f} m/s\n"
                f"Field   {field.real:+.3g} {field.imag:+.3g}j\n"
                f"Real IF   {(field * np.exp(1j * phase)).real:+.3g} rel.")
        W.QToolTip.showText(event.globalPosition().toPoint(), text, self)

    def paintEvent(self, event):
        painter = QPainter(self)
        try:
            painter.fillRect(self.rect(), QColor(BACKGROUND))
            if self.view.snapshot is not None:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
                self._paint(painter)
        finally:
            painter.end()

    def _paint(self, qp):
        v = self.view
        r, shot = v.result, v.snapshot
        p = r.config.physical
        w, h = self.width(), self.height() - 24
        origin, radar, pixels = plan_view(p, r.mesh.radius, w, h, v.full.isChecked())
        radius = pixels*r.mesh.radius
        scale = np.array([1, -1]) * pixels
        qp.setPen(QColor(MUTED))
        font = qp.font()
        font.setPixelSize(11)
        qp.setFont(font)
        self._antenna(qp, radar, p, pixels, w, h)
        qp.setPen(QPen(QColor("#7087a9"), 1, Qt.PenStyle.DashLine))
        qp.setBrush(Qt.BrushStyle.NoBrush)
        qp.drawEllipse(QPointF(*origin), radius, radius)

        c, s = cos(v.angle), sin(v.angle)
        matrix = np.array([[c, s], [-s, c]])
        verts = r.mesh.vertices
        if v.exaggerate.isChecked() and p.roughness:
            verts = r.mesh.original + 6 * (verts - r.mesh.original)
        if not r.mesh.invariant:
            verts = verts @ matrix
        screen = origin + verts * scale
        if v.pause.isChecked():
            self.midpoints = .5 * (screen + np.roll(screen, -1, axis=0))
        palette, indices, labels = _surface_colors(v.mode.currentText(), r, shot)
        # At fine settings several thousand sub-pixel segments can coincide.
        # Thin just the rendered outline, never the field or diagnostics.
        step = max(1, len(verts) // 1800)
        outline = [QPointF(x, y) for x, y in screen[::step].tolist()]
        qp.setPen(Qt.PenStyle.NoPen)
        qp.setBrush(QColor("#243950"))
        qp.drawPolygon(QPolygonF(outline))
        pens = [QPen(color, 3) for color in palette] + [QPen(QColor("#435673"), 2)]
        for a, b, color in zip(outline, outline[1:] + outline[:1], indices[::step].tolist()):
            qp.setPen(pens[color])
            qp.drawLine(a, b)
        if v.mesh.isChecked():
            qp.setPen(QPen(QColor("#e6f8ff"), 1.6))
            qp.drawPoints(QPolygonF([QPointF(x, y) for x, y in screen.tolist()]))
        if v.normals.isChecked() or v.rays.isChecked():
            for i in range(0, len(verts), max(1, len(verts) // 48)):
                mid = .5 * (screen[i] + screen[(i + 1) % len(screen)])
                if v.rays.isChecked() and shot.visible[i]:
                    qp.setPen(QPen(QColor(67, 223, 194, 80), 1))
                    qp.drawLine(QPointF(*radar), QPointF(*mid))
                if v.normals.isChecked():
                    qp.setPen(QPen(QColor("#a3bfda"), 1))
                    end = mid + shot.normals[i] * np.array([14, -14])
                    qp.drawLine(QPointF(*mid), QPointF(*end))
        qp.setPen(QPen(QColor(BACKGROUND), 1))
        for xy, value in zip(shot.points, shot.point_fields):
            qp.setBrush(QColor(GOLD if abs(value) else MUTED))
            qp.drawEllipse(QPointF(*(origin + xy * scale)), 3.6, 3.6)
        # This tick remains attached to the body even on an invariant smooth disk.
        qp.setPen(QPen(QColor("#dae5f4"), 1.5))
        qp.drawLine(QPointF(*origin), QPointF(*(origin + np.array([c, -s]) * radius * .44)))
        qp.setBrush(QColor(BACKGROUND))
        qp.drawEllipse(QPointF(*origin), 4, 4)
        direction = np.array([-sin(p.pointing), -cos(p.pointing)])
        qp.setPen(QPen(QColor(TEAL), 1.3, Qt.PenStyle.DashLine))
        qp.drawLine(QPointF(*radar), QPointF(*(radar + direction*(np.linalg.norm(radar-origin)+w+h))))
        qp.setPen(QColor("#c5d7eb"))
        qp.drawText(8, 15, f"Radar X {-1000*p.offset:g} mm    /    Aim {degrees(p.pointing):g}°")
        qp.drawText(8, h-7, f"Range {p.distance:g} m    /    Elevation {degrees(p.elevation):g}°")
        self._key(qp, palette, labels)

    def _antenna(self, qp, radar, p, pixels, w, h):
        # Sample the two antenna gains in the rotor plane. Only the target
        # rotates, so the image can be reused between animation frames.
        key = (p, pixels, tuple(radar), w, h)
        if p.beamwidth and key != self.beam_key:
            y, x = np.ogrid[:h, :w]
            dy = (radar[1]-y-.5)/pixels
            c, s = cos(p.pointing), sin(p.pointing)
            ce, se = cos(p.elevation), sin(p.elevation)
            gain = np.ones((h, w))
            for side in (-1, 1):
                dx = (x+.5-radar[0])/pixels + side*p.baseline/2
                forward = -s*dx + c*dy
                lateral = np.hypot(c*dx+s*dy, p.height*ce-forward*se)
                angle = np.arctan2(lateral, forward*ce+p.height*se)
                gain *= np.exp(-2*np.log(2)*(angle/p.beamwidth)**2)
            rgba = np.empty((h, w, 4), dtype=np.uint8)
            rgba[:, :, :3] = (67, 223, 194)
            rgba[:, :, 3] = 100*gain
            self.beam = QImage(rgba.data, w, h, QImage.Format_RGBA8888).copy()
            self.beam_key = key
        if p.beamwidth:
            qp.drawImage(0, 0, self.beam)
        if not (0 <= radar[0] <= w and 0 <= radar[1] <= h):
            return
        center = QPointF(*radar)
        qp.save()
        qp.translate(center)
        qp.rotate(-degrees(p.pointing))
        qp.setPen(QPen(QColor(TEAL), 1.4))
        qp.setBrush(QColor("#123833"))
        qp.drawRoundedRect(QRectF(-15, -5, 30, 10), 2, 2)
        qp.setBrush(QColor(TEAL))
        for x in (-10, 3):
            qp.drawRect(QRectF(x, -2, 7, 4))
        qp.restore()
        qp.setPen(QColor(TEAL))
        shift = 21 if radar[0] + 80 < self.width() else -63
        qp.drawText(QPointF(*(radar + [shift, 4])), "TX / RX")

    def _key(self, qp, palette, labels):
        qp.fillRect(QRectF(0, self.height() - 24, self.width(), 24), QColor(BACKGROUND))
        center, y = self.width() // 2, self.height() - 12
        if len(palette) <= 3:
            for i, (color, label) in enumerate(zip(palette, labels)):
                x = center + (i - len(palette) / 2) * 88
                qp.fillRect(QRectF(x, y - 4, 8, 8), color)
                qp.setPen(QColor("#c5d7eb"))
                qp.drawText(int(x + 13), y + 4, label)
            return
        width = min(128, self.width() // 3)
        for x in range(width):
            qp.fillRect(center - width // 2 + x, y - 3, 1, 6, palette[256 * x // (width - 1)])
        qp.setPen(QColor("#c5d7eb"))
        left = center - width // 2 - qp.fontMetrics().horizontalAdvance(labels[0]) - 8
        qp.drawText(left, y + 4, labels[0])
        qp.drawText(center + width // 2 + 8, y + 4, labels[1])


def angular_spectrum(result):
    """Ideal mixer Fourier series in volts, prior to filtering and sampling.

    Clockwise travel reverses signed harmonic frequencies. Starting angle
    changes only their phases. A DC-blocked FFT should be compared to the
    nonzero harmonics. Drop harmonics outside the ADC band, without folding.
    """
    r = result.config.receiver
    mixer = result.field * (r.gain * np.exp(1j * r.phase))
    n = len(mixer)
    if not result.omega:
        return np.array([]), np.array([])
    if r.iq:
        hz = np.fft.fftfreq(n, d=1 / n) * result.omega / tau
        # The angular Nyquist sample cannot distinguish direction. Match
        # the FFT convention of placing that order at the negative end.
        if n % 2 == 0:
            hz[n // 2] = -abs(hz[n // 2])
        amplitude = abs(np.fft.fft(mixer)) / n
    else:
        hz = np.fft.rfftfreq(n, d=1 / n) * abs(result.omega) / tau
        amplitude = abs(np.fft.rfft(mixer.real)) / n
        amplitude[1:(n + 1) // 2] *= 2
    keep = abs(hz) <= r.rate / 2
    if result.config.dsp.remove_dc:
        keep &= hz != 0
    return hz[keep], amplitude[keep]


class Diagnostics(W.QWidget):
    """Coherent return over a turn and a live cross section at the selected angle."""

    def __init__(self, parent=None):
        super().__init__(parent)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(2, 2, 2, 2)
        controls = W.QHBoxLayout()
        self.ratio = W.QLabel("Coherence  —")
        self.ratio.setToolTip("Magnitude of the coherent sum divided by the sum of magnitudes")
        controls.addWidget(self.ratio)
        controls.addStretch()
        controls.addWidget(W.QLabel("Max phasors"))
        self.grouping = W.QComboBox()
        self.grouping.addItems(["16", "32", "64", "128", "All"])
        self.grouping.setCurrentText("64")
        self.grouping.setToolTip("Combine adjacent contributions along the perimeter before drawing.")
        self.grouping.currentIndexChanged.connect(self._regroup)
        controls.addLayout(with_reset(self.grouping))
        controls.addSpacing(12)
        self.overlay = W.QCheckBox("Ideal mixer harmonics")
        self.overlay.setChecked(True)
        self.overlay.setToolTip("Before receiver filtering and noise. Angular series lines are displayed "
                                "at their original frequencies, without folding or FFT window spreading.")
        controls.addLayout(with_reset(self.overlay))
        self.display = SpectrumStyle(log=False)
        self.display.changed.connect(self.draw_fft)
        controls.addWidget(self.display)
        layout.addLayout(controls)
        self.plots = W.QGridLayout()
        self.plots.setSpacing(4)
        layout.addLayout(self.plots, 1)
        self.pose = None
        self.cursors = []

        components = self._plot(0, "Field · Re / Im", "Angle (°)", "Field")
        self.real = components.plot(pen=pg.mkPen(TEAL, width=1.2))
        self.imag = components.plot(pen=pg.mkPen(GOLD, width=1.2))
        components.setTitle(f'<span style="color:{TEAL}">Real</span>  /  '
                            f'<span style="color:{GOLD}">Imaginary</span>', size="10pt")
        magnitude = self._plot(1, "Magnitude", "Angle (°)", "|E|")
        self.magnitude = magnitude.plot(pen=TEAL)
        power = self._plot(2, "Relative power", "Angle (°)", "|E|²")
        self.power = power.plot(pen=BLUE)
        phase = self._plot(3, "Unwrapped phase", "Angle (°)", "rad")
        self.phase = phase.plot(pen=GOLD)
        for plot in (components, magnitude, power, phase):
            if plot is not components:
                plot.setXLink(components)
            cursor = pg.InfiniteLine(pen=pg.mkPen("#d8e3f1", style=Qt.PenStyle.DotLine))
            plot.addItem(cursor, ignoreBounds=True)
            self.cursors.append(cursor)
        components.setXRange(0, 360, padding=0)

        field = self._plot(4, "Complex field · one turn", "Re", "Im")
        field.setAspectLocked()
        self.trace = field.plot(pen="#5c9ac1")
        self.dot = field.plot(pen=None, symbol="o", symbolPen=None, symbolBrush=GOLD, symbolSize=7)
        sums = self._plot(5, "Phasors · sum in gold", "Re", "Im")
        sums.setAspectLocked()
        self.path = sums.plot(pen=pg.mkPen(TEAL, width=1.2))
        self.nodes = sums.plot(pen=None, symbol="o", symbolSize=3, symbolPen=None, symbolBrush="#c8f9e8")
        self.arrow = sums.plot(pen=pg.mkPen(GOLD, width=2.4))
        self.head = pg.ArrowItem(headLen=12, tipAngle=36, pen=GOLD, brush=GOLD)
        sums.addItem(self.head, ignoreBounds=True)

        counts = self._plot(6, "Visible surfaces", "Radial velocity (m/s)", "Count")
        weights = self._plot(7, "Magnitude weighted", "Radial velocity (m/s)", "Σ |Eᵢ|")
        weights.setXLink(counts)
        self.counts = counts.plot(stepMode="center", fillLevel=0, pen=BLUE, brush=BLUE + "44")
        self.weights = weights.plot(stepMode="center", fillLevel=0, pen=TEAL, brush="#43dfc244")
        self.fft = self._plot(8, "Coherent FFT", "kHz", "V peak")
        self.overlay.toggled.connect(self.draw_fft)
        hint = W.QLabel("Velocity histograms omit phase and cancellation.   •   "
                        "Coherent FFT in teal, ideal mixer series in gold.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {MUTED}")
        layout.addWidget(hint)

    def _plot(self, i, title, x, y):
        plot = pg.PlotWidget()
        plot.setMinimumSize(100, 100)
        plot.setTitle(title, color="#d4e6f9", size="10pt")
        plot.setLabel("bottom", x)
        plot.setLabel("left", y)
        plot.showGrid(x=True, y=True, alpha=.15)
        plot.hideButtons()
        self.plots.addWidget(plot, i // 3, i % 3)
        return plot

    def set_result(self, result):
        self.pose = None
        self.result = result
        self.edges = np.linspace(-max(result.speed, .01), max(result.speed, .01), 49)
        # Include the periodic endpoint before unwrapping to show winding.
        x = np.append(np.degrees(result.angles), 360.)
        z = np.append(result.field, result.field[0])
        self.real.setData(x, z.real)
        self.imag.setData(x, z.imag)
        self.magnitude.setData(x, abs(z))
        self.power.setData(x, abs(z)**2)
        phase = np.unwrap(np.angle(z))
        phase[abs(z) == 0] = np.nan
        self.phase.setData(x, phase)
        self.trace.setData(z.real, z.imag)
        self.ideal = angular_spectrum(result)
        self.draw_fft()

    def draw_fft(self):
        if not hasattr(self, "result"):
            return
        self.fft.clear()
        self.fft.setLabel("left", self.display.label())
        s = self.result.spectrum
        y = self.display.amplitude(s.amplitude)
        peak = y.max()
        self.display.trace(self.fft, s.hz/1000, y, TEAL, -110, width=1)
        if self.overlay.isChecked():
            hz, amplitude = self.ideal
            levels = self.display.amplitude(amplitude)
            peak = max(peak, levels.max(initial=-300))
            self.fft.plot(hz/1000, levels, pen=None, symbol="o", symbolSize=4,
                          symbolPen=None, symbolBrush=GOLD)
        limits = (-110, max(0., peak+3)) if self.display.log.isChecked() else (0., max(1e-15, peak*1.05))
        self.fft.setYRange(*limits, padding=.01)

    def _regroup(self):
        if self.pose is not None:
            self.update_angle(*self.pose)

    def update_angle(self, angle, snapshot):
        if snapshot is None or not hasattr(self, "edges"):
            return
        self.pose = angle, snapshot
        for cursor in self.cursors:
            cursor.setValue(degrees(angle))
        v = snapshot.velocity[snapshot.visible]
        weights = abs(snapshot.contributions[snapshot.visible])
        self.counts.setData(self.edges, np.histogram(v, self.edges)[0])
        self.weights.setData(self.edges, np.histogram(v, self.edges, weights=weights)[0])

        # Zero back-face terms can be omitted without changing the sum.
        terms = np.concatenate((snapshot.contributions, snapshot.point_fields))
        terms = terms[terms != 0]
        total = terms.sum()
        self.dot.setData([total.real], [total.imag])
        ratio = f"{abs(total) / abs(terms).sum():.4f}" if terms.size else "—"
        self.ratio.setText(f"Coherence   {ratio}")
        group = self.grouping.currentText()
        if group != "All" and terms.size > int(group):
            first = np.linspace(0, len(terms), int(group), endpoint=False, dtype=int)
            terms = np.add.reduceat(terms, first)
        z = np.r_[0j, np.cumsum(terms)]
        self.path.setData(z.real, z.imag)
        if len(z) <= 256:
            self.nodes.setData(z.real, z.imag)
        else:
            self.nodes.clear()
        self.arrow.setData([0., total.real], [0., total.imag])
        self.head.setVisible(bool(total))
        self.head.setPos(total.real, total.imag)
        # ArrowItem's zero is leftwards, in screen coordinates (+Y down).
        self.head.setStyle(angle=180 - degrees(np.angle(total)))
