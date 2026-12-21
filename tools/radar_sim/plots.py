"""Spectrum overlays, sampled signals and calibrated image axes."""
from dataclasses import replace
from itertools import cycle
import math
import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore as Q, QtWidgets as W

from config import MPH
from resets import ResetButton, with_reset
from simulation import axis_scale, radial_limit
import dsp
import harmonics

TEAL = "#43dfc2"
AMBER = "#ffbc58"
BLUE = "#78b4ff"
PINK = "#ff7f9e"
LILAC = "#c6a2ff"
COLORS = [AMBER, BLUE, LILAC, PINK, "#cbdb69"]
REFS = ["#e89153", "#99cdff", "#d598ef", "#ff86c6", "#d3d176", "#99a7be"]
VERTICAL = {"Amplitude": ("Peak V", "dB re 1 V peak"),
            "Power": ("Tone V²", "dB re 1 V²"),
            "Full scale": ("Fraction of full scale", "dBFS"),
            "PSD": ("V²/Hz", "dB re 1 V²/Hz"),
            "Peak relative": ("Fraction of peak", "dB re peak")}


def row(*items):
    layout = W.QHBoxLayout()
    layout.setSpacing(6)
    for item in items:
        if item is None:
            layout.addStretch()
        elif isinstance(item, W.QLayout):
            layout.addLayout(item)
        elif isinstance(item, (W.QAbstractSpinBox, W.QComboBox, W.QCheckBox)):
            layout.addLayout(with_reset(item))
        else:
            layout.addWidget(item)
    return layout


def combo(items, current=None):
    widget = W.QComboBox()
    widget.addItems(items)
    if current:
        widget.setCurrentText(current)
    return widget


class SpectrumStyle(W.QWidget):
    """Local display choices. Leave FFT bins, detection and capture settings alone."""
    changed = Q.Signal()

    def __init__(self, log=True, heatmap=False):
        super().__init__()
        layout = W.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.linear, self.log = self._pair(layout, "Linear", "Log", log)
        self.log.setToolTip("Logarithmic levels in dB. Frequency stays linear.")
        if not heatmap:
            layout.addSpacing(6)
            self.curve, self.bars = self._pair(layout, "Curve", "Bars", False)

    def _pair(self, layout, first, second, select_second):
        group = W.QButtonGroup(self)
        buttons = [W.QPushButton(first), W.QPushButton(second)]
        for button in buttons:
            button.setCheckable(True)
            button.setMinimumWidth(46)
            group.addButton(button)
            layout.addWidget(button)
        default = buttons[int(select_second)]
        default.setChecked(True)
        layout.addWidget(ResetButton(default, lambda: default.setChecked(True), default.text()))
        buttons[1].toggled.connect(lambda _: self.changed.emit())
        return buttons

    def amplitude(self, values):
        return dsp.decibels(values) if self.log.isChecked() else values

    def label(self, quantity="Amplitude"):
        return VERTICAL[quantity][self.log.isChecked()]

    def trace(self, chart, x, y, color, floor, *, overlay=False, width=1.5):
        if not self.bars.isChecked():
            return chart.plot(x, y, pen=pg.mkPen(color, width=width))
        # Each trace can have its own bin spacing. Keep bars centered even
        # for signed I/Q data, and never hang negative dB bars down from 0.
        base = floor if self.log.isChecked() else 0.
        item = pg.BarGraphItem(x=x, width=.82*abs(x[1]-x[0]), y0=base,
                               y1=np.maximum(y, base), pen=color+("50" if overlay else "99"),
                               brush=color+("55" if overlay else "cc"))
        chart.addItem(item)
        return item


def plot(title, x, y):
    widget = pg.PlotWidget()
    widget.setTitle(title, color="#ddeaf8", size="10pt")
    widget.setLabel("left", y)
    widget.setLabel("bottom", x)
    widget.showGrid(x=True, y=True, alpha=.16)
    widget.hideButtons()
    for side in ("left", "bottom"):
        widget.getAxis(side).enableAutoSIPrefix(False)
    return widget


def image_scale(widget, label):
    img = pg.ImageItem(axisOrder="row-major")
    widget.addItem(img)
    cmap = pg.ColorMap([0., .22, .5, .73, 1.],
                       ["#091220", "#27385e", "#166f9c", "#37cfbc", "#ffe188"])
    scale = pg.ColorBarItem(values=(-110, -10), colorMap=cmap, width=11,
                            interactive=False, label=label)
    scale.setImageItem(img, insert_in=widget.getPlotItem())
    return img, scale


