"""Interactive Bessel experiments. The plotting layer alone gets simulated truth.

All fits use the immutable snapshot from the simulation worker. Changing a
legend item, axis, or zoom never triggers extraction or alters an estimate.
"""
from dataclasses import replace
from functools import partial
import json

import numpy as np
import pyqtgraph as pg
from PySide6 import QtCore as Q, QtGui as G, QtWidgets as W
from scipy.special import jv
from scipy.interpolate import PchipInterpolator

from config import C, MPH
from dsp import decibels
from plots import AMBER, BLUE, LILAC, PINK, TEAL, SpectrumStyle, combo, plot, row
from resets import with_reset
from simulation import axis_scale
import bessel_math as bm
import edge_fit as ef
from bessel_analysis import Options, analyze, SOURCES, EXTRACTIONS
from bessel_sweep_view import SweepView

GREEN = "#8afc75"
GOLD = "#ffd478"
WHITE = "#f1f4fa"
GRAY = "#9baec4"
MAGENTA = "#ff79d6"
ORANGE = "#ff9354"
DASH, DOT = Q.Qt.DashLine, Q.Qt.DotLine
DEG = np.pi / 180


def note(text="", accent=False):
    label = W.QLabel(text)
    label.setObjectName("accent" if accent else "subtle")
    label.setWordWrap(True)
    return label


def number(value, precision=".5g"):
    if value is None or not np.isfinite(value):
        return "—"
    return format(value, precision)


def table():
    widget = W.QTableWidget()
    widget.verticalHeader().hide()
    widget.verticalHeader().setDefaultSectionSize(22)
    widget.horizontalHeader().setSectionResizeMode(W.QHeaderView.ResizeToContents)
    widget.horizontalHeader().setStretchLastSection(True)
    widget.setEditTriggers(W.QTableWidget.NoEditTriggers)
    widget.setSelectionBehavior(W.QTableWidget.SelectRows)
    widget.setShowGrid(False)
    widget.setMinimumHeight(85)
    return widget


def fill(widget, headers, rows):
    widget.setColumnCount(len(headers))
    widget.setHorizontalHeaderLabels(headers)
    widget.setRowCount(len(rows))
    for i, values in enumerate(rows):
        for col, value in enumerate(values):
            item = W.QTableWidgetItem(str(value))
            item.setToolTip(str(value))
            widget.setItem(i, col, item)


def records(widget, rows):
    keys = list(dict.fromkeys(key for record in rows for key in record))
    labels = {"spacing": "Spacing · Hz", "fr": "Shaft · Hz", "hz": "Edge · Hz", "beta": "β",
              "rms": "RMS · Hz" if "matches" in keys else "RMS", "symmetry": "N"}
    def show(value):
        if isinstance(value, (float, np.floating)):
            return number(value)
        return str(value)
    fill(widget, [labels.get(key, key.replace("_", " ").capitalize()) for key in keys],
         [[show(record.get(k, "")) for k in keys] for record in rows])


def spin(low, high, step=1, digits=0):
    box = W.QDoubleSpinBox() if digits else W.QSpinBox()
    if digits:
        box.setDecimals(digits)
    box.setRange(low, high)
    box.setSingleStep(step)
    box.setKeyboardTracking(False)
    return box


class Settings(W.QScrollArea):
    """Keep the model inputs independent of the target and instrument controls."""
    changed = Q.Signal()

    def __init__(self, windowed=False):
        super().__init__()
        self.fields = {}
        self.base = Options(extraction="Peak interpolation") if windowed else Options()
        self.setWidgetResizable(True)
        self.setFrameShape(W.QFrame.NoFrame)
        inner = W.QWidget()
        self.setWidget(inner)
        layout = W.QVBoxLayout(inner)

        # The frequently used controls live above every investigation tab.
        self.source = self.editor("source", combo(SOURCES))
        self.oracle = self.editor("oracle", W.QCheckBox("Oracle"))
        if windowed:
            for box in (self.source,self.oracle):
                box.setParent(inner)
                box.hide()
        self.oracle.setToolTip("Use known RPM and symmetry. Leave unchecked to estimate spacing from the signal.")
        self.symmetry = self.editor("symmetry", spin(0, 6))
        self.symmetry.setSpecialValueText("Auto")
        self.symmetry.setToolTip("Assumed symmetry. Auto compares N from 1 to 6.")
        self.extraction = self.editor("extraction", combo(("FFT bin","Peak interpolation") if windowed else EXTRACTIONS))
        self.norm = self.editor("fit.norm", combo(ef.NORMS[1:] if windowed else ef.NORMS))

        forms = W.QHBoxLayout()
        left = W.QFormLayout()
        right = W.QFormLayout()
        forms.addLayout(left)
        forms.addSpacing(24)
        forms.addLayout(right)
        layout.addLayout(forms)
        for form in (left, right):
            form.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
        left.addRow(note("Falling edge", True))
        self.add(left, "Amplitude ratio", "fit.ratio", spin(.01, .99, .01, 7))
        left.addRow(note("⅓ amplitude = ⅑ power = −9.5424 dB. The ratio applies before axis conversion."))
        self.add(left, "Interpolation", "fit.interpolation", combo(ef.INTERPOLATIONS))
        self.add(left, "Smoothing", "fit.smoothing", combo(ef.SMOOTHINGS))
        self.add(left, "Smoothing length", "fit.smooth_size", spin(3, 101, 2))
        self.add(left, "Local span", "fit.span", spin(4, 12))
        self.add(left, "Observation", "fit.observation", combo(ef.OBSERVATIONS))
        self.add(left, "Loss", "fit.loss", combo(ef.LOSSES))
        left.addRow(note("Reference amplitude", True))
        self.add(left, "Interior start", "fit.band.0", spin(0, .999, .01, 3))
        self.add(left, "Interior end", "fit.band.1", spin(.001, 1, .01, 3))
        self.add(left, "Trim each tail", "fit.trim", spin(0, .49, .01, 3))
        self.add(left, "Percentile fraction", "fit.percentile", spin(0, 1, .01, 3))
        self.add(left, "Manual from · Hz", "fit.manual.0", spin(0, 1e7, 10, 3))
        self.add(left, "Manual to · Hz", "fit.manual.1", spin(0, 1e7, 10, 3))
        left.addRow(note("Interior bounds are fractions of the candidate edge. Choose Manual and drag the shaded band on the main spectrum to use fixed Hz instead."))

        right.addRow(note("Observation", True))
        if windowed:
            right.addRow(note("Select a numbered FFT above. Spacing, subtraction, padding and period count follow Window FFTs ×2. Analytical models are overlays only."))
        else:
            self.frame = self.add(right, "FFT frame · from 0", "frame", spin(0, 1000000))
        self.add(right, "Assumed IMU · °", "angle_deg", spin(-89.99, 89.99, 1, 3))
        right.addRow(note("Zero leaves the measured radial speed unchanged. The physical elevation on the left only changes the simulated signal."))
        right.addRow(note("Coherent analytical return", True))
        self.add(right, "Radial profile", "profile.kind", combo(bm.KINDS))
        self.add(right, "Blades or points", "profile.count", spin(1, 6))
        self.add(right, "Scattering units", "profile.normalization", combo(bm.NORMALIZATIONS))
        self.add(right, "Phase · °", "profile.phase", spin(-360, 360, 1, 3), DEG)
        self.add(right, "Orientation · °", "profile.angle", spin(-360, 360, 1, 3), DEG)
        self.add(right, "Power exponent", "profile.power", spin(0, 20, .1, 3))
        self.add(right, "Outer start · r/R", "profile.inner", spin(0, .9999, .01, 4))
        self.add(right, "Relative tip", "profile.tip", spin(0, 1000, .1, 3))
        self.add(right, "Random seed", "profile.seed", spin(0, 2147483647))
        right.addRow(note("For a uniform blade, Total scales B by 1/β, Per meter by R/β, Dimensionless by 1. Sampled blade always uses a uniform profile."))

        for field, label, hint in (
            ("regions", "Piecewise radial regions", "JSON rows [start r/R, end r/R, strength]"),
            ("points", "Individual point returns", "One row [amplitude, r/R, angle error rad, phase rad] per point or [] for identical points"),
        ):
            edit = self.editor("profile." + field, W.QLineEdit())
            edit.setToolTip(hint)
            default = edit.text()
            layout.addLayout(row(W.QLabel(label), with_reset(edit, partial(self.reset_list, edit, default), default)))
            layout.addWidget(note(hint))
        layout.addStretch()
        self.sync()

    def add(self, form, title, path, box, unit=1):
        box = self.editor(path, box, unit)
        form.addRow(title, with_reset(box))
        return box

    def reset_list(self, box, default):
        box.setText(default)
        self.sync()

    @staticmethod
    def value_at(options, path):
        value = options
        for name in path.split("."):
            value = value[int(name)] if name.isdigit() else getattr(value, name)
        return value

    def editor(self, path, box, unit=1):
        if isinstance(box, W.QComboBox):
            read, write, change = box.currentText, box.setCurrentText, box.currentTextChanged
        elif isinstance(box, W.QCheckBox):
            read, write, change = box.isChecked, box.setChecked, box.toggled
        elif isinstance(box, W.QLineEdit):
            read, write, change = box.text, lambda v: box.setText(json.dumps(v)), box.editingFinished
        else:
            read, write, change = box.value, lambda v: box.setValue(v if unit == 1 else v/unit), box.valueChanged
        write(self.value_at(self.base, path))
        change.connect(self.sync)
        self.fields[path] = (box, read, write, unit)
        return box

    def sync(self):
        self.symmetry.setEnabled(not self.oracle.isChecked())
        exact = self.oracle.isChecked() and self.source.currentText() not in ("ADC", "Analog IF", "Analytical ADC")
        self.extraction.setEnabled(not exact)
        self.fields["profile.kind"][0].setEnabled(self.source.currentText() != "Sampled blade")
        kind = self.fields["profile.kind"][1]()
        for name, required in (("regions", "Piecewise"), ("points", "Point"), ("seed", "Random"),
                               ("tip", "Blade + tip"), ("power", "Power"), ("inner", "Outer")):
            self.fields["profile." + name][0].setEnabled(kind == required and self.source.currentText() != "Sampled blade")
        self.changed.emit()

    def load(self, options):
        self.base = options
        for path, (box, _, write, _) in self.fields.items():
            with Q.QSignalBlocker(box):
                write(self.value_at(options, path))
        self.sync()

    def options(self):
        # Avoid rounding an exact sweep value, including the 1/3 default,
        # just because its editor displays a limited number of decimals.
        groups = {"fit": {}, "profile": {}, "": {}}
        for path, (box, read, _, unit) in self.fields.items():
            value = read()
            base = self.value_at(self.base, path)
            if isinstance(box, W.QLineEdit):
                try:
                    parsed = json.loads(value)
                    if not isinstance(parsed, list) or not all(isinstance(entry, list) for entry in parsed):
                        raise ValueError("Expected an array of rows.")
                    value = tuple(tuple(map(float, entry)) for entry in parsed)
                except (ValueError, TypeError) as exc:
                    raise ValueError(f"{path} needs a JSON array of numeric rows.") from exc
            elif isinstance(box, W.QDoubleSpinBox):
                if round(base/unit, box.decimals()) == value:
                    value = base
                elif path == "fit.ratio" and value == round(1/3, box.decimals()):
                    value = 1/3
                else:
                    value *= unit
            group, _, key = path.partition(".")
            groups[group if key else ""][key or path] = value
        fit = groups["fit"]
        for key in ("band", "manual"):
            fit[key] = (fit.pop(key+".0"), fit.pop(key+".1"))
            if fit[key][0] >= fit[key][1]:
                raise ValueError(f"Choose an increasing {key} interval.")
        if fit["smooth_size"] % 2 == 0:
            raise ValueError("Smoothing length must be odd.")
        if groups[""]["source"] == "Sampled blade":
            groups["profile"].update(kind="Uniform", points=())
        return replace(self.base, **groups[""], fit=replace(self.base.fit, **fit),
                       profile=replace(self.base.profile, **groups["profile"]))


