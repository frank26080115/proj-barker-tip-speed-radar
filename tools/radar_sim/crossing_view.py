"""Compare local frequency estimates on a shared time axis."""
import numpy as np
from PySide6 import QtCore as Q, QtWidgets as W
import pyqtgraph as pg

import crossings
import dual_rate
import harmonics
from plots import plot, row, combo, TEAL, AMBER, PINK, BLUE, LILAC
from config import MPH
from resets import with_reset
from simulation import tip_radial_speed


METHODS = dual_rate.METHODS
COLORS = (BLUE, LILAC, "#f8a16f", TEAL)


def percentage(value, tooltip):
    widget = W.QSpinBox()
    widget.setRange(0, 100)
    widget.setSuffix("%")
    widget.setValue(value)
    widget.setToolTip(tooltip)
    return widget


def reference_curves(result, d, burst=None):
    """Simulator-only comparisons. No reference enters a frequency estimate."""
    a, b = d.start, d.start + len(d.samples)
    wave = burst.wave if burst else result.wave
    times = wave.time[a:b] + (burst.start_time if burst else 0.)
    field = wave.field[a:b]
    field_hz = crossings.phase_rate(field, 1/(times[1]-times[0]))
    field_mph = abs(field_hz) * result.config.physical.wavelength / (2*MPH)
    return field_mph, abs(field), abs(tip_radial_speed(result, times))/MPH


def frequency_box():
    box = W.QDoubleSpinBox()
    box.setRange(0, 250000)
    box.setDecimals(2)
    box.setKeyboardTracking(False)
    box.setSuffix(" Hz")
    box.setSpecialValueText("Auto")
    box.setMinimumWidth(112)
    box.setProperty("dragStep", 25)
    return box