def set_image(image, scale, data, x, y, levels, dy=1):
    """Center each pixel on its bin/observation, including the endpoints."""
    dx = x[1] - x[0]
    dy = y[1] - y[0] if len(y) > 1 else dy
    scale.setLevels(levels)
    image.setImage(data, autoLevels=False, levels=levels)
    image.setRect(Q.QRectF(x[0] - dx/2, y[0] - dy/2, dx*len(x), dy*len(y)))


class Signals(W.QWidget):
    def __init__(self):
        super().__init__()
        self.result = None
        self.references = []
        self.colors = cycle(REFS)
        self.last_axes = None
        self.units = combo(["mph", "km/h", "m/s", "Hz", "kHz"])
        self.mode = combo(list(VERTICAL))
        self.display = SpectrumStyle()
        self.display.changed.connect(self.draw)
        self.harmonics = W.QCheckBox("Measured comb")
        self.expected = W.QCheckBox("Expected")
        self.expected.setToolTip("Grid from simulation RPM and target symmetry")
        self.limit = W.QDoubleSpinBox()
        self.limit.setRange(0, 5000)
        self.limit.setValue(250)
        self.limit.setDecimals(1)
        self.limit.setSuffix(" mph")
        self.limit.setToolTip("Inspection threshold only. Does not change detection.")
        self.freeze = W.QPushButton("Freeze FFT")
        self.clear = W.QPushButton("Clear refs")
        self.clear.setEnabled(False)
        self.freeze.clicked.connect(self._freeze)
        self.clear.clicked.connect(self._clear)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 6, 0, 0)
        layout.addLayout(row(self.units, self.mode, self.display, None, self.harmonics, self.expected,
                             W.QLabel("Limit"), self.limit))
        self.fft = plot("Coherent spectrum   /   first observation", "mph", "dB")
        self.key = W.QLabel()
        self.key.setWordWrap(True)
        legend = row(self.key, self.freeze, self.clear)
        legend.setStretch(0, 1)
        layout.addLayout(legend)
        layout.addWidget(self.fft, 6)
        self.reference_key = W.QLabel()
        self.reference_key.setWordWrap(True)
        self.reference_key.hide()
        layout.addWidget(self.reference_key)
        self.wave = plot("IF waveform", "Time · ms", "V")
        self.wave.setDownsampling(auto=True, mode="peak")
        self.time_zoom = combo(["Two turns", "Full capture", "FFT window"])
        self.time_zoom.currentTextChanged.connect(self._time_range)
        self.cursor = pg.InfiniteLine(pen=pg.mkPen(AMBER, width=1.5))
        self.sample = pg.ScatterPlotItem(size=7, brush=AMBER, pen=None)
        self.spec = plot("Spectrogram", "mph", "Time · ms")
        self.img, self.scale = image_scale(self.spec, "dBV")
        self.floor = W.QSpinBox()
        self.floor.setRange(-300, -5)
        self.floor.setValue(-110)
        self.floor.setSuffix(" dB")
        self.floor.setToolTip("Display floor only. Changes neither detection nor waveform.")
        lower = W.QHBoxLayout()
        lower.addWidget(self.wave, 1)
        lower.addWidget(self.spec, 1)
        layout.addLayout(lower, 4)
        layout.addLayout(row(W.QLabel("IF span"), self.time_zoom, None,
                             W.QLabel("Display floor"), self.floor))
        for editor in (self.units, self.mode):
            editor.currentTextChanged.connect(self.draw)
        self.limit.valueChanged.connect(self.draw)
        self.floor.valueChanged.connect(self.draw)
        self.harmonics.toggled.connect(self.draw)
        self.expected.toggled.connect(self.draw)

    def set_result(self, result):
        self.result = result
        w = result.wave
        self.wave.clear()
        self.wave.setTitle("I (teal)  /  Q (blue)" if result.config.receiver.iq else "Real IF waveform")
        self.wave.plot(w.time*1000, w.samples.real, pen=TEAL)
        if result.config.receiver.iq:
            self.wave.plot(w.time*1000, w.samples.imag, pen=BLUE)
        self.wave.addItem(self.cursor, ignoreBounds=True)
        self.wave.addItem(self.sample, ignoreBounds=True)
        self.wave.enableAutoRange(axis="y")
        self._time_range()
        self.draw()

    def _time_range(self):
        if self.result is None:
            return
        r = self.result
        ms = r.wave.time[-1]*1000
        options = (min(ms, 2000/r.rotation) if r.rotation else ms, ms, 1000/r.spectrum.spacing)
        self.wave.setXRange(0, options[self.time_zoom.currentIndex()], padding=.01)

    def set_angle(self, angle):
        if self.result is None:
            return
        t = self.result.time_at_angle(angle)
        self.cursor.setVisible(t is not None)
        self.sample.setVisible(t is not None)
        if t is not None:
            wave = self.result.wave
            self.cursor.setValue(1000*t)
            i = min(round(t / wave.time[1]), len(wave.time)-1)
            self.sample.setData([1000*wave.time[i]], [wave.samples[i].real])

    def _freeze(self):
        if not self.result:
            return
        r = self.result
        # Store just the first frame, not the full spectrogram and mesh.
        spec = replace(r.spectrum, frames=r.spectrum.frames[:1].copy(), times=r.spectrum.times[:1])
        self.references.append((r.config, spec, next(self.colors)))
        self.clear.setEnabled(True)
        self.freeze.setEnabled(len(self.references) < len(REFS))
        self.draw()

    def _clear(self):
        self.references.clear()
        self.freeze.setEnabled(True)
        self.clear.setEnabled(False)
        self.draw()

    def draw(self):
        if not self.result:
            return
        r = self.result
        units, mode = self.units.currentText(), self.mode.currentText()
        log = self.display.log.isChecked()
        self.floor.setEnabled(log)
        scale = axis_scale(r.config.physical, units)
        x = r.spectrum.hz * scale
        floor = self.floor.value()
        self.fft.clear()
        self.fft.setLabel("bottom", "Equivalent radial speed · " + units if units in ("mph", "km/h", "m/s") else units)
        self.fft.setLabel("left", self.display.label(mode))
        spacing = r.estimates[harmonics.METHOD].hz
        if self.expected.isChecked() and r.spacing > 0:
            count = int(r.nyquist / r.spacing)
            stride = max(1, math.ceil(count / 150))
            for i in range(stride, count+1, stride):
                for sign in ((-1, 1) if r.spectrum.iq else (1,)):
                    self.fft.addLine(x=sign*i*r.spacing*scale, pen="#674b38")
        self.harmonics.setToolTip("No measured spacing" if spacing is None else f"Measured spacing {spacing:.2f} Hz")
        if self.harmonics.isChecked() and spacing:
            count = int(r.nyquist / spacing)
            stride = max(1, math.ceil(count / 150))
            for i in range(stride, count + 1, stride):
                for sign in ((-1, 1) if r.spectrum.iq else (1,)):
                    self.fft.addLine(x=sign * i * spacing * scale, pen="#446687")
            self.harmonics.setToolTip(f"Grid step = {stride} × {spacing:.3f} Hz (measured)")
        labels, peaks = [], []
        for i, (config, s, color) in enumerate(self.references, 1):
            y = dsp.display_frame(s, mode, config.receiver.full_scale, log)
            self.display.trace(self.fft, s.hz * axis_scale(config.physical, units), y,
                               color, floor, overlay=True, width=1)
            peaks.append(y.max())
            labels.append(f'<span style="color:{color}">● Ref {i} · {100*config.physical.tooth:g}% · {config.dsp.window}</span>')
        self.reference_key.setText(" &nbsp; ".join(labels))
        self.reference_key.setVisible(bool(labels))
        y = dsp.display_frame(r.spectrum, mode, r.config.receiver.full_scale, log)
        peaks.append(y.max())
        self.display.trace(self.fft, x, y, TEAL, floor, overlay=bool(self.references))
        # The tangential and radial ceilings often coincide. A dashed stroke
        # on a wider solid line keeps both visible when they overlap.
        to_hz = 1 / axis_scale(r.config.physical, "m/s")
        markers = [("Tip", r.speed * to_hz), ("Max radial", radial_limit(r) * to_hz),
                   ("Strongest", r.estimates["Strongest bin"].signed_hz),
                   ("Cluster edge", r.estimates["Cluster edge"].signed_hz),
                   ("Limit", self.limit.value() * MPH * to_hz)]
        key = []
        for i, ((name, hz), color) in enumerate(zip(markers, COLORS)):
            label = f"{hz * scale:.1f}" if hz is not None else "—"
            key.append(f'<span style="color:{color}">● {name} {label}</span>')
            if hz is not None:
                pen = pg.mkPen(color, width=3 if i == 0 else 1.6)
                if i in (1, 4):
                    pen.setDashPattern([5, 5] if i == 1 else [1, 3])
                self.fft.addItem(pg.InfiniteLine(pos=hz*scale, pen=pen), ignoreBounds=True)
        self.key.setText(" &nbsp; ".join(key))
        axes = (units, x[0], x[-1])
        if axes != self.last_axes:
            self.fft.setXRange(x[0], x[-1], padding=.01)
            self.spec.setXRange(x[0], x[-1], padding=.01)
            self.last_axes = axes
        if log:
            self.fft.setYRange(floor, max(2., max(peaks) + 3), padding=0)
        else:
            self.fft.setYRange(0., max(1e-22, max(peaks)*1.05), padding=0)
        self.spec.setLabel("bottom", units)
        data = self.display.amplitude(r.spectrum.frames)
        self.scale.getAxis("left").setLabel("dBV" if log else "Peak V")
        levels = (floor, 0) if log else (0., max(1e-15, data.max()))
        set_image(self.img, self.scale, data, x, r.spectrum.times*1000, levels,
                  1000/r.spectrum.spacing)
        self.spec.enableAutoRange(axis="y")