# The legend acts as a series selector for both views. A line through
# discrete measured harmonics would imply information that was never sampled.
TRACES = {
    "ADC": ("ADC FFT", TEAL, True),
    "Analog IF": ("Analog IF", BLUE, False),
    "Complex field": ("Complex field", LILAC, False),
    "Real mixer": ("Real mixer", "#81d8f2", False),
    "Analytical ADC": ("Model ADC", "#b6cde4", False),
    "Point": ("Point", "#f2a25e", False),
    "Uniform": ("Uniform blade", GOLD, False),
    "Weighted": ("Selected profile", "#bcdb5f", False),
    "Analytical real": ("Model mixer", "#f1afaf", False),
    "Airy": ("Airy approx.", AMBER, False),
    "Measured": ("Harmonics", "#6de0ff", True),
    "Interpolated": ("Interpolated", "#ca99fc", True),
    "Fit": ("Selected fit", MAGENTA, True),
    "Noise": ("Noise floor", GRAY, False),
    "Reference": ("Interior level", "#e1dba4", True),
    "Threshold": ("Ratio × interior", GREEN, True),
    "Fixed": ("Fixed threshold", "#d5955a", False),
    "Truth": ("True edge", WHITE, True),
    "Neighbors": ("Bracketing lines", "#b0b9c8", True),
    "Legacy": ("Old estimators", "#a592ef", False),
    "Crossing": ("Crossing", GREEN, True),
    "Bessel": ("Bessel edge", PINK, True),
    "Airy edge": ("Airy edge", AMBER, True),
    "Signed": ("Negative orders", GRAY, False),
    "Collapse": ("Scaled edge", BLUE, False),
}


def fft_coeff(spectrum, frame):
    # dsp.Spectrum expresses real tones as peak volts. Undo its doubling
    # of interior bins for comparison with Fourier coefficients C_n, Y_n.
    mag = spectrum.frames[min(frame, len(spectrum.frames)-1)]
    if spectrum.iq:
        return mag
    mag = mag.copy()
    end = -1 if np.isclose(spectrum.hz[-1], spectrum.rate/2) else None
    mag[1:end] *= .5
    return mag


def reference(data):
    return data.references.get(data.options.fit.norm, np.nan)


def neighbors(data):
    o = data.observed
    # Skip symmetry nulls and harmonics indistinguishable from the floor.
    surviving = o.hz[o.amplitude > max(2*o.noise, 1e-12)]
    below = surviving[surviving < data.edge_hz]
    above = surviving[surviving > data.edge_hz]
    return (below[-1] if below.size else np.nan, above[0] if above.size else np.nan)


