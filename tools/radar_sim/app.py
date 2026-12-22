"""Desktop instrument. All expensive simulation work runs outside Qt's GUI thread."""
import os
from pathlib import Path
from threading import Event
import traceback
from dataclasses import replace

from PySide6 import QtCore as Q, QtWidgets as W, QtGui as G
import pyqtgraph as pg

from config import MPH
from controls import Controls
from plots import Signals, Harmonics, Heatmap, TEAL, PINK, row, combo
from scrub import Scrubber
from window_view import WindowView
from crossing_view import CrossingView
from chirp_view import ChirpView
from bessel_view import BesselView, convergence
from bessel_analysis import export_analysis
import harmonics
import dual_rate
from visualization import TargetView, Diagnostics
import estimators
import receiver
import simulation
import sweeps
import validation


STYLE = """
QWidget { background: #0a111c; color: #dbe6f4; font-family: "Segoe UI"; font-size: 13px; }
QWidget#controls, QWidget#right, QTableWidget, QPlainTextEdit { background: #101c2a; }
QLabel, QCheckBox { background: transparent; }
QLabel#accent { color: #43dfc2; font-size: 17px; font-weight: 700; }
QLabel#subtle { color: #9eb2c9; font-size: 12px; padding: 3px 0px; }
QLabel#hero { font-size: 22px; font-weight: 600; }
QPushButton, QComboBox, QAbstractSpinBox {
    background: #172639; border: 1px solid #2a4057; padding: 4px 7px; border-radius: 4px;
}
QPushButton#quick { padding: 4px 1px; }
QToolButton#reset { border: none; border-radius: 3px; background: transparent; }
QToolButton#reset:hover, QToolButton#reset:focus { background: #25445f; }
QToolButton#reset:pressed { background: #32688a; }
QComboBox#section { color: #87cbff; font-weight: 600; }
QPushButton:hover, QComboBox:hover, QAbstractSpinBox:focus { border-color: #43dfc2; }
QPushButton:checked, QPushButton#primary { background: #43dfc2; color: #102438; font-weight: 600; }
QWidget:disabled { color: #657a90; }
QComboBox QAbstractItemView { selection-background-color: #1b5463; }
QCheckBox::indicator { width: 12px; height: 12px; background: #162537; border: 1px solid #64849b; border-radius: 3px; }
QCheckBox::indicator:checked { background: #43dfc2; border: 2px solid #287568; }
QCheckBox::indicator:disabled { background: #101c2a; border-color: #293c52; }
QScrollBar:vertical { background: #101c2a; width: 9px; }
QScrollBar::handle:vertical { background: #3d5b77; border-radius: 4px; min-height: 25px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QTabWidget::pane { border: 0; }
QTabBar::tab { background: #101c2a; padding: 7px 14px; margin-right: 3px; }
QTabBar::tab:selected { color: #43dfc2; border-bottom: 2px solid #43dfc2; }
QSlider::groove:horizontal { background: #304259; height: 5px; }
QSlider::handle:horizontal { background: #43dfc2; width: 15px; margin: -5px 0; border-radius: 7px; }
QSlider::sub-page:horizontal { background: #339888; }
QProgressBar { background: #1b2839; text-align: center; border: none; }
QProgressBar::chunk { background: #1c7066; }
QTableWidget { border: none; font-size: 12px; }
QHeaderView::section { background: #192b3f; color: #a7c3dc; border: none; padding: 4px; font-size: 12px; }
QPlainTextEdit { border: none; padding: 12px; font-family: Consolas; }
QToolTip { background: #182c43; color: #f2f6ff; border: 1px solid #486581; }
"""


def application():
    app = W.QApplication.instance() or W.QApplication([])
    if not G.QFontDatabase.families() and os.name == "nt":  # Qt offscreen platform
        for name in ("segoeui.ttf", "segoeuib.ttf", "consola.ttf"):
            G.QFontDatabase.addApplicationFont(str(Path(os.environ["WINDIR"]) / "Fonts" / name))
    app.setStyle("Fusion")
    palette = app.palette()
    palette.setColor(G.QPalette.ButtonText, G.QColor("#c6d7eb"))
    palette.setColor(G.QPalette.Text, G.QColor("#c6d7eb"))
    palette.setColor(G.QPalette.Base, G.QColor("#101c2a"))
    app.setPalette(palette)
    app.setStyleSheet(STYLE)
    pg.setConfigOptions(background="#0d1622", foreground="#bdd0e2", antialias=False)
    return app