class Harmonics(W.QWidget):
    """The operator supplies the two quantities a comb cannot identify."""
    def __init__(self):
        super().__init__()
        self.result = None
        self.display = SpectrumStyle()
        self.display.changed.connect(self.draw_orders)
        layout = W.QVBoxLayout(self)
        self.repeats = combo(["1", "2", "4"], "2")
        self.diameter = W.QDoubleSpinBox()
        self.diameter.setRange(1, 1000)
        self.diameter.setValue(150)
        self.diameter.setSuffix(" mm")
        self.diameter.setKeyboardTracking(False)
        layout.addLayout(row(W.QLabel("Assumed passes / turn"), self.repeats,
                             W.QLabel("Measured diameter"), self.diameter, None, self.display))
        self.readout = W.QLabel()
        self.readout.setObjectName("accent")
        self.comparison = W.QLabel()
        self.comparison.setWordWrap(True)
        layout.addWidget(self.readout)
        layout.addWidget(self.comparison)
        self.lag = plot("Peak train autocorrelation", "Frequency separation · Hz", "Correlation")
        self.orders = plot("Measured harmonic orders", "Frequency / measured spacing", "dB re 1 V peak")
        layout.addWidget(self.lag, 2)
        layout.addWidget(self.orders, 3)
        self.note = W.QLabel("The spacing fit sees only the ADC spectrum. Passes and diameter are independent "
                             "of the target controls. Assuming twice the actual repeat count halves the indicated RPM and speed.")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

    def set_result(self, r):
        self.result = r
        e = r.estimates[harmonics.METHOD]
        d = r.config.detection
        self.lag.clear()
        self.orders.clear()
        self.lag.plot(e.lags, e.correlation, pen=TEAL)
        self.lag.setYRange(0, 1, padding=.02)
        self.comparison.setText(f"Simulation truth   ·   {r.rotation*60:,.1f} RPM   ·   {r.speed/MPH:.2f} mph"
                                f"   ·   Expected spacing from symmetry {r.spacing:.2f} Hz")
        if e.hz is None:
            self.readout.setText(e.status + "   ·   No spacing fit")
            self.lag.setXRange(0, r.nyquist)
            self.orders.setTitle("No resolved harmonic series")
            return
        self.readout.setText(f"{e.hz:.3f} Hz   /   {60*e.hz/d.repeats:,.1f} RPM   /   "
                             f"{e.speed(d)/MPH:.2f} mph   ·   {e.status}")
        self.lag.addLine(x=e.hz, pen=pg.mkPen(AMBER, width=2))
        self.lag.setXRange(0, min(r.nyquist, 10*e.hz), padding=.01)
        self.draw_orders()
        self.orders.setXRange(0, min(e.lags[-1], max(e.lines)+e.hz)/e.hz, padding=.01)

    def draw_orders(self):
        self.orders.setLabel("left", self.display.label())
        r = self.result
        if r is None:
            return
        e = r.estimates[harmonics.METHOD]
        if e.hz is None:
            return
        self.orders.clear()
        self.orders.setTitle(f"{e.matches} / {len(e.lines)} peaks on the comb   ·   Detected peaks in gold")
        a = harmonics.folded(r.spectrum, r.spectrum.amplitude)
        order = e.lags/e.hz
        y = self.display.amplitude(a)
        limits = (y.max()-90, y.max()+4) if self.display.log.isChecked() else (0, y.max()*1.05)
        for i in range(1, min(151, int(order[-1])+1)):
            self.orders.addLine(x=i, pen="#344861")
        self.display.trace(self.orders, order, y, TEAL, limits[0], width=1)
        self.orders.plot(e.lines/e.hz, np.interp(e.lines, e.lags, y), pen=None,
                         symbol="o", symbolBrush=AMBER, symbolSize=5, symbolPen=None)
        self.orders.setYRange(*limits, padding=0)