class SpectrumPage(W.QWidget):
    manual = Q.Signal(float, float)

    def __init__(self, method, windowed=False):
        super().__init__()
        self.method = method
        self.data = None
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        self.units = combo(("mph", "km/h", "m/s", "Hz", "kHz", "n", "n/β"))
        self.quantity = combo(("Amplitude", "Power", "Normalized amplitude", "Normalized power"))
        self.display = SpectrumStyle(log=False)
        self.zoom = W.QPushButton("Zoom to edge")
        self.zoom.setCheckable(True)
        layout.addLayout(row(self.units, self.quantity, self.display, None, with_reset(self.zoom)))
        self.fft = plot("Spectrum", "", "")
        self.edge = plot("Falling edge", "", "")
        for chart in (self.fft, self.edge):
            chart.scene().sigMouseMoved.connect(partial(self.hover, chart))
            chart.setMinimumHeight(130)
        layout.addWidget(self.fft, 5)
        grid = W.QGridLayout()
        grid.setVerticalSpacing(1)
        grid.setHorizontalSpacing(6)
        self.legend = {}
        self.traces = TRACES.copy()
        self.windows = ()
        if windowed:
            # Three measured traces share a frequency grid. The selected
            # trace alone supplies the fit, reference and annotations.
            self.traces = {f"Window {j+1}":(f"Window {j+1}",color,True)
                           for j,color in enumerate((TEAL,AMBER,BLUE))}
            self.traces.update({k:v for k,v in TRACES.items() if k not in
                                ("ADC","Analog IF","Complex field","Real mixer","Analytical ADC","Legacy")})
        for i, (key, (title, color, on)) in enumerate(self.traces.items()):
            box = W.QCheckBox(title)
            box.setStyleSheet(f"QCheckBox {{color:{color};}} QCheckBox::indicator:checked {{background:{color};}}")
            box.setChecked(on)
            box.toggled.connect(self.draw)
            self.legend[key] = box
            grid.addLayout(with_reset(box), i//5, i%5)
        self.legend["Collapse"].setToolTip("Edge only · (n−β) / β⅓ against amplitude / interior. Uses known β and RPM for display.")
        self.legend["Airy"].setToolTip("Local Airy approximation for the uniform blade. Uses profile normalization, count and known β.")
        self.legend["Signed"].setToolTip("Full spectrum only. Real FFTs are mirrored for comparison.")
        if not windowed:
            self.legend["Legacy"].setToolTip("Original instrument estimates use the first ADC frame.")
        self.legend["Interpolated"].setToolTip("Continuous guide from the selected crossing interpolation.")
        self.legend["Neighbors"].setToolTip("Nearest harmonics on either side of truth above twice the estimated floor.")
        self.legend["Fit"].setToolTip("Open diamonds show the model selected at right. The dashed guide interpolates predictions over its fitted interval.")
        layout.addLayout(grid)
        layout.addWidget(self.edge, 4)
        self.details = note()
        layout.addWidget(self.details)
        self.region = pg.LinearRegionItem(brush=pg.mkBrush("#78b4ff35"), pen=BLUE)
        self.region.sigRegionChangeFinished.connect(self.manual_changed)
        self.zoom.toggled.connect(self.draw)
        self.units.currentIndexChanged.connect(self.draw)
        self.quantity.currentIndexChanged.connect(self.draw)
        self.display.changed.connect(self.draw)

    def update_result(self, data):
        # Follow the source only while the user has left a single matching
        # FFT checked. Keep explicitly selected comparisons across edits.
        old = self.data.options.source if self.data else "ADC"
        new = data.options.source
        spectra = ("ADC", "Analog IF", "Analytical ADC")
        visible = [s for s in spectra if s in self.legend and self.legend[s].isChecked()]
        if old != new and (visible == [old] or (old not in spectra and not visible)):
            for name in spectra:
                with Q.QSignalBlocker(self.legend[name]):
                    self.legend[name].setChecked(name == new)
        ratio = data.options.fit.ratio
        text = "⅓" if ratio == 1/3 else f"{ratio:.4g}"
        self.legend["Threshold"].setText(text + " × interior")
        self.legend["Threshold"].setToolTip(
            f"{ratio:.7g} amplitude   ·   {ratio**2:.6g} power   ·   {20*np.log10(ratio):.4f} dB")
        self.data = data

    def manual_changed(self):
        if self.data is not None and self.scale > 0:
            lo, hi = self.region.getRegion()
            self.manual.emit(max(0., lo/self.scale), max(0., hi/self.scale))

    def hover(self, chart, scene):
        if self.data is None or not chart.getViewBox().sceneBoundingRect().contains(scene):
            return
        p = chart.getViewBox().mapSceneToView(scene)
        dx, dy = chart.getViewBox().viewPixelSize()
        best, text = 18**2, ""
        # Find the closest visible datum within 18 screen pixels. Both
        # coordinates are used so a stronger nearby line can't steal a hit.
        for name, x, y, hz, mag in self.points.get(chart, []):
            first, end = np.searchsorted(x, [p.x()-18*dx, p.x()+18*dx])
            if first >= end:
                continue
            d = ((x[first:end]-p.x())/dx)**2 + ((y[first:end]-p.y())/dy)**2
            i = np.argmin(d)
            if d[i] < best:
                best = d[i]
                k = first + i
                mph = self.data.result.speed_at(hz[k])/MPH
                text = (f"{name}   ·   {hz[k]:,.3f} Hz   ·   {mph:.3f} mph\n"
                        f"Amplitude {mag[k]:.6g}   ·   Power {mag[k]**2:.6g}\n"
                        f"Plot   ({x[k]:.5g}, {y[k]:.5g})")
        if text:
            W.QToolTip.showText(G.QCursor.pos(), text, chart)

    def draw(self):
        if self.data is None:
            return
        d = self.data
        o = d.observed
        units = self.units.currentText()
        factor = {"n": d.fr, "n/β": d.fr*d.beta}.get(units)
        if factor is not None and factor <= 0:
            units, factor = "Hz", None
        self.scale = 1/factor if factor is not None else axis_scale(d.result.config.physical, units)
        self.points = {}
        self.paint_chart(self.fft, units, False)
        self.paint_chart(self.edge, units, True)

        if d.options.fit.norm == "Manual":
            with Q.QSignalBlocker(self.region):
                self.region.setRegion(np.array(d.options.fit.manual)*self.scale)
            self.fft.addItem(self.region, ignoreBounds=True)
        below, above = neighbors(d)
        mph = lambda hz: number(d.result.speed_at(hz)/MPH, ".2f")
        self.details.setText(
            f"Far-field edge {d.edge_hz:,.1f} Hz  ·  {mph(d.edge_hz)} mph    |    "
            f"Brackets {mph(below)} and {mph(above)} mph    |    Spacing {mph(o.spacing)} mph\n"
            "Solid dots are observations. Open diamonds are predictions. Dotted curves interpolate. "
            "Power = |C|². Field units are uncalibrated. ADC and IF are in V.")

    def paint_chart(self, chart, units, edge):
        d = self.data
        o, options = d.observed, d.options
        ref = reference(d)
        enabled = lambda name: name in self.legend and self.legend[name].isChecked()
        collapse = edge and enabled("Collapse")
        signed = not edge and enabled("Signed")
        normalized = collapse or self.quantity.currentIndex() >= 2
        power = not collapse and self.quantity.currentIndex() in (1, 3)
        log = not collapse and self.display.log.isChecked()
        zoom = edge or self.zoom.isChecked()
        self.points[chart] = []
        chart.clear()
        if normalized and not (np.isfinite(ref) and ref > 0):
            chart.setTitle("No usable reference amplitude · try another normalization", color=ORANGE)
            return
        if collapse and (d.fr <= 0 or d.beta <= 0):
            chart.setTitle("Scaled transition requires nonzero RPM and β", color=ORANGE)
            return

        width = d.fr * np.cbrt(d.beta)
        span = max(3*width, 3*o.spacing if np.isfinite(o.spacing) else 0., 4*d.spectrum.spacing)
        x0 = d.edge_hz if collapse else 0.
        scale = 1/width if collapse else self.scale
        xvalue = lambda f: (f-x0)*scale
        def yvalue(a):
            mag = a/ref if normalized else a
            if log:
                return decibels(mag)
            return mag**2 if power else mag
        title = "Falling edge" if edge else "Fourier magnitudes"
        source = f"Window #{options.frame+1}" if options.passage else options.source
        chart.setTitle(f"{title}   /   {source}   ·   {self.method.currentText()}   ·   "
                       f"β {d.beta:.3f}   ·   true shaft {d.fr:.3f} Hz", color="#ddeaf8", size="10pt")
        chart.setLabel("bottom", "(n − β) / β^(1/3)" if collapse else units)
        ytitle = "Power" if power else "Amplitude"
        if normalized:
            ytitle += " / reference" + ("²" if power else "")
        chart.setLabel("left", ytitle + (" · dB" if log else ""))
        peak, right = -np.inf, d.edge_hz
        left = max(0., d.edge_hz-span) if zoom else 0.
        floor = -120 if log else 0

        def trace(key, hz, mag, symbol=None, style=Q.Qt.SolidLine):
            nonlocal peak, right
            if not enabled(key):
                return
            name, color, _ = self.traces[key]
            if key.startswith("Window "):
                name = self.legend[key].text()
            hz, mag = np.asarray(hz), np.asarray(mag)
            if not hz.size or hz.size != mag.size:
                return
            keep = np.isfinite(mag) & np.isfinite(hz) & (hz != 0)
            if not signed:
                keep &= hz > 0
            if zoom:
                keep &= (hz >= left) & (hz <= d.edge_hz+span)
            hz, mag = hz[keep], mag[keep]
            if not hz.size:
                return
            x, y = xvalue(hz), yvalue(mag)
            self.points[chart].append((name, x, y, hz, mag))
            peak, right = max(peak, y.max()), max(right, hz.max())
            bars = self.display.bars.isChecked() and len(x) >= 2 and style == Q.Qt.SolidLine
            if bars and (not symbol or key == "Measured"):
                self.display.trace(chart, x, y, color, floor, overlay=key != "ADC")
            if symbol:
                chart.plot(x, y, pen=None, symbol=symbol, symbolPen=color, symbolSize=8 if key == "Fit" else 6,
                           symbolBrush=color if key == "Measured" else None)
            elif not bars:
                chart.plot(x, y, pen=pg.mkPen(color, style=style, width=1.5))

        for j,window in enumerate(self.windows):
            key = f"Window {j+1}"
            f, a = window.spectrum.hz, fft_coeff(window.spectrum, window.options.frame)
            if signed and not window.spectrum.iq:
                f, a = np.r_[-f[:0:-1], f], np.r_[a[:0:-1], a]
            trace(key, f, a)
        for key in ("ADC", "Analog IF", "Analytical ADC"):
            if enabled(key):
                spectrum = d.spectra[key]
                f, a = spectrum.hz, fft_coeff(spectrum, options.frame)
                if signed and not spectrum.iq:
                    f, a = np.r_[-f[:0:-1], f], np.r_[a[:0:-1], a]
                trace(key, f, a)
        for i, (key, coeff) in enumerate(d.series.items()):
            if key not in TRACES or key == "Airy":
                continue
            trace(key, d.orders*d.fr, np.abs(coeff), ("t", "s", "+", "x", "t1")[i%5])
        if enabled("Airy") and width > 0:
            # Local continuation of the uniform blade at surviving orders.
            # Never treat this curve as extra harmonic evidence.
            z = np.linspace(-4, 4, 300)
            coeff = {"Total": 1/d.beta, "Per meter": d.result.mesh.radius/d.beta,
                     "Dimensionless": 1.}[options.profile.normalization]
            trace("Airy", d.edge_hz+z*width/np.cbrt(2.), np.abs(bm.airy_edge(z))*coeff*options.profile.count, style=DASH)
            trace("Airy", d.orders*d.fr, np.abs(d.series["Airy"]), "x")
        method = self.method.currentText()
        fit = d.fits[method]
        crossing = d.fits["Crossing"]
        trace("Interpolated", crossing.curve_hz, crossing.curve_magnitude, style=DOT)
        # The model is discrete too. Interpolate predictions only for
        # display, and avoid smearing alternating real-mixer nulls into a
        # fictitious smooth envelope. The logistic control is continuous.
        if method == "Empirical":
            trace("Fit", fit.curve_hz, fit.curve_magnitude, style=DASH)
        elif (enabled("Fit") and method not in ("Coherent", "Crossing") and
              options.fit.observation != "Real mixer" and len(fit.indices) >= 2):
            f, p = o.hz[fit.indices], fit.predicted[fit.indices]
            if np.isfinite(p).all():
                grid = np.linspace(f[0], f[-1], 161)
                trace("Fit", grid, PchipInterpolator(f, p)(grid), style=DASH)
        trace("Fit", o.hz, fit.predicted, "d")
        trace("Measured", o.hz, o.amplitude, "o")

        def line(key, val, vertical=True, style=DASH, label=None):
            if not enabled(key) or val is None or not np.isfinite(val):
                return
            color = TRACES[key][1]
            coordinate = xvalue(val) if vertical else yvalue(val)
            guide = pg.InfiniteLine(pos=coordinate, angle=90 if vertical else 0,
                                    pen=pg.mkPen(color, style=style, width=1.4), movable=False)
            guide.setToolTip(f"{label or TRACES[key][0]}   ·   {val:.6g}" + (" Hz" if vertical else ""))
            chart.addItem(guide, ignoreBounds=True)

        line("Truth", d.edge_hz)
        if abs(d.result.tip_hz-d.edge_hz) > .01:
            line("Truth", d.result.tip_hz, style=DOT, label="Geometric ray limit")
        for hz in neighbors(d):
            line("Neighbors", hz, style=DOT)
        for key in ("Crossing", "Bessel", "Airy"):
            line("Airy edge" if key == "Airy" else key, d.fits[key].hz,
                 style=Q.Qt.SolidLine if key == "Crossing" else DASH)
        line("Noise", o.noise, False, DOT)
        line("Reference", ref, False)
        line("Threshold", options.fit.ratio*ref, False)
        # Fixed detector operates on peak volts, including both conjugate lines.
        threshold = 10**(d.result.config.detection.fixed_db/20)
        line("Fixed", threshold if d.result.spectrum.iq else threshold/2, False)
        if enabled("Legacy"):
            for name in d.result.estimates:
                speed = d.result.measured_speed(name)
                if speed is not None:
                    line("Legacy", speed/d.result.speed_at(1.), style=DOT, label=name)
        if zoom:
            right = d.edge_hz + span
        elif signed:
            left = -right
        if not np.isfinite(peak):
            peak = 0. if log else 1.
        if not log and peak <= 0:
            peak = 1e-9
        chart.setXRange(xvalue(left), xvalue(max(right, left+1e-6)), padding=.012)
        chart.setYRange(min(peak-40, floor) if log else 0., peak+4 if log else 1.09*peak, padding=.01)


class FitSummary(W.QWidget):
    """Right side of the instrument. Keep rejected candidates visibly separate."""
    def __init__(self):
        super().__init__()
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        self.method = combo(ef.METHODS, "Bessel")
        self.caption = note("Research fits")
        layout.addLayout(row(self.method, None, self.caption))
        self.reading = W.QLabel()
        self.reading.setObjectName("hero")
        self.status = note()
        self.rows = table()
        self.rows.cellClicked.connect(lambda i, _: self.method.setCurrentIndex(i))
        layout.addWidget(self.reading)
        layout.addWidget(self.status)
        layout.addWidget(self.rows, 1)
        layout.addWidget(note("* Rejected candidate. Confidence is model based."))
        self.data = None

    def update_result(self, data):
        self.data = data
        cells = []
        if list(data.fits) != [self.method.itemText(i) for i in range(self.method.count())]:
            with Q.QSignalBlocker(self.method):
                selected = self.method.currentText()
                self.method.clear()
                self.method.addItems(list(data.fits))
                self.method.setCurrentText(selected if selected in data.fits else "Bessel")
        for name in data.fits:
            f = data.fits[name]
            speed = data.speed_mph(f.hz)
            true = data.result.speed/MPH
            delta = abs(speed-true)
            cells.append([name + ("" if f.status == "VALID" else " *"), number(speed, ".2f"),
                          number(delta, ".2f"), number(100*delta/true if true else None, ".1f"),
                          number(f.confidence, ".2f"), f.status.replace("_", " ").capitalize()])
        fill(self.rows, ["Method", "mph", "|Δ|", "|Δ| %", "Conf.", "Result"], cells)
        for i, name in enumerate(data.fits):
            fit = data.fits[name]
            for j in range(self.rows.columnCount()):
                cell = self.rows.item(i, j)
                cell.setToolTip(f"{name} · {fit.status}\n{fit.reason}")
                if j in (0, 5):
                    cell.setForeground(G.QColor(TEAL if fit.status == "VALID" else PINK))
        self.refresh()

    def refresh(self):
        d = self.data
        if d is None or not self.isEnabled():
            return
        fit = d.fits[self.method.currentText()]
        self.caption.setText(f"Window #{d.options.frame+1}" if d.options.passage else
                             ("Oracle" if d.options.oracle else "Blind") + "   /   " + d.options.source)
        valid = fit.status == "VALID"
        reading = (number(d.speed_mph(fit.hz), ".2f") + " mph") if valid else "Indeterminate"
        self.reading.setText(f'<span style="color:{TEAL if valid else PINK}">{reading}</span>'
                             f'   /   {d.result.speed/MPH:.2f} true')
        self.status.setText(f"{fit.status}   ·   {fit.reason}" if fit.reason and fit.reason != fit.status else fit.status)
        self.rows.selectRow(self.method.currentIndex())


class FitPage(W.QWidget):
    def __init__(self):
        super().__init__()
        self.cost = plot("Objective", "β", "Cost")
        self.residual = plot("Residuals", "Harmonic frequency · Hz", "Measured − predicted")
        self.info = note()
        self.params = table()
        self.alternatives = note()
        self.log_cost = W.QCheckBox("Log cost")
        self.log_cost.toggled.connect(lambda on: self.cost.setLogMode(y=on))
        layout = W.QVBoxLayout(self)
        layout.addLayout(row(self.info, self.log_cost))
        layout.addWidget(self.cost, 5)
        layout.addWidget(self.alternatives)
        layout.addWidget(self.residual, 4)
        layout.addWidget(self.params, 4)

    def draw(self, d, name):
        f = d.fits[name]
        obs = d.observed
        objective = {"Crossing": d.options.fit.interpolation, "Embedded": "OLS · amplitude",
                     "Coherent": "Complex least squares"}.get(name, d.options.fit.loss)
        self.info.setText(f"{name}    /    {f.status}    ·    {objective}    ·    "
                          f"{f.evaluations} evaluations    ·    Confidence {f.confidence:.2f}")
        self.cost.clear()
        if len(f.cost_beta):
            self.cost.setTitle(f"{name} objective   /   selected minimum in pink", color=WHITE)
            self.cost.plot(f.cost_beta, f.cost_values, pen=pg.mkPen(TEAL, width=1.5))
            self.cost.plot([f.beta], [f.cost], pen=None, symbol="o", symbolBrush=PINK)
        else:
            self.cost.setTitle("No β search for this result · select Bessel in the right panel", color=GRAY)
        self.cost.enableAutoRange()
        self.residual.clear()
        if np.isfinite(f.predicted).any() and len(f.predicted) == len(obs.hz):
            use = f.indices if len(f.indices) else np.arange(len(obs.hz))
            residual = obs.amplitude[use]-f.predicted[use]
            self.residual.plot(obs.hz[use], residual, pen=None, symbol="o",
                               symbolBrush=[pg.mkBrush(PINK if v < 0 else AMBER) for v in residual])
            self.residual.addLine(y=0., pen=pg.mkPen(GRAY, style=DASH))
            self.residual.setTitle(f"{name} amplitude residuals   /   fitted harmonics", color=WHITE)
        else:
            self.residual.setTitle("No discrete predictions", color=GRAY)
        self.residual.enableAutoRange()
        others = "   ·   ".join(f"{beta:.3g} → {cost:.3g}" for beta, cost in f.alternatives[:6])
        self.alternatives.setText("Alternative minima   /   β → cost     " + (others or "—"))
        expected = f.width_hz/f.width_ratio if f.width_ratio > 0 else np.nan
        freq = obs.spacing/obs.symmetry if obs.symmetry else np.nan
        values = [
            ("Edge · Hz", f.hz, "Projected · mph", d.result.speed_at(f.hz)/MPH, "Corrected · mph", d.speed_mph(f.hz)),
            ("β", f.beta, "Scale", f.scale, "Noise", f.noise),
            ("Phase · °", f.phase/DEG, "Cost", f.cost, "RMS", f.rms),
            ("Used", len(f.indices), "Rejected", f.rejected, "SNR · dB", f.snr_db),
            ("Width · Hz", f.width_hz, "Expected · Hz", expected, "Ratio", f.width_ratio),
            ("Uncertainty · Hz", f.uncertainty_hz, "Uncertainty · β", f.uncertainty_hz/freq if freq > 0 else np.nan, "Correlation", f.correlation),
            ("Threshold", f.threshold, "Fraction", f.fraction, "Sensitivity · Hz", f.sensitivity_hz),
            ("Lag 1", f.residual_lag, "Ratio span · Hz", f.threshold_sensitivity_hz, "Band span · Hz", f.reference_sensitivity_hz),
        ]
        if name == "Coherent":
            values.append(("Origin · °", getattr(f,"angle",np.nan)/DEG, "", None, "", None))
        fill(self.params, ["Quantity", "Value"]*3, [[number(v) if i%2 else v for i, v in enumerate(r)] for r in values])
        self.params.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)
        self.params.setToolTip("Selected harmonic indices from 0   ·   " + str(f.indices)
                               + "\nRatio span perturbs the amplitude ratio by ±0.03."
                               + "\nBand span shifts the normalization band by ±5% of the detected edge.")