class Events(Q.QObject):
    done = Q.Signal(str, object, str)
    progress = Q.Signal(int)


class Job(Q.QRunnable):
    def __init__(self, name, task):
        super().__init__()
        self.name, self.task = name, task
        self.events = Events()

    def run(self):
        try:
            value = self.task(self.events.progress.emit)
        except Exception:
            self.events.done.emit(self.name, None, traceback.format_exc())
        else:
            self.events.done.emit(self.name, value, "")


class Summary(W.QWidget):
    def __init__(self):
        super().__init__()
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 5, 0, 0)
        self.method = combo((*estimators.METHODS, harmonics.METHOD), "Cluster edge")
        self.filtered = W.QCheckBox("Filtered")
        layout.addLayout(row(self.method, None, self.filtered))
        self.reading = W.QLabel()
        self.reading.setObjectName("hero")
        self.status = W.QLabel()
        self.status.setWordWrap(True)
        self.levels = W.QLabel()
        self.levels.setObjectName("subtle")
        layout.addWidget(self.reading)
        layout.addWidget(self.status)
        layout.addWidget(self.levels)
        self.table = W.QTableWidget(self.method.count(), 5)
        self.table.setHorizontalHeaderLabels(["Method", "mph", "|Δ|", "|Δ| %", "Status"])
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(25)
        self.table.horizontalHeader().setSectionResizeMode(W.QHeaderView.ResizeToContents)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(W.QTableWidget.NoEditTriggers)
        self.table.setSelectionMode(W.QTableWidget.NoSelection)
        self.table.setMinimumHeight(182)
        layout.addWidget(self.table, 1)
        self.result = None
        self.method.currentIndexChanged.connect(self.refresh)
        self.filtered.toggled.connect(self.refresh)
        self.table.cellClicked.connect(lambda i, j: self.method.setCurrentIndex(i))

    def refresh(self):
        r = self.result
        if r is None:
            return
        true = r.speed / MPH
        clip = r.wave.clipping * 100
        self.levels.setText(f"AC RMS {r.wave.rms:.4g} V    ·    Clipping {clip:.3g}%    ·    {len(r.spectrum.times)} windows")
        for i, (name, est) in enumerate(r.estimates.items()):
            speed = r.measured_speed(name, self.filtered.isChecked())
            value = speed / MPH if speed is not None else None
            mph = "—" if value is None else f"{value:.2f}"
            error = "—" if value is None else f"{abs(value - true):.2f}"
            pct = "—" if value is None or not true else f"{abs(value - true)/true*100:.1f}"
            color = TEAL if est.valid else PINK
            if self.method.currentText() == name:
                self.reading.setText(f'<span style="color:{color}">{mph}</span> mph   /   {true:.2f} true')
                self.status.setText(f"{est.status}    ·    Absolute error {error} mph")
                if name == harmonics.METHOD:
                    d = r.config.detection
                    self.status.setText(self.status.text() + f"\nHarmonics assumes {d.repeats} passes/turn, Ø {d.assumed_diameter*1000:g} mm")
            for col, text in enumerate((name, mph, error, pct, est.status)):
                item = W.QTableWidgetItem(text)
                item.setToolTip(f"{name}  ·  {est.status}")
                if col == 4:
                    item.setForeground(G.QColor(color))
                self.table.setItem(i, col, item)


def instrument(config):
    result = simulation.simulate(config)
    return result, simulation.diagnostics(result)


def save_svg(view, path):
    """Let Qt paint the visible plot with its current zoom, pens and markers.

    This also handles Qt paths whose coordinates pyqtgraph's SVG parser
    cannot split, including the interactive region and infinite lines.
    """
    from PySide6.QtSvg import QSvgGenerator
    out = QSvgGenerator()
    out.setFileName(str(path))
    out.setSize(view.size())
    out.setViewBox(view.rect())
    painter = G.QPainter()
    if not painter.begin(out):
        return False
    try:
        view.render(painter)
    finally:
        painter.end()
    return True