class Heatmap(W.QWidget):
    def __init__(self):
        super().__init__()
        self.sweep = None
        layout = W.QVBoxLayout(self)
        self.step = combo(["1", "2", "5", "10", "20", "25", "50"])
        self.start = W.QPushButton("Run sweep")
        self.start.setObjectName("primary")
        self.relative = W.QCheckBox("Normalize each row")
        self.display = SpectrumStyle(heatmap=True)
        self.display.changed.connect(self.draw)
        self.floor = W.QSpinBox()
        self.floor.setRange(-300, -1)
        self.floor.setValue(-110)
        self.floor.setSuffix(" dB")
        self.save = W.QPushButton("Export data")
        self.save.setEnabled(False)
        layout.addLayout(row(W.QLabel("Step · %"), self.step, self.start, None, self.display, self.relative,
                             W.QLabel("Floor"), self.floor, self.save))
        self.progress = W.QProgressBar()
        layout.addWidget(self.progress)
        self.plot = plot("Run a sweep to compare all tooth fractions", "Equivalent radial speed · mph", "Tooth fraction · %")
        self.img, self.scale = image_scale(self.plot, "dB")
        self.truth = self.plot.plot(pen=pg.mkPen(AMBER, width=2))
        self.est = self.plot.plot(pen=None, symbol="o", symbolSize=4, symbolBrush=PINK, symbolPen=None)
        layout.addWidget(self.plot, 1)
        self.message = W.QLabel("Uses the current settings and selected estimator at the start of the sweep.")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        self.relative.toggled.connect(self.draw)
        self.floor.valueChanged.connect(self.draw)

    def set_result(self, result):
        self.sweep = result
        self.save.setEnabled(True)
        self.progress.setValue(100)
        self.draw()
        self.plot.autoRange(padding=.02)

    def draw(self):
        s = self.sweep
        log = self.display.log.isChecked()
        self.floor.setEnabled(log)
        if not s:
            return
        data = s.db
        title = "Magnitude · dB re 1 V peak"
        if self.relative.isChecked():
            # Leave genuinely empty rows dark instead of promoting roundoff.
            peak = data.max(axis=1, keepdims=True)
            data = np.where(peak > -240, data - peak, -300)
            title = "Relative magnitude · dB re row peak"
        if log:
            levels = (self.floor.value(), max(0., float(data.max())))
            label = "dB"
        else:
            data = np.where(data <= -300, 0., 10**(data/20))
            levels = (0., max(1e-15, float(data.max())))
            label = "Fraction of peak" if self.relative.isChecked() else "Peak V"
            title = "Magnitude · " + label
        self.scale.getAxis("left").setLabel(label)
        tooth = np.array([r["tooth_pct"] for r in s.rows])
        set_image(self.img, self.scale, data, s.mph, tooth, levels)
        self.truth.setData([r["true_mph"] for r in s.rows], tooth)
        valid = [r for r in s.rows if r["valid"]]
        self.est.setData([r["estimated_mph"] for r in valid], [r["tooth_pct"] for r in valid])
        self.plot.setTitle(f"{title}   /   Gold: true tip   /   Pink: {s.method}")
        c = s.config
        self.message.setText(f"Gold: true tip   ·   Pink: {s.method} ({len(valid)} / {len(s.rows)} valid)   ·   "
                             f"Ø {1000*c.physical.diameter:g} mm   ·   {c.receiver.rate:g} Hz   ·   "
                             f"{c.dsp.size} samples   ·   {c.dsp.window}   ·   {c.angular} angles")