class LatticePage(W.QWidget):
    def __init__(self):
        super().__init__()
        layout = W.QVBoxLayout(self)
        self.description = note()
        self.candidates = table()
        self.orders = table()
        self.references = table()
        self.info = W.QPlainTextEdit()
        self.info.setReadOnly(True)
        layout.addWidget(self.description)
        layout.addWidget(note("Candidate lattices", True))
        layout.addWidget(self.candidates, 3)
        layout.addWidget(note("Competing symmetry hypotheses", True))
        layout.addWidget(self.orders, 3)
        layout.addWidget(note("Reference amplitudes and true-edge ratios   /   scoring only", True))
        boxes = W.QHBoxLayout()
        boxes.addWidget(self.references, 5)
        boxes.addWidget(self.info, 4)
        layout.addLayout(boxes, 5)
        layout.addWidget(note("Theoretical scale requires compatible analytical data. The other references use the extracted amplitudes. An unavailable value is shown as —."))

    def draw(self, d):
        o = d.observed
        freq = o.spacing/o.symmetry if o.symmetry else np.nan
        width = freq*np.cbrt(d.fits["Bessel"].beta/2)
        self.description.setText(
            f"{o.status}    ·    Native bin {number(o.bin_hz)} Hz    ·    Main lobe {number(o.lobe_hz)} Hz    ·    "
            f"{number(o.turns)} turns    ·    Stability {number(o.stability)}\n"
            f"Mechanical {number(freq)} Hz    ·    Spacing {number(o.spacing)} Hz    ·    N = {o.symmetry}    ·    "
            f"Airy width {number(width/o.bin_hz if o.bin_hz > 0 else None)} native bins, "
            f"{number(width/o.spacing if o.spacing > 0 else None)} spacings")
        records(self.candidates, o.candidates)
        records(self.orders, d.alternatives)
        rows = []
        for key, value in d.references.items():
            ratio = d.ratios.get(key, np.nan)
            rows.append((key, number(value), number(ratio), number(ratio-1/3)))
        fill(self.references, ["Reference", "Amplitude", "Edge / ref", "Δ from ⅓"], rows)
        self.references.selectRow(list(d.references).index(d.options.fit.norm))
        self.info.setPlainText("\n".join(f"{k.replace('_',' ')}   {number(v) if isinstance(v, float) else v}"
                                          for k, v in d.diagnostics.items()))