class Window(W.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Barker   /   CW Doppler laboratory")
        self.resize(1780, 970)
        self.pool = Q.QThreadPool(self)
        self.pool.setMaxThreadCount(3)
        self.jobs = {}
        self.cancel = Event()
        self.pending = None
        self.result = None
        self.generation = 0
        self.timer = Q.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.request)
        self.dragging = False
        body = W.QWidget()
        self.setCentralWidget(body)
        outer = W.QVBoxLayout(body)
        title = W.QLabel("BARKER    /    CW DOPPLER")
        title.setObjectName("accent")
        self.state = W.QLabel("Computing initial field…")
        self.adc = W.QPushButton("Export ADC")
        self.adc.clicked.connect(self.save_adc)
        self.adc.setEnabled(False)
        png = W.QPushButton("Export PNG")
        png.setToolTip("Save a PNG of the instrument or a plot. Individual plots also support SVG.")
        png.clicked.connect(self.save_png)
        outer.addLayout(row(title, None, self.state, None, self.adc, png))
        self.controls = Controls()
        self.controls.changed.connect(self.schedule)
        self.tabs = W.QTabWidget()
        self.signals = Signals()
        self.diag = Diagnostics()
        self.heat = Heatmap()
        self.heat.start.clicked.connect(self.start_sweep)
        self.heat.save.clicked.connect(self.save_sweep)
        self.tabs.addTab(self.signals, "Spectrum")
        self.comb = Harmonics()
        self.tabs.addTab(self.comb, "Harmonics")
        self.bessel = BesselView()
        self.tabs.addTab(self.bessel, "Bessel Analysis")
        self.tabs.tabBar().setStyleSheet("QTabBar::tab { padding: 7px 9px; }")
        self.bessel.changed.connect(lambda: self.update_windows() if self.tabs.currentWidget() is self.bessel else None)
        self.bessel.sweep.load.connect(self.load_experiment)
        self.bessel.save.connect(self.save_analysis)
        self.bessel.tails.run.connect(lambda data: self.submit("convergence", lambda _: convergence(data)))
        self.windows = WindowView()
        self.tabs.addTab(self.windows, "Window FFTs")
        self.double_windows = WindowView(default_periods=2)
        self.tabs.addTab(self.double_windows, "Window FFTs ×2")
        self.window_bessel = BesselView(self.double_windows)
        self.tabs.addTab(self.window_bessel, "Bessel Analysis ×2")
        self.window_bessel.changed.connect(
            lambda: self.update_windows() if self.tabs.currentWidget() is self.window_bessel else None)
        self.window_bessel.save.connect(self.save_analysis)
        self.window_bessel.sweep.load.connect(self.load_experiment)
        self.window_version = 0
        self.windows.changed.connect(self.update_windows)
        self.double_windows.changed.connect(self.update_windows)
        self.crossings = CrossingView()
        self.tabs.addTab(self.crossings, "Crossings")
        self.crossings.changed.connect(self.update_windows)
        self.dual = CrossingView(dual=True)
        self.tabs.addTab(self.dual, "Dual rate")
        self.dual.changed.connect(self.update_windows)
        self.chirp = ChirpView(self.dual.panel)
        self.tabs.addTab(self.chirp, "Chirp fit")
        self.chirp.changed.connect(self.update_windows)
        self.dual.gap.valueChanged.connect(self.sync_delay)
        self.chirp.gap.valueChanged.connect(self.sync_delay)
        self.dual_active = False
        # Both instrument pages use the same operator inputs. The simulated
        # geometry controls never overwrite either of these.
        self.dual.panel.repeats.currentIndexChanged.connect(self.comb.repeats.setCurrentIndex)
        self.comb.repeats.currentIndexChanged.connect(self.dual.panel.repeats.setCurrentIndex)
        self.dual.panel.diameter.valueChanged.connect(self.comb.diameter.setValue)
        self.comb.diameter.valueChanged.connect(self.dual.panel.diameter.setValue)
        self.comb.diameter.valueChanged.connect(lambda: self.schedule(False))
        self.comb.repeats.currentIndexChanged.connect(lambda: self.schedule(False))
        self.tabs.addTab(self.diag, "Field diagnostics")
        self.tabs.addTab(self.heat, "Tooth sweep")
        self.validation = W.QWidget()
        vbox = W.QVBoxLayout(self.validation)
        self.run_tests = W.QPushButton("Run 13 numerical checks")
        self.run_tests.clicked.connect(self.validate)
        self.log = W.QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setPlaceholderText("Independent reference cases use their own geometry and signal settings.")
        vbox.addWidget(self.run_tests)
        vbox.addWidget(self.log)
        self.tabs.addTab(self.validation, "Validation")
        self.tabs.currentChanged.connect(self.tab_changed)

        right = W.QWidget()
        right.setObjectName("right")
        right.setMinimumWidth(402)
        right.setMaximumWidth(490)
        areas = W.QVBoxLayout(right)
        self.target = TargetView()
        self.target.angleChanged.connect(self.angle_changed)
        areas.addWidget(self.target, 5)
        self.summary = Summary()
        self.details = W.QTextBrowser()
        self.details.setFrameShape(W.QFrame.NoFrame)
        lower = W.QTabWidget()
        lower.addTab(self.summary, "Measurement")
        lower.addTab(self.details, "Instrument values")
        self.readouts = W.QStackedWidget()
        self.readouts.addWidget(lower)
        self.readouts.addWidget(self.dual.panel)
        self.readouts.addWidget(self.bessel.panel)
        self.readouts.addWidget(self.window_bessel.panel)
        areas.addWidget(self.readouts, 4)
        panels = W.QHBoxLayout()
        panels.addWidget(self.controls, 3)
        panels.addWidget(self.tabs, 10)
        panels.addWidget(right, 4)
        outer.addLayout(panels, 1)
        self.message = W.QLabel()
        self.message.setWordWrap(True)
        self.message.setObjectName("subtle")
        outer.addWidget(self.message)
        self.scrubber = Scrubber(self)
        self.scrubber.finished.connect(self.finish_drag)
        self.request()

    def finish_drag(self):
        if self.dragging:
            self.schedule(False)

    def schedule(self, dragging):
        dragging = dragging or self.scrubber.dragging
        self.dragging = dragging
        self.generation += 1
        self.pending = None
        if isinstance(self.tabs.currentWidget(), BesselView):
            self.window_version += 1
            self.tabs.currentWidget().busy()
        # Throttle continuous drags, debounce final edits. Only keep the
        # newest pending input, even when one expensive run is in flight.
        if not dragging or not self.timer.isActive():
            self.timer.start(48 if dragging else 75)

    def settings(self):
        config = self.controls.config()
        return replace(config, detection=replace(config.detection,
                       repeats=int(self.comb.repeats.currentText()),
                       assumed_diameter=self.comb.diameter.value()/1000))

    def request(self):
        config = self.settings()
        if self.dual_active:
            config = dual_rate.slow_config(config)
        if self.dragging:
            config = simulation.preview(config)
        self.pending = self.generation, self.dragging, config
        self._launch()

    def load_experiment(self, config, options):
        # Use the sweep's exact SI values for this measurement. A rounded
        # millimetre or a displayed RPM can change the relative mixer phase.
        with Q.QSignalBlocker(self.controls):
            self.controls.load_config(config)
        self.comb.diameter.setValue(config.detection.assumed_diameter * 1000)
        self.comb.repeats.setCurrentText(str(config.detection.repeats))
        page = self.window_bessel if options.passage else self.bessel
        page.load_options(options)
        self.timer.stop()
        self.dragging = False
        self.window_version += 1
        self.generation += 1
        self.pending = self.generation, False, config
        page.busy()
        self._launch()

    def _launch(self):
        if self.pending is None or "simulation" in self.jobs:
            return
        gen, drag, config = self.pending
        self.pending = None
        self.state.setText("PREVIEW  ·  computing" if drag else "Computing…")
        self.submit("simulation", lambda _: (gen, drag, instrument(config)))

    def submit(self, name, task):
        if name in self.jobs:
            return
        job = Job(name, task)
        self.jobs[name] = job
        job.events.done.connect(self.finished, Q.Qt.QueuedConnection)
        if name == "sweep":
            job.events.progress.connect(self.heat.progress.setValue, Q.Qt.QueuedConnection)
        self.pool.start(job)

    @Q.Slot(str, object, str)
    def finished(self, name, value, error):
        self.jobs.pop(name)
        if name == "sweep":
            self.heat.start.setText("Run sweep")
        if name == "validation":
            self.run_tests.setEnabled(True)
        if name == "convergence":
            self.bessel.tails.completed(value)
        if error:
            self.message.setText("Last successful view retained.  " + error.strip().splitlines()[-1])
            self.message.setToolTip(error)
            if name == "validation":
                self.log.setPlainText(error)
            if name == "simulation":
                self.state.setText("Check settings")
            if name in ("windows", "simulation") and isinstance(self.tabs.currentWidget(), BesselView):
                self.tabs.currentWidget().busy(error.strip().splitlines()[-1])
            if self.dual_active and name in ("windows", "simulation"):
                self.tabs.currentWidget().set_result(self.result, error.strip().splitlines()[-1])
                self.adc.setEnabled(False)
        elif name == "simulation":
            gen, drag, (result, info) = value
            if gen == self.generation or (drag and self.dragging):
                self.display(result, info, drag)
        elif name == "windows":
            version, page, data = value
            if version == self.window_version:
                page.set_result(self.result, data)
            else:
                self.update_windows()
        elif name == "sweep":
            if value is not None:
                self.heat.set_result(value)
            else:
                self.heat.progress.setFormat("Cancelled")
        elif name == "validation":
            self.log.setPlainText(value[1])
        elif name == "export":
            self.message.setText("Saved " + str(value))
        if name == "simulation":
            self._launch()

    def display(self, result, info, drag):
        self.result = result
        self.controls.show_result(result)
        self.signals.set_result(result)
        self.update_windows()
        if self.tabs.currentWidget() is self.comb:
            self.comb.set_result(result)
        if self.tabs.currentWidget() is self.diag:
            self.diag.set_result(result)
        self.target.set_result(result)
        self.summary.result = result
        self.summary.refresh()
        self.details.setHtml('<table width="100%" cellspacing="5">' +
                             "".join(f'<tr><td>{k}</td><td align="right" style="color:{TEAL}">{v}</td></tr>'
                                     for k, v in info) + "</table>")
        self.adc.setEnabled(True)
        c = result.config
        self.state.setText(f"{'PREVIEW' if drag else 'LIVE'}   /   {c.physical.tooth*100:.1f}% teeth   ·   Simulated "
                           f"{result.rotation*60:,.0f} rpm   ·   {c.dsp.size} FFT   ·   {result.elapsed*1000:.1f} ms")
        notes = list(result.mesh.warnings)
        if result.tip_hz >= result.nyquist:
            notes.append("Truth exceeds nominal Nyquist. Aliasing possible.")
        if c.angular < simulation.recommended_angles(result.mesh.radius, c.physical.wavelength):
            notes.append("Increase angles per turn for phase convergence.")
        if result.mesh.invariant and not c.physical.point_strength:
            notes.append("Homogeneous disk. No blade passage modulation expected.")
        self.message.setText("    ·    ".join(notes) or
                             "2D coherent perimeter model    /    Uncalibrated field    ·    A valid spectral detection can still miss the tip.")
        self.message.setToolTip("")

    def update_windows(self):
        self.window_version += 1
        page = self.tabs.currentWidget()
        if not self.result or not isinstance(page, (WindowView, CrossingView, ChirpView, BesselView)):
            return
        if isinstance(page, BesselView):
            page.busy()
            # A coarse drag preview is fine for position feedback. Its
            # discretization can change the very tails we are investigating.
            if self.dragging or self.timer.isActive() or "simulation" in self.jobs or page.delay.isActive():
                return
        if "windows" in self.jobs:
            return
        version = self.window_version
        task = page.task(self.result)
        self.submit("windows", lambda _: (version, page, task()))

    def sync_delay(self, delay):
        # Share switch timing across experiments without scheduling a
        # second analysis job from the hidden tab.
        for box in (self.dual.gap, self.chirp.gap):
            with Q.QSignalBlocker(box):
                box.setValue(delay)

    def tab_changed(self):
        page = self.tabs.currentWidget()
        dual = page in (self.dual, self.chirp)
        if isinstance(page, BesselView):
            self.readouts.setCurrentWidget(page.panel)
        else:
            self.readouts.setCurrentIndex(int(dual))
        if dual:
            self.dual.panel.method.setVisible(page is self.dual)
            self.dual.panel.clear("Waiting for harmonic capture…")
        if self.dual_active != dual:
            self.dual_active = dual
            self.window_version += 1
            self.timer.stop()
            self.generation += 1
            self.dragging = False
            self.controls.lock_rates(dual)
            self.adc.setEnabled(False)
            if dual:
                page.set_result(None, "Waiting for harmonic capture…")
            self.adc.setText("Export ADCs" if dual else "Export ADC")
            self.request()
            return
        self.update_windows()
        if self.result and self.tabs.currentWidget() is self.comb:
            self.comb.set_result(self.result)
        if self.result and self.tabs.currentWidget() is self.diag:
            self.diag.set_result(self.result)
            self.diag.update_angle(self.target.angle, self.target.snapshot)

    def angle_changed(self, angle):
        self.signals.set_angle(angle)
        if self.tabs.currentWidget() is self.diag:
            self.diag.update_angle(angle, self.target.snapshot)

    def start_sweep(self):
        if "sweep" in self.jobs:
            self.cancel.set()
            return
        self.cancel.clear()
        self.heat.progress.setFormat("%p%")
        self.heat.progress.setValue(0)
        self.heat.start.setText("Cancel")
        c, step = self.settings(), int(self.heat.step.currentText())
        method = self.summary.method.currentText()
        self.submit("sweep", lambda notify: sweeps.sweep(c, step, method, notify, self.cancel.is_set))

    def validate(self):
        self.run_tests.setEnabled(False)
        self.log.setPlainText("Comparing analytical predictions and numerical results…")
        self.submit("validation", lambda _: validation.report())

    def save_png(self):
        menu = W.QMenu(self)
        page = self.tabs.currentWidget()
        views = {"Whole instrument": self, "Current tab": page, "Target": self.target.canvas}
        if page is self.signals:
            views.update({"Spectrum": page.fft, "IF waveform": page.wave, "Spectrogram": page.spec})
        if page is self.heat and page.sweep:
            views["Tooth heatmap"] = page.plot
        if page is self.comb:
            views.update({"Autocorrelation": page.lag, "Harmonic orders": page.orders})
        if isinstance(page, WindowView):
            views.update({"Window spectra": page.fft, "All windows": page.map})
        if page in (self.crossings, self.dual):
            views.update({"Moving baseline": page.wave, "Residual": page.residual, "Local speeds": page.speeds})
        if page is self.chirp:
            views.update({"Chirp IF": page.wave, "Local waveform fit": page.detail, "Chirp peaks": page.speeds})
        if isinstance(page, BesselView):
            views.update(page.charts())
        for name in views:
            menu.addAction(name)
        action = menu.exec(G.QCursor.pos())
        menu.deleteLater()
        if not action:
            return
        name = action.text()
        view = views[name]
        formats = "PNG (*.png)" + (";;SVG (*.svg)" if isinstance(view, pg.PlotWidget) else "")
        path, selected = W.QFileDialog.getSaveFileName(self, "Save " + name, name, formats)
        if path:
            if not Path(path).suffix:
                path += ".svg" if selected.startswith("SVG") else ".png"
            if isinstance(view, pg.PlotWidget) and Path(path).suffix.lower() == ".svg":
                self.message.setText("Saved " + path if save_svg(view, path) else "Could not write SVG.")
            else:
                self.message.setText("Saved " + path if view.grab().save(path) else "Could not write PNG.")

    def save_adc(self):
        result = self.result
        if self.dual_active:
            menu = W.QMenu(self)
            menu.addAction("Slow · 30 kS/s")
            fast = menu.addAction("Fast · 500 kS/s")
            page = self.tabs.currentWidget()
            burst = page.burst
            fast.setEnabled(burst is not None and page.result is result)
            selected = menu.exec(G.QCursor.pos())
            menu.deleteLater()
            if selected is None:
                return
            if selected is fast:
                self._export("fast-500k", "CSV (*.csv);;NumPy (*.npy);;WAV (*.wav);;Unsigned 16-bit (*.bin)",
                             lambda path: receiver.export(burst.wave, burst.receiver, path))
                return
        self._export("adc", "CSV (*.csv);;NumPy (*.npy);;WAV (*.wav);;Unsigned 16-bit (*.bin)",
                     lambda path: receiver.export(result.wave, result.config.receiver, path))

    def save_sweep(self):
        self._export("sweep", "NumPy archive (*.npz);;CSV (*.csv)", self.heat.sweep.save)

    def save_analysis(self, analysis):
        if "export" in self.jobs:
            self.message.setText("Export already in progress.")
            return
        path = W.QFileDialog.getExistingDirectory(self, "Save Bessel analysis · CSV and JSON")
        if path:
            def write(_):
                export_analysis(analysis, Path(path))
                return path
            self.submit("export", write)

    def _export(self, name, formats, save):
        if "export" in self.jobs:
            self.message.setText("Export already in progress.")
            return
        path, fmt = W.QFileDialog.getSaveFileName(self, "Export data", name, formats)
        if path:
            if not Path(path).suffix:
                path += fmt.split("*")[1].rstrip(")")
            def write(_):
                save(path)
                return path
            self.submit("export", write)

    def closeEvent(self, event):
        self.timer.stop()
        for page in (self.bessel,self.window_bessel):
            page.delay.stop()
            page.sweep.shutdown()
        self.cancel.set()
        self.pool.waitForDone()
        super().closeEvent(event)