class CrossingView(W.QWidget):
    changed = Q.Signal()

    def __init__(self, dual=False):
        super().__init__()
        self.dual = dual
        self.burst = None
        self.data = None
        layout = W.QVBoxLayout(self)
        self.spacing = frequency_box()
        self.cutoff = frequency_box()
        self.spacing.setToolTip("Auto uses measured harmonic spacing. Set zero to restore Auto.")
        self.cutoff.setToolTip("Auto uses twice the passage frequency. Set zero to restore Auto.")
        self.order = combo(["1","2","3","4","6","8"], "2")
        self.length = combo(["5", "7", "9", "11", "15", "21", "31"], "9")
        self.gap = None
        label = "Spacing"
        if dual:
            # A 113-sample fit spans about the same time at 500 kS/s as
            # the original nine-sample fit at 40 kS/s.
            self.length.addItems(["51", "75", "113", "151", "201", "251"])
            self.length.setCurrentText("113")
            label = "Switch delay"
            self.gap = W.QDoubleSpinBox()
            self.gap.setSuffix(" ms")
            self.gap.setRange(0, 5000)
            self.gap.setToolTip("Dead time between the last slow record and the fast capture")
            self.panel = OperatorPanel()
            self.panel.method.currentIndexChanged.connect(self.draw_estimates)
        self.length.setToolTip("Samples centered on the nearest ADC sample to each crossing")
        timing = self.gap if dual else self.spacing
        layout.addLayout(row(W.QLabel(label), timing, W.QLabel("LPF cutoff"),
                             self.cutoff, W.QLabel("Order per pass"), self.order,
                             None, W.QLabel("Fit samples"), self.length))
        self.title = W.QLabel()
        self.title.setObjectName("accent")
        self.info = W.QLabel()
        self.info.setWordWrap(True)
        layout.addWidget(self.title)
        layout.addWidget(self.info)
        self.wave = plot("IF in teal   /   Zero-phase baseline in gold", "", "V")
        self.residual = plot("IF minus baseline   /   Shortest gap in pink", "", "V")
        self.speeds = plot("Equivalent speeds   /   Dashed gold is true tip speed",
                           "Time from excerpt start · ms", "mph")
        self.residual.setXLink(self.wave)
        self.speeds.setXLink(self.wave)
        layout.addWidget(self.wave, 3)
        layout.addWidget(self.residual, 2)
        self.traces = []
        for name, color in zip(METHODS, COLORS):
            toggle = W.QCheckBox(name)
            toggle.setChecked(True)
            toggle.setStyleSheet(f"color: {color}; font-weight: 600")
            toggle.toggled.connect(self.draw_estimates)
            self.traces.append(toggle)
        layout.addLayout(row(*self.traces))
        layout.addWidget(self.speeds, 5)
        self.fit_min = percentage(80, "Minimum fraction of local residual energy explained by one sine")
        self.floor = percentage(5, "Hide phase estimates near nulls, relative to each trace's peak envelope")
        self.field = W.QCheckBox("Complex field")
        self.field.setStyleSheet("color: #ed91ce")
        self.field.setToolTip("Absolute phase rate of the pre-mixer simulated field, without baseline removal")
        self.tip = W.QCheckBox("One radial tip")
        self.tip.setStyleSheet("color: #d2e577")
        self.tip.setToolTip("Absolute radial speed of one outermost point, regardless of its visibility")
        self.limit = W.QSpinBox()
        self.limit.setRange(0, 100000)
        self.limit.setSuffix(" mph")
        self.limit.setSpecialValueText("Auto")
        self.limit.setValue(400 if dual else 0)
        self.limit.setProperty("dragStep", 10)
        self.limit.setToolTip("Plot range only. Set to zero to see every outlier. Peak readouts always use the full range.")
        for sig in (self.fit_min.valueChanged, self.floor.valueChanged, self.field.toggled,
                    self.tip.toggled, self.limit.valueChanged):
            sig.connect(self.draw_estimates)
        layout.addLayout(row(W.QLabel("Min fit energy"), self.fit_min, W.QLabel("Envelope floor"),
                             self.floor, W.QLabel("Plot max"), self.limit, None, self.field, self.tip))
        self.center = W.QCheckBox("Center")
        self.center.setChecked(True)
        self.start = W.QSpinBox()
        self.slider = W.QSlider(Q.Qt.Horizontal)
        start = with_reset(self.start, lambda: self.center.setChecked(True), "Center excerpt")
        layout.addLayout(row(W.QLabel("Start sample"), start, self.slider, self.center))
        self.slider.valueChanged.connect(self.start.setValue)
        self.start.valueChanged.connect(self.slider.setValue)
        self.start.valueChanged.connect(self.move)
        for signal in (timing.valueChanged, self.cutoff.valueChanged,
                       self.order.currentIndexChanged, self.center.toggled, self.length.currentIndexChanged):
            signal.connect(lambda _: self.changed.emit())
        self.note = W.QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)

    def move(self):
        with Q.QSignalBlocker(self.center):
            self.center.setChecked(False)
        self.changed.emit()

    def task(self, result):
        e = result.estimates[harmonics.METHOD]
        spacing = self.spacing.value() or (e.hz if e.valid else None)
        cutoff = self.cutoff.value()
        start = None if self.center.isChecked() else self.start.value()
        order = int(self.order.currentText())
        length = int(self.length.currentText())
        dual = self.dual
        delay = self.gap.value()/1000 if dual else 0.
        cached = self.burst if (dual and self.burst is not None and
                                result is self.result and delay == self.last_delay) else None

        def run():
            try:
                burst = (cached or dual_rate.acquire_fast(result, delay)) if dual else None
                wave = burst.wave if burst else result.wave
                d = crossings.analyze(wave, burst.spacing if burst else spacing, cutoff, start, order, length)
                return d, reference_curves(result, d, burst), burst, delay
            except ValueError as error:
                return str(error)
        return run

    def set_result(self, result, data):
        for chart in (self.wave, self.residual, self.speeds):
            chart.clear()
            chart.enableAutoRange(axis="y")
        self.data = None
        self.burst = None
        self.info.clear()
        self.note.clear()
        if isinstance(data, str):
            self.title.setText(data)
            if self.dual:
                self.panel.clear(data)
            for name, box in zip(METHODS, self.traces):
                box.setText(name)
            return
        self.result = result
        d, self.references, self.burst, self.last_delay = data
        wave = self.burst.wave if self.burst else result.wave
        self.data = d
        with Q.QSignalBlocker(self.start), Q.QSignalBlocker(self.slider):
            for box in (self.start, self.slider):
                box.setRange(0, len(wave.samples)-2*d.size)
                box.setValue(d.start)
        ms = 1000/d.rate
        idx = np.arange(len(d.samples))
        t = idx*ms
        pos = d.positions*ms
        volts = np.interp(d.positions, idx, d.samples)
        self.info.setText(f"{'I channel' if result.config.receiver.iq else 'Real IF'}   ·   "
                          f"2 × {d.size} samples   ·   LPF {d.cutoff:.2f} Hz   ·   {len(pos)} crossings"
                          f"   ·   Truth {result.speed/MPH:.2f} mph")
        self.wave.plot(t, d.samples, pen=pg.mkPen(TEAL, width=1.6))
        self.wave.plot(t, d.baseline, pen=pg.mkPen(AMBER, width=2))
        self.wave.setXRange(0, t[-1], padding=.01)
        self.residual.plot(t, d.samples-d.baseline, pen=TEAL, symbol="o" if len(t)<500 else None,
                           symbolSize=3, symbolPen=None, symbolBrush=TEAL)
        self.residual.addLine(y=0, pen=AMBER)
        for chart in (self.wave, self.residual):
            chart.addLine(x=ms*d.size, pen="#63768b")
        for chart, y in ((self.wave, volts), (self.residual, np.zeros(len(pos)))):
            chart.plot(pos, y, pen=None, symbol="o", symbolSize=6, symbolBrush=BLUE, symbolPen=None)
            if d.best is not None:
                chart.addItem(pg.LinearRegionItem(pos[d.best:d.best+2], movable=False,
                                                  brush=PINK+"30", pen=PINK))
        self.envelope = self.residual.plot(t, d.local.envelope, pen="#739b96")
        self.draw_estimates()

    def draw_estimates(self):
        if self.data is None:
            return
        d, result = self.data, self.result
        local = d.local
        ms = 1000/d.rate
        t = np.arange(len(d.samples))*ms
        pos = d.positions*ms
        mid = (pos[1:]+pos[:-1])/2
        self.speeds.clear()
        self.speeds.addLine(y=result.speed/MPH, pen=pg.mkPen(AMBER, style=Q.Qt.DashLine))
        self.speeds.addLine(x=ms*d.size, pen="#63768b")
        self.speeds.enableAutoRange(axis="y")
        limit = self.limit.value()
        if limit:
            self.speeds.setYRange(0, limit, padding=.01)
        outside = 0
        # Keep rejected fits and phase nulls as gaps. Never fill these with
        # zero speed or bridge them with a straight line.
        interval, slope, fit, phase = dual_rate.frequencies(d, self.fit_min.value(), self.floor.value())
        series = ((mid, interval, "o"), (pos, slope, "t1"), (pos, fit, "x"), (t, phase, None))
        for i, (x, hz, symbol) in enumerate(series):
            speed = result.speed_at(hz)/MPH
            valid = np.isfinite(speed)
            peak = f"{speed[valid].max():.1f} mph" if valid.any() else "—"
            toggle = self.traces[i]
            unresolved = np.any(hz[valid] >= d.rate/2)
            toggle.setText(f"{METHODS[i]}   " + ("≥ Nyquist" if unresolved else peak))
            toggle.setToolTip(f"Raw maximum {peak}. {valid.sum()} of {len(speed)} estimates retained.")
            if not toggle.isChecked():
                continue
            if limit:
                outside += int(np.sum(speed > limit))
            if symbol:
                self.speeds.plot(x[valid], speed[valid], pen=None, symbol=symbol, symbolSize=8,
                                 symbolBrush=COLORS[i], symbolPen=COLORS[i])
            else:
                self.speeds.plot(x, speed, pen=pg.mkPen(COLORS[i], width=1.6), connect="finite")
        field_speed, field_amp, radial = self.references
        if self.field.isChecked():
            gated = crossings.gated_phase(field_speed, field_amp, self.floor.value())
            self.speeds.plot(t, gated, pen=pg.mkPen("#ed91ce", width=1.5), connect="finite")
        if self.tip.isChecked():
            self.speeds.plot(t, radial, pen=pg.mkPen("#d2e577", width=1.5))
        # Show where the phase method loses support, even if there isn't
        # enough signal for a single crossing pair.
        self.envelope.setVisible(self.traces[3].isChecked())
        env_label = "Upper envelope in sage   /   " if self.traces[3].isChecked() else ""
        self.residual.setTitle("IF minus baseline   /   " + env_label + "Shortest gap in pink")
        warnings = []
        if outside:
            warnings.append(f"{outside} estimates above plot range.")
        j = d.best
        if j is None:
            self.title.setText("No crossing interval · need at least two crossings")
        else:
            gap = d.positions[j+1]-d.positions[j]
            self.title.setText(f"Shortest interval   /   {d.hz[j]:,.1f} Hz   /   "
                               f"{gap*ms*1000:.2f} µs   /   {gap:.2f} samples")
            if gap < 1:
                warnings.append("Above Nyquist. Unresolvable.")
            elif gap < 2:
                warnings.append("Gap below two samples.")
            if self.traces[0].isChecked():
                self.speeds.plot([mid[j]], [result.speed_at(d.hz[j])/MPH], pen=None,
                                 symbol="o", symbolSize=11, symbolBrush=PINK)
                self.speeds.addItem(pg.LinearRegionItem(pos[j:j+2], movable=False,
                                                        brush=PINK+"30", pen=PINK))
        if d.edge:
            warnings.append("Limited filter context at capture edge.")
        if (self.burst.wave if self.burst else result.wave).clipping:
            warnings.append("Clipping in capture.")
        if self.dual:
            self.panel.display(result, self.burst, d, self.fit_min.value(), self.floor.value())
            self.title.setText(f"30 kS/s   ·   {self.burst.spacing:.3f} Hz spacing     →     "
                               f"500 kS/s   ·   {len(self.burst.wave.samples):,} samples")
            if j is not None:
                self.info.setText(self.info.text() + f"   ·   Min gap {gap:.2f} samples")
        warnings.append(f"Excerpt maxima. {np.isfinite(fit).sum()}/{len(pos)} fits and "
                        f"{np.isfinite(phase).sum()}/{len(t)} phase samples retained. "
                        "Interference can produce false peaks.")
        self.note.setText("  ".join(warnings))