class CoefficientModel(Q.QAbstractTableModel):
    """Format on demand. Thousands of signed orders can be present."""
    def __init__(self, parent):
        super().__init__(parent)
        self.columns = {}

    def replace(self, columns):
        self.beginResetModel()
        self.columns = columns
        self.endResetModel()

    def rowCount(self, parent=Q.QModelIndex()):
        return len(next(iter(self.columns.values()), ()))

    def columnCount(self, parent=Q.QModelIndex()):
        return len(self.columns)

    def headerData(self, section, orientation, role):
        if role == Q.Qt.DisplayRole and orientation == Q.Qt.Horizontal:
            return list(self.columns)[section]

    def data(self, index, role):
        if role == Q.Qt.DisplayRole:
            return number(list(self.columns.values())[index.column()][index.row()], ".6g")
        if role == Q.Qt.TextAlignmentRole:
            return Q.Qt.AlignRight | Q.Qt.AlignVCenter


class CoefficientsPage(W.QWidget):
    def __init__(self, windowed=False):
        super().__init__()
        self.data = None
        names = ("Point", "Uniform", "Weighted", "Complex field", "Real mixer", "Analytical real", "Airy")
        self.series = combo([k for k in names if not windowed or k not in ("Complex field","Real mixer")])
        self.series.currentIndexChanged.connect(self.draw)
        layout = W.QVBoxLayout(self)
        layout.addLayout(row(self.series, None, W.QLabel("Signed orders   /   known rotation and β")))
        self.ideal = self.new_table()
        self.measured = self.new_table()
        layout.addWidget(self.ideal, 5)
        layout.addWidget(note("J and B are signed shape functions. Complex coefficients include the selected model’s phase and symmetry. A vanishing odd line is possible even when the corresponding J or B is large."))
        layout.addWidget(note("Extracted harmonics and selected predictions", True))
        layout.addWidget(self.measured, 4)
        layout.addWidget(note("Indices start at zero. Frequencies follow the measured lattice or the chosen oracle. Missing predictions and zero magnitudes in dB appear as —."))

    @staticmethod
    def new_table():
        view = W.QTableView()
        view.setModel(CoefficientModel(view))
        view.verticalHeader().hide()
        view.verticalHeader().setDefaultSectionSize(22)
        view.horizontalHeader().setSectionResizeMode(W.QHeaderView.Stretch)
        view.setSelectionBehavior(W.QTableView.SelectRows)
        view.setShowGrid(False)
        return view

    def draw(self):
        d = self.data
        if d is None:
            return
        n, o = d.orders, d.observed
        def levels(z):
            with np.errstate(divide="ignore"):
                return {"Re": z.real, "Im": z.imag, "|C|": abs(z), "|C|²": abs(z)**2, "dB": 20*np.log10(abs(z))}
        self.ideal.model().replace({
            "n": n, "Hz": n*d.fr, "mph": d.result.speed_at(n*d.fr)/MPH,
            "J(n,β)": jv(n, d.beta), "B(n,β)": bm.integrated(n, d.beta),
            **levels(d.series[self.series.currentText()])})
        edge = min(n.size-1, n.searchsorted(d.beta))
        self.ideal.selectRow(edge)
        self.ideal.scrollTo(self.ideal.model().index(edge, 0), W.QAbstractItemView.PositionAtCenter)

        fit = d.fits[self.method]
        predicted = fit.predicted if fit.predicted.size == o.hz.size else np.full(o.hz.size, np.nan)
        self.measured.model().replace({
            "Index": np.arange(o.hz.size), "Hz": o.hz, "mph": d.result.speed_at(o.hz)/MPH,
            **levels(o.coeff), "Model": predicted, "Residual": o.amplitude-predicted})
        if fit.indices.size:
            self.measured.selectRow(fit.indices[0])
            self.measured.scrollTo(self.measured.model().index(fit.indices[0], 0), W.QAbstractItemView.PositionAtCenter)


