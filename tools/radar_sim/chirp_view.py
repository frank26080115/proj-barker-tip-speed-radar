"""Inspect each local fit and its implied maximum in the fast capture."""
import numpy as np
from PySide6 import QtCore as Q, QtWidgets as W
import pyqtgraph as pg

import chirp
import dual_rate
from config import MPH
from resets import with_reset
from crossing_view import percentage
from plots import plot, row, TEAL, AMBER, LILAC


class ChirpView(W.QWidget):
    changed = Q.Signal()

    def __init__(self, panel):
        super().__init__()
        self.panel = panel
        self.burst = self.data = None
        layout = W.QVBoxLayout(self)
        self.span = W.QSpinBox()
        self.span.setRange(30, 90)
        self.span.setSuffix("°")
        self.span.setValue(60)
        self.span.setToolTip("Shaft angle covered by each local fit. Centers are 5° apart.")
        self.gap = W.QDoubleSpinBox()
        self.gap.setRange(0, 5000)
        self.gap.setSuffix(" ms")
        self.gap.setToolTip("Dead time between slow and fast captures, shared with Dual rate")
        self.fit_min = percentage(80, "Minimum fraction of detrended IF energy explained")
        self.floor = percentage(5, "Minimum detrended RMS relative to the strongest window")
        self.cycles = W.QDoubleSpinBox()
        self.cycles.setRange(0, 20)
        self.cycles.setDecimals(1)
        self.cycles.setSingleStep(.1)
        self.cycles.setValue(2.5)
        self.cycles.setToolTip("Minimum phase travel in cycles, counting both directions")
        layout.addLayout(row(W.QLabel("Switch delay"), self.gap, W.QLabel("Window"), self.span,
                             None, W.QLabel("Min fit"), self.fit_min, W.QLabel("RMS floor"),
                             self.floor, W.QLabel("Min cycles"), self.cycles))
        self.title = W.QLabel()
        self.title.setObjectName("accent")
        self.info = W.QLabel()
        layout.addWidget(self.title)
        layout.addWidget(self.info)
        self.wave = plot("500 kS/s IF   /   Click to select a window", "", "V")
        self.detail = plot("Selected window   /   IF in teal   ·   Chirp fit in violet", "Time in fast capture · ms", "V")
        self.speeds = plot("Peak estimates   /   Teal accepted   ·   Gray rejected   ·   Gold truth",
                           "Time in fast capture · ms", "mph")
        self.speeds.setXLink(self.wave)
        layout.addWidget(self.wave, 2)
        self.index = W.QSpinBox()
        self.slider = W.QSlider(Q.Qt.Horizontal)
        self.auto = W.QCheckBox("Best accepted fit")
        self.auto.setChecked(True)
        self.rejected = W.QCheckBox("Show rejected")
        self.rejected.setChecked(True)
        index = with_reset(self.index, lambda: self.auto.setChecked(True), "Best accepted fit")
        layout.addLayout(row(W.QLabel("Window"), index, self.slider, self.auto, self.rejected))
        self.local = W.QLabel()
        layout.addWidget(self.local)
        layout.addWidget(self.detail, 3)
        layout.addWidget(self.speeds, 4)
        self.note = W.QLabel()
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.gap.valueChanged.connect(lambda _: self.changed.emit())
        self.span.valueChanged.connect(lambda _: self.changed.emit())
        self.index.valueChanged.connect(self.select)
        self.slider.valueChanged.connect(self.index.setValue)
        self.auto.toggled.connect(self.draw)
        self.rejected.toggled.connect(self.draw)
        for box in (self.fit_min, self.floor, self.cycles):
            box.valueChanged.connect(self.draw)
        for chart in (self.wave, self.speeds):
            chart.scene().sigMouseClicked.connect(lambda event, chart=chart: self.pick(chart, event))

    def pick(self, chart, event):
        if self.data is None or event.button() != Q.Qt.LeftButton:
            return
        view = chart.getViewBox()
        if view.sceneBoundingRect().contains(event.scenePos()):
            ms = view.mapSceneToView(event.scenePos()).x()
            self.index.setValue(int(np.argmin(abs(self.data.centers*1000/self.data.rate-ms)))+1)

    def select(self):
        with Q.QSignalBlocker(self.auto):
            self.auto.setChecked(False)
        self.draw()

    def task(self, result):
        span, delay = self.span.value(), self.gap.value()/1000
        cached = self.burst if (self.burst is not None and self.result is result
                                and self.last_delay == delay) else None

        def run():
            try:
                burst = cached or dual_rate.acquire_fast(result, delay)
                rotation = burst.spacing/result.config.detection.repeats
                fits = chirp.analyze(burst.wave.samples, burst.wave.rate, rotation, span)
                return burst, fits, delay
            except ValueError as error:
                return str(error)
        return run

    def set_result(self, result, data):
        self.result = result
        if isinstance(data, str):
            self.burst = self.data = None
            self.panel.clear(data)
            self.title.setText(data)
            for widget in (self.wave, self.detail, self.speeds, self.info, self.local, self.note):
                widget.clear()
            return
        self.burst, self.data, self.last_delay = data
        with Q.QSignalBlocker(self.index), Q.QSignalBlocker(self.slider):
            self.index.setRange(1, len(self.data.centers))
            self.slider.setRange(1, len(self.data.centers))
        self.draw()

    def draw(self):
        if self.data is None:
            return
        d, result = self.data, self.result
        gates = self.fit_min.value(), self.floor.value(), self.cycles.value()
        keep = d.accepted(*gates)
        reading = chirp.reading(result, self.burst, d, *gates)
        self.panel.show_reading(result, self.burst, reading)
        peaks = result.speed_at(d.peak)/MPH
        count = keep.sum()
        spread = ""
        if count:
            spread = f"   ·   Range {peaks[keep].min():.1f}–{peaks[keep].max():.1f} mph"
        median = "—" if reading.speed is None else f"{reading.speed/MPH:.1f} mph"
        self.title.setText(f"Median peak   {median}    /    {count} of {len(keep)} accepted{spread}")
        self.info.setText(f"{self.burst.spacing:.3f} Hz spacing   ·   {d.rotation:.3f} Hz shaft   ·   "
                          f"{len(d.offsets)} samples per fit   ·   Truth {result.speed/MPH:.1f} mph")
        if self.auto.isChecked():
            eligible = keep if count else np.isfinite(d.quality)
            i = int(np.argmax(np.where(eligible, d.quality, -np.inf)))
        else:
            i = self.index.value()-1
        with Q.QSignalBlocker(self.index), Q.QSignalBlocker(self.slider):
            self.index.setValue(i+1)
            self.slider.setValue(i+1)
        idx = d.centers[i]+d.offsets
        ms = 1000/d.rate
        samples = self.burst.wave.samples.real
        axis = np.arange(d.centers[0]+d.offsets[0], d.centers[-1]+d.offsets[-1]+1)
        for chart in (self.wave, self.detail, self.speeds):
            chart.clear()
            chart.enableAutoRange(axis="y")
        self.wave.plot(axis*ms, samples[axis], pen=TEAL)
        self.wave.setXRange(axis[0]*ms, axis[-1]*ms, padding=.01)
        self.detail.setXRange(idx[0]*ms, idx[-1]*ms, padding=.01)
        self.detail.plot(idx*ms, samples[idx], pen=pg.mkPen(TEAL, width=2))
        for chart in (self.wave, self.speeds):
            chart.addItem(pg.LinearRegionItem([idx[0]*ms, idx[-1]*ms], movable=False,
                                              brush=LILAC+"18", pen=LILAC))
        dashed = Q.Qt.DashLine
        self.speeds.addLine(y=result.speed/MPH, pen=pg.mkPen(AMBER, style=dashed))
        if reading.speed is not None:
            self.speeds.addLine(y=reading.speed/MPH, pen=pg.mkPen(TEAL, style=dashed))
        if np.isfinite(peaks[i]):
            self.detail.plot(idx*ms, d.model[i], pen=pg.mkPen(LILAC, width=2, style=dashed))
            self.speeds.plot(axis*ms, result.speed_at(d.curve(i, axis))/MPH, pen=pg.mkPen(LILAC, width=1.6))
            status = "Accepted" if keep[i] else "Rejected"
            self.local.setText(f"{status}   ·   Fit {d.quality[i]*100:.1f}%   ·   RMS {100*d.rms[i]/d.rms.max():.1f}%"
                               f"   ·   {d.cycles[i]:.2f} cycles   ·   Center {abs(d.f[i]):,.0f} Hz"
                               f"   →   Peak {d.peak[i]:,.0f} Hz ({peaks[i]:.1f} mph)")
            self.speeds.plot([ms*d.centers[i]], [peaks[i]], pen=None, symbol="o", symbolSize=14,
                             symbolBrush=None, symbolPen=LILAC)
        else:
            self.local.setText("No converged fit in this window.")
        groups = [(keep, TEAL)]
        if self.rejected.isChecked():
            groups.insert(0, (~keep & np.isfinite(peaks), "#6c7c91"))
        for mask, color in groups:
            self.speeds.plot(ms*d.centers[mask], peaks[mask], pen=None, symbol="o",
                             symbolBrush=color, symbolSize=7, symbolPen=None)
        self.note.setText("Violet projects the selected window’s radial speed across the turn. "
                          "Dots show each fit’s predicted maximum. Dashed teal is the median of at least three "
                          "accepted fits. Overlapping windows can agree on a reflection inside the tip.")