class OperatorPanel(W.QWidget):
    """Keep the operator's tape measurement out of both radar estimates."""
    def __init__(self):
        super().__init__()
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 0)
        self.method = combo(METHODS, "Sine fit")
        self.repeats = combo(["1", "2", "4"], "2")
        self.diameter = W.QDoubleSpinBox()
        self.diameter.setRange(1, 1000)
        self.diameter.setValue(150)
        self.diameter.setSuffix(" mm")
        self.diameter.setKeyboardTracking(False)
        self.diameter.setToolTip("Independent measurement, used only to check the inferred diameter")
        layout.addLayout(row(W.QLabel("Passes / turn"), self.repeats, None, self.method))
        self.metrics = []
        for label in ("Shaft speed", "Tip speed", "Inferred diameter"):
            metric = W.QLabel()
            metric.setObjectName("hero")
            self.metrics.append(metric)
            layout.addLayout(row(W.QLabel(label), None, metric))
        layout.addLayout(row(W.QLabel("Measured diameter"), None, self.diameter))
        self.check = W.QLabel()
        self.check.setWordWrap(True)
        self.capture = W.QLabel()
        self.capture.setObjectName("subtle")
        self.capture.setWordWrap(True)
        layout.addWidget(self.check)
        layout.addWidget(self.capture)
        self.values = W.QLabel()
        self.values.setWordWrap(True)
        layout.addWidget(self.values)
        layout.addStretch()
        self.clear("Waiting for harmonic capture…")

    def clear(self, reason):
        for metric in self.metrics:
            metric.setText("—")
        self.check.setText(reason)
        self.capture.clear()
        self.values.clear()

    def display(self, slow, burst, d, fit_min, floor):
        readings = dual_rate.readings(slow, burst, d, fit_min, floor)
        self.show_reading(slow, burst, readings[self.method.currentText()])

    def show_reading(self, slow, burst, r):
        self.clear(r.status)
        self.metrics[0].setText(f"{r.rpm:,.0f} RPM")
        if r.speed is not None:
            self.metrics[1].setText(f"{r.speed/MPH:.1f} mph")
            self.metrics[2].setText(f"{r.diameter*1000:.1f} mm")
            measured = slow.config.detection.assumed_diameter
            delta = r.diameter - measured
            self.check.setText(f"Diameter difference   {delta*1000:+.1f} mm   ({100*delta/measured:+.1f}%)")
        count = len(burst.wave.samples)
        self.capture.setText(f"Slow  {1000*len(slow.wave.samples)*slow.wave.time[1]:.2f} ms   ·   Fast  {count*1000*burst.wave.time[1]:.2f} ms, "
                             f"{count/512:.1f} KiB at 16 bits/channel\n"
                             f"Total through fast capture  {1000*(burst.start_time+count*burst.wave.time[1]):.2f} ms")
        self.values.setText("Experimental. Pass count and Doppler errors both affect the inferred diameter. "
                            "A matching diameter alone cannot verify speed.")