class TransitionPage(W.QWidget):
    """Pure shape checks. None of these known parameters feed blind fits."""
    def __init__(self):
        super().__init__()
        self.b = plot("Uniform blade", "Order n", "B(n,n)")
        self.error = plot("Airy transition", "z = (2/β)^(1/3) (n−β)", "Airy − exact")
        self.metric_box = combo(("B(n,n)", "Signed error", "Absolute error", "Relative error", "Absolute error · log-log"))
        self.sample = table()
        self.metric_box.currentIndexChanged.connect(self.replot)
        self.study = None
        layout = W.QVBoxLayout(self)
        layout.addLayout(row(self.metric_box, None, W.QLabel("Coherent uniform radial blade   /   asymptotic check")))
        layout.addWidget(self.b, 4)
        layout.addWidget(self.sample, 3)
        layout.addWidget(self.error, 4)
        layout.addWidget(note("Each curve uses the current radius and elevation. Points are integer orders within |z| ≤ 4. The integrated Airy approximation is local to the transition."))

    def draw(self, data, study):
        self.study = study
        values, rows = study
        fill(self.sample, ["n", "B(n,n)", "B − ⅓", "|Δ|", "Relative error", "Quadrature", "B − quad"], rows)
        self.replot()
        self.error.clear()
        if self.error.getPlotItem().legend is None:
            self.error.addLegend(offset=(-10, 10), brush="#101c2add")
        for carrier, color in zip(bm.CARRIERS, (TEAL, AMBER, PINK, BLUE, LILAC)):
            beta = bm.beta_from(data.result.mesh.radius, C/carrier, data.result.config.physical.elevation)
            if beta > 0:
                values = bm.airy_comparison(beta)
                self.error.plot(values["z"], values["signed"], pen=color, symbol="o", symbolSize=4,
                                symbolBrush=color, symbolPen=None, name=f"{carrier/1e9:g} GHz · β {beta:.2f}")
        self.error.enableAutoRange()

    def replot(self):
        if self.study is None:
            return
        values, _ = self.study
        key = ("b", "signed", "absolute", "relative", "absolute")[self.metric_box.currentIndex()]
        log = self.metric_box.currentIndex() == 4
        self.b.clear()
        self.b.setLogMode(x=log, y=log)
        self.b.setLabel("left", self.metric_box.currentText())
        self.b.plot(values["n"], values[key], pen=pg.mkPen(TEAL, width=1.5))
        if key == "b":
            self.b.addLine(y=1/3, pen=pg.mkPen(AMBER, style=DASH))
        self.b.enableAutoRange()


def transition_study():
    # Independent quadrature at representative orders, including a high
    # order where the asymptotic approximation should be most accurate.
    values = bm.thirds()
    rows = []
    for n in (1, 2, 5, 10, 20, 50, 100, 200, 500, 1000):
        numeric = bm.reference_integral(n, n)
        rows.append([n, *(number(values[key][n-1], ".10g") for key in ("b", "signed", "absolute", "relative")),
                     number(numeric, ".10g"), number(values["b"][n-1]-numeric, ".3g")])
    return values, rows


