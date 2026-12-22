"""Explore short-time FFTs locked to an observed repetition frequency."""
import numpy as np
from PySide6 import QtCore as Q, QtWidgets as W
import pyqtgraph as pg

import dsp
from plots import row, combo, plot, image_scale, set_image, SpectrumStyle, TEAL, BLUE, AMBER
from simulation import axis_scale


class WindowView(W.QWidget):
    changed = Q.Signal()

    def __init__(self, default_periods=1):
        super().__init__()
        self.data = self.result = None
        self.retain = default_periods == 2
        layout = W.QVBoxLayout(self)
        self.manual = W.QDoubleSpinBox()
        self.manual.setDecimals(3)
        self.manual.setRange(0, 250000)
        self.manual.setSuffix(" Hz")
        self.manual.setSpecialValueText("Auto")
        self.manual.setKeyboardTracking(False)
        self.manual.setToolTip("Zero uses the measured harmonic spacing")
        self.periods = combo(["0.25", "0.5", "1", "2", "4", "8"], str(default_periods))
        self.pad = combo(["1", "2", "4", "8", "16"], "8")
        self.subtract = W.QCheckBox("Subtract fundamental")
        self.subtract.setChecked(True)
        self.units = combo(["mph", "Hz", "kHz", "km/h", "m/s"])
        layout.addLayout(row(W.QLabel("Spacing"), self.manual, W.QLabel("Periods"),
                             self.periods, W.QLabel("Pad ×"), self.pad, self.subtract, None, self.units))
        self.info = W.QLabel()
        self.info.setWordWrap(True)
        layout.addWidget(self.info)
        self.fft = plot("Three consecutive spectra", "mph", "dB re 1 V peak")
        self.traces = []
        for color in (TEAL, AMBER, BLUE):
            trace = W.QCheckBox()
            trace.setChecked(True)
            trace.setStyleSheet(f"color: {color}")
            trace.toggled.connect(self.draw_three)
            self.traces.append(trace)
        self.display = SpectrumStyle()
        self.display.changed.connect(self.draw_levels)
        layout.addLayout(row(*self.traces, None, self.display))
        layout.addWidget(self.fft, 5)
        self.first = W.QSpinBox()
        self.first.setRange(1, 1)
        self.slider = W.QSlider(Q.Qt.Horizontal)
        self.slider.setRange(1, 1)
        layout.addLayout(row(W.QLabel("First window"), self.first, self.slider))
        self.wave = plot("Window positions on IF", "ADC sample", "V")
        layout.addWidget(self.wave, 2)
        self.map = plot("All complete windows   /   click a row to inspect", "mph", "Window #")
        self.image, self.scale = image_scale(self.map, "dBV")
        self.band = pg.LinearRegionItem(orientation="horizontal", movable=False,
                                        brush="#ffffff22", pen="#ffffff88")
        self.map.addItem(self.band, ignoreBounds=True)
        layout.addWidget(self.map, 3)
        self.slider.valueChanged.connect(self.first.setValue)
        self.first.valueChanged.connect(self.slider.setValue)
        self.first.valueChanged.connect(self.draw_three)
        for signal in (self.manual.valueChanged, self.periods.currentIndexChanged,
                       self.pad.currentIndexChanged, self.subtract.toggled):
            signal.connect(lambda _: self.changed.emit())
        self.units.currentTextChanged.connect(self.draw)
        self.map.scene().sigMouseClicked.connect(self.pick)

    def pick(self, event):
        if event.button() == Q.Qt.LeftButton and self.map.getViewBox().sceneBoundingRect().contains(event.scenePos()):
            y = self.map.getViewBox().mapSceneToView(event.scenePos()).y()
            self.first.setValue(round(y))

    def snapshot(self):
        return dsp.PassageSettings(float(self.periods.currentText()), int(self.pad.currentText()),
                                   self.subtract.isChecked(), self.manual.value())

    def task(self, result):
        """Snapshot widget values before dispatching the numerical work."""
        settings, retain = self.snapshot(), self.retain
        cached = self.data if self.result is result else None
        if cached is not None and cached.settings == settings:
            return lambda: cached

        def run():
            try:
                return dsp.passage_capture(result, settings, retain=retain)
            except ValueError as error:
                return str(error)
        return run

    def set_result(self, result, data):
        self.result = result
        if isinstance(data, str):
            self.info.setText(data)
            self.data = self.levels = None
            for trace in self.traces:
                trace.hide()
            self.image.clear()
            self.band.hide()
            self.wave.clear()
            self.fft.clear()
            return
        self.remember(result, data)
        source = "Manual" if self.manual.value() else "Measured"
        self.info.setText(f"{source} {data.spacing:.3f} Hz    ·    {len(data.starts)} windows × {data.size} samples"
                          f"    ·    {1000/data.spectrum.spacing:.3f} ms    ·    ⅓ hop    ·    "
                          f"{dsp.WINDOW_NAMES[result.config.dsp.window]}    ·    Native bin {data.spectrum.spacing:.1f} Hz")
        self.draw()

    def remember(self, result, data):
        """Share the computed capture and navigation bounds without drawing a hidden tab."""
        self.result = result
        self.data = None
        last = len(data.starts)-2
        self.first.setRange(1, last)
        self.slider.setRange(1, last)
        self.data = data

    def draw(self):
        d = self.data
        if d is None:
            return
        units = self.units.currentText()
        self.x = d.spectrum.hz * axis_scale(self.result.config.physical, units)
        p = self.result.config.physical
        self.tip = 2*self.result.speed/p.wavelength * axis_scale(p, units)
        self.radial = self.result.tip_hz * axis_scale(p, units)
        for chart in (self.fft, self.map):
            chart.setLabel("bottom", units)
            chart.setXRange(self.x[0], self.x[-1], padding=.01)
        self.map.setYRange(.5, len(d.starts)+.5, padding=0)
        self.band.show()
        self.draw_levels()

    def draw_levels(self):
        d = self.data
        if d is None:
            return
        log = self.display.log.isChecked()
        self.levels = d.db if log else d.spectrum.frames
        peak = float(self.levels.max())
        self.limits = (-110, max(0., peak+2)) if log else (0., max(1e-15, peak*1.05))
        self.fft.setLabel("left", self.display.label())
        self.scale.getAxis("left").setLabel("dBV" if log else "Peak V")
        set_image(self.image, self.scale, self.levels, self.x, np.arange(1, len(d.starts)+1), self.limits)
        self.draw_three()

    def draw_three(self):
        d = self.data
        if d is None:
            return
        i = self.first.value()-1
        self.fft.clear()
        self.wave.clear()
        lo, hi = d.starts[i], d.starts[i+2]+d.size
        x = np.arange(lo, hi)
        values = d.samples[lo:hi]
        self.wave.plot(x, values.real, pen="#c9d6e3")
        if np.iscomplexobj(values):
            self.wave.plot(x, values.imag, pen="#b78fe4")
        self.wave.setXRange(lo, hi, padding=.01)
        self.wave.enableAutoRange(axis="y")
        self.band.setRegion((i+.5, i+3.5))
        # Overlay truth after the analysis. Neither the choice of windows
        # nor the sinusoid subtraction uses the simulated target speed.
        units = self.units.currentText()
        title = f"Three consecutive spectra   /   Pink tip {self.tip:.2f} {units}"
        separate = not np.isclose(self.radial, self.tip)
        if separate:
            title += f"   /   White max radial {self.radial:.2f} {units}"
        self.fft.setTitle(title)
        for sign in ((-1, 1) if d.spectrum.iq else (1,)):
            if separate:
                self.fft.addItem(pg.InfiniteLine(pos=sign*self.radial, pen=pg.mkPen("#ffffff", style=Q.Qt.DotLine)),
                                 ignoreBounds=True)
            self.fft.addItem(pg.InfiniteLine(pos=sign*self.tip, pen=pg.mkPen("#ff7f9e", style=Q.Qt.DashLine)),
                             ignoreBounds=True)
        for j, color in enumerate((TEAL, AMBER, BLUE)):
            start = d.starts[i+j]
            trace = self.traces[j]
            trace.show()
            trace.setText(f"#{i+j+1}   {start}–{start+d.size-1} samples")
            if not trace.isChecked():
                continue
            self.display.trace(self.fft, self.x, self.levels[i+j], color, self.limits[0], overlay=True)
            self.wave.addItem(pg.LinearRegionItem((start, start+d.size), movable=False,
                                                   brush=color+"14", pen=color))
        self.fft.setYRange(*self.limits, padding=0)