def convergence(data):
    """Compare numerical refinements over an identical observation and band."""
    from simulation import simulate
    c = data.result.config
    variants = {
        "Original": c,
        "Angles ×2": replace(c, angular=2*c.angular),
        "Mesh step ÷2": replace(c, physical=replace(c.physical, mesh=c.physical.mesh/2)),
        "ADC ×2": replace(c, receiver=replace(c.receiver, rate=2*c.receiver.rate),
                          dsp=replace(c.dsp, size=2*c.dsp.size)),
    }
    curves = {}
    for label, config in variants.items():
        try:
            r = data.result if label == "Original" else simulate(config)
            fft = r.spectrum
            # The same positive band across all refinements. For a real
            # measurement the negative lines contain exactly the same power.
            use = (fft.hz > 0) & (fft.hz < data.result.nyquist)
            curves[label] = fft.hz[use], fft_coeff(fft, data.options.frame)[use]
        except ValueError as exc:
            curves[label] = str(exc)
    return data, curves


class TailsPage(W.QWidget):
    run = Q.Signal(object)

    def __init__(self):
        super().__init__()
        self.start = W.QPushButton("Check convergence")
        self.start.clicked.connect(self.launch)
        self.display = SpectrumStyle(log=True)
        self.display.changed.connect(self.draw)
        self.curves = None
        self.running = False
        self.summary = table()
        self.spectrum = plot("ADC convergence", "Frequency · Hz", "Magnitude · dB")
        self.spectrum.addLegend(brush="#101c2add")
        layout = W.QVBoxLayout(self)
        layout.addWidget(note("Separate the tails", True))
        layout.addWidget(note(
            "Start with Point for intrinsic sidebands. Compare Complex field to see geometry, visibility and interference. "
            "Compare Real mixer with Analog IF and ADC FFT to see receiver effects. Use the left panel to vary occlusion, "
            "window, sampling and noise. Sharp visibility changes can create high frequencies even in a noiseless field."))
        layout.addLayout(row(self.start, None, self.display))
        layout.addWidget(self.spectrum, 5)
        layout.addWidget(self.summary, 2)
        layout.addWidget(note(
            "Each refinement changes one discretization. Doubling the ADC also doubles the FFT size to hold duration fixed. "
            "The tail fraction uses positive bins above the physical geometry limit, below the original Nyquist. "
            "A changed noise realization or mesh can also change the spectrum."))

    def launch(self):
        self.running = True
        self.start.setText("Computing…")
        self.start.setEnabled(False)
        self.run.emit(self.data)

    def update_result(self, data):
        if getattr(self, "data", None) is not data:
            self.data = data
            self.curves = None
            self.spectrum.clear()
            self.summary.setRowCount(0)
        self.start.setEnabled(not self.running)

    def completed(self, value):
        self.running = False
        self.start.setEnabled(True)
        self.start.setText("Check convergence")
        if value is not None and value[0] is self.data:
            self.curves = value[1]
            self.draw()

    def draw(self):
        if not self.curves:
            return
        self.spectrum.clear()
        self.spectrum.setLabel("left", "Magnitude · dB re 1 V" if self.display.log.isChecked() else "Magnitude · V")
        limit = self.data.result.tip_hz
        self.spectrum.addLine(x=limit, pen=pg.mkPen(WHITE, style=DASH))
        rows = []
        for (name, value), color in zip(self.curves.items(), (TEAL, AMBER, PINK, BLUE)):
            if isinstance(value, str):
                rows.append([name, "—", value])
                continue
            hz, mag = value
            item = self.display.trace(self.spectrum, hz, self.display.amplitude(mag), color, -150., overlay=True)
            self.spectrum.getPlotItem().legend.addItem(item, name)
            above = hz > limit
            frac = np.sum(mag[above]**2)/np.sum(mag**2) if above.any() and mag.any() else np.nan
            rows.append([name, number(frac, ".4%"), number(np.max(mag[above]) if above.any() else None)])
        fill(self.summary, ["Refinement", "Tail / AC power", "Largest tail coefficient · V"], rows)
        self.spectrum.enableAutoRange()


class BesselView(W.QWidget):
    changed = Q.Signal()
    save = Q.Signal(object)

    def __init__(self, windows=None):
        super().__init__()
        self.windows = windows
        windowed = windows is not None
        self.data = None
        self.study = None
        self.delay = Q.QTimer(self)
        self.delay.setSingleShot(True)
        self.delay.timeout.connect(self.changed.emit)
        self.panel = FitSummary()
        self.tabs = W.QTabWidget()
        self.settings = s = Settings(windowed)
        self.spectrum = SpectrumPage(self.panel.method, windowed)
        self.spectrum.manual.connect(self.set_manual)
        self.fit = FitPage()
        self.lattice = LatticePage()
        self.coefficients = CoefficientsPage(windowed)
        self.transition = TransitionPage()
        self.tails = None if windowed else TailsPage()
        self.sweep = SweepView(windowed)
        self.tabs.addTab(self.spectrum, "Edge")
        self.tabs.addTab(self.settings, "Settings")
        self.tabs.addTab(self.fit, "Residuals && cost")
        self.tabs.addTab(self.lattice, "Lattice && references")
        self.tabs.addTab(self.coefficients, "Coefficients")
        self.tabs.addTab(self.transition, "Bessel && Airy")
        if self.tails is not None:
            self.tabs.addTab(self.tails, "Tails")
        self.tabs.addTab(self.sweep, "All windows" if windowed else "One-Third Rule Sweep")
        self.tabs.tabBar().setStyleSheet("QTabBar::tab { padding: 6px 9px; }")
        self.export = W.QPushButton("CSV + JSON")
        self.export.clicked.connect(lambda: self.save.emit(self.data))
        self.status = note()
        self.status.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 4, 0, 0)
        if windowed:
            self.first = spin(1,1)
            self.first.valueChanged.connect(self.move_first)
            self.pick = W.QButtonGroup(self)
            self.selection = 0
            buttons = []
            for j, color in enumerate((TEAL,AMBER,BLUE)):
                button = W.QPushButton(f"#{j+1}")
                button.setCheckable(True)
                button.setChecked(j==0)
                button.setStyleSheet(f"QPushButton {{color:{color};}} QPushButton:checked {{background:{color}; color:#0b1421;}}")
                self.pick.addButton(button,j)
                buttons.append(button)
            self.pick.idClicked.connect(self.select_window)
            self.pick.setExclusive(True)
            self.summary = W.QLabel()
            self.summary.setObjectName("subtle")
            self.summary.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
            self.first.setMaximumWidth(85)
            layout.addLayout(row(W.QLabel("First window"), self.first, *buttons))
            source = []
        else:
            source = [s.source,s.oracle]
        controls = row(*source, W.QLabel("N"), s.symmetry, s.extraction,
                       W.QLabel("Reference"), s.norm, self.summary if windowed else None, self.export)
        if windowed:
            controls.setStretch(controls.indexOf(self.summary), 1)
        layout.addLayout(controls)
        layout.addWidget(self.tabs, 1)
        layout.addWidget(self.status)
        self.panel.method.currentTextChanged.connect(self.redraw)
        self.tabs.currentChanged.connect(self.redraw)
        s.changed.connect(self.schedule)
        self.busy()

    def busy(self, message="Analyzing…"):
        self.status.setText(message)
        self.status.setStyleSheet(f"color:{AMBER};")
        self.export.setEnabled(False)
        if self.tails is not None:
            self.tails.setEnabled(False)
        else:
            for button in self.pick.buttons():
                button.setEnabled(False)
        self.panel.setEnabled(False)
        self.panel.reading.setText("Previous result" if self.data is not None else "Waiting for signal…")
        if not self.sweep.worker:
            self.sweep.start.setEnabled(False)

    def schedule(self):
        self.delay.start(150)
        self.changed.emit()  # invalidate in-flight fits immediately

    def set_manual(self, lo, hi):
        self.settings.fields["fit.manual.0"][0].setValue(lo)
        self.settings.fields["fit.manual.1"][0].setValue(hi)

    def load_options(self, options):
        with Q.QSignalBlocker(self.settings):
            if self.windows is None:
                self.settings.frame.setMaximum(max(options.frame, self.settings.frame.maximum()))
            else:
                p = options.passage
                with Q.QSignalBlocker(self.windows):
                    self.windows.manual.setValue(p.manual)
                    self.windows.pad.setCurrentText(str(p.pad))
                    self.windows.periods.setCurrentText(f"{p.periods:g}")
                    self.windows.subtract.setChecked(p.subtract)
                self.pending_frame = options.frame
            self.settings.load(options)
        self.delay.stop()
        self.tabs.setCurrentWidget(self.spectrum)

    def move_first(self, first):
        # WindowView also owns a slider. Suppress its redraw while hidden.
        with Q.QSignalBlocker(self.windows.first), Q.QSignalBlocker(self.windows.slider):
            self.windows.first.setValue(first)
            self.windows.slider.setValue(first)
        self.schedule()

    def window_task(self, result, options):
        source = self.windows.task(result)
        first = self.windows.first.value()-1
        requested = getattr(self,"pending_frame",None)
        options = replace(options,passage=self.windows.snapshot())
        study = self.study
        cached = self.spectrum.windows

        def run():
            data = source()
            if isinstance(data,str):
                return "Window FFTs ×2 · " + data
            start = min(first if requested is None else requested,len(data.starts)-3)
            # A frame's result is independent of the other two. Reuse
            # overlapping fits when stepping by one through a capture.
            previous = {a.options:a for a in cached if a.spectrum is data.spectrum}
            frames = []
            for index in range(start,start+3):
                opts = replace(options,frame=index)
                frames.append(previous.get(opts) or analyze(result,opts,passage=data))
            return (data,frames), study or transition_study()
        return run

    def select_window(self, index):
        self.selection = index
        self.pick.button(index).setChecked(True)
        self.data = self.spectrum.windows[index]
        self.present()

    def task(self, result):
        # Snapshot widgets before entering the same worker queue used by
        # the window, crossing and chirp pages. Do no Qt work in the job.
        if self.windows is None:
            with Q.QSignalBlocker(self.settings.frame):
                self.settings.frame.setMaximum(len(result.spectrum.frames)-1)
        try:
            options = self.settings.options()
        except ValueError as exc:
            return partial(str, exc)
        if self.windows is not None:
            return self.window_task(result,options)
        self.sweep.set_inputs(result.config, options)
        if self.data is not None and self.data.result is result and self.data.options == options:
            cached = self.data, self.study
            return lambda: cached
        study = self.study
        def run():
            try:
                return analyze(result, options), study or transition_study()
            except ValueError as exc:
                return str(exc)
        return run

    def set_result(self, result, value):
        if isinstance(value, str):
            self.busy("Check parameters   /   " + value)
            if self.windows is not None:
                self.data = self.spectrum.data = self.panel.data = None
                self.spectrum.windows = ()
                self.spectrum.fft.clear()
                self.spectrum.edge.clear()
                self.panel.rows.setRowCount(0)
                self.panel.reading.setText("Indeterminate")
                self.panel.status.setText(value)
                self.summary.setText("No usable windows")
                for button in self.pick.buttons():
                    button.setText("—")
            return
        if self.windows is not None:
            (capture,frames), self.study = value
            self.windows.remember(result,capture)
            first = frames[0].options.frame
            with Q.QSignalBlocker(self.first):
                self.first.setRange(1,len(capture.starts)-2)
                self.first.setValue(first+1)
            with Q.QSignalBlocker(self.windows.first), Q.QSignalBlocker(self.windows.slider):
                self.windows.first.setValue(first+1)
                self.windows.slider.setValue(first+1)
            self.spectrum.windows = frames
            self.sweep.set_inputs(result.config,frames[0].options, capture=capture, result=result)
            if getattr(self,"pending_frame",None) is not None:
                self.selection = min(2, self.pending_frame-first)
                self.pending_frame = None
            for j,d in enumerate(frames):
                self.pick.button(j).setEnabled(True)
                self.spectrum.legend[f"Window {j+1}"].setText(f"FFT #{d.options.frame+1}")
            self.select_window(self.selection)
            return
        self.data, self.study = value
        self.present()

    def present(self):
        d = self.data
        self.spectrum.update_result(d)
        self.panel.setEnabled(True)
        self.panel.update_result(d)
        if self.tails is not None:
            self.tails.setEnabled(True)
            self.tails.update_result(d)
        self.sweep.start.setEnabled(True)
        self.export.setEnabled(True)
        mode = "Oracle · known rotation and symmetry" if d.options.oracle else "Blind · truth used for display and scoring"
        if d.diagnostics["exact"]:
            mode = "Oracle · exact harmonic coefficients"
        if d.options.source in ("ADC","Analog IF","Analytical ADC") and not d.result.config.receiver.practical:
            mode += " · ideal receiver bypasses ADC"
        if d.options.passage:
            mode = f"Window FFTs ×2 · {d.diagnostics['spacing_source']} spacing"
        warnings = []
        for key, message in (("aliased", "Edge above ADC Nyquist"),
                             ("filter_limited", "Edge above low-pass cutoff"),
                             ("angular_warning", "Check angular convergence")):
            if d.diagnostics[key]:
                warnings.append(message)
        self.status.setStyleSheet(f"color:{ORANGE};" if warnings else "")
        label = f"Window #{d.options.frame+1}" if d.options.passage else f"Frame {d.options.frame}"
        self.status.setText(f"{mode}    /    Extraction {d.observed.status}    ·    {label}    ·    "
                            f"True tip {d.result.speed/MPH:.2f} mph    ·    " +
                            (" · ".join(warnings) or "Hypothesis under test"))
        self.redraw()

    def redraw(self):
        d = self.data
        if d is None:
            return
        self.panel.refresh()
        if self.windows is not None:
            method = self.panel.method.currentText()
            for j,a in enumerate(self.spectrum.windows):
                fit = a.fits.get(method)
                speed = f"{a.speed_mph(fit.hz):.2f} mph" if fit and fit.status=="VALID" else "—"
                button = self.pick.button(j)
                button.setText(f"#{a.options.frame+1}   {speed}")
                button.setToolTip(f"{method} · {fit.status if fit else a.observed.status}")
            p = d.options.passage
            start, size = d.diagnostics["start_sample"],d.diagnostics["size_samples"]
            self.summary.setText(f"  {start}–{start+size-1}  ·  {d.observed.spacing:.2f} Hz  ·  "
                                 f"{p.periods:g} periods  ·  pad ×{p.pad}" + ("  ·  f₀ removed" if p.subtract else ""))
            self.summary.setToolTip(self.summary.text()+"\nEdit the spacing and FFT settings in Window FFTs ×2.")
        current = self.tabs.currentWidget()
        if current is self.spectrum:
            self.spectrum.draw()
        elif current is self.fit:
            self.fit.draw(d, self.panel.method.currentText())
        elif current is self.lattice:
            self.lattice.draw(d)
        elif current is self.coefficients:
            self.coefficients.data = d
            self.coefficients.method = self.panel.method.currentText()
            self.coefficients.draw()
        elif current is self.transition:
            self.transition.draw(d, self.study)

    def charts(self):
        plots = [chart for chart in self.tabs.currentWidget().findChildren(pg.PlotWidget) if chart.isVisible()]
        return {f"{i} · " + (chart.getPlotItem().titleLabel.text.split("   /   ")[0] or "Plot"): chart
                for i, chart in enumerate(plots, 1)}
