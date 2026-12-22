"""Qt editors for immutable settings. Conversions to SI happen at this boundary."""
from dataclasses import replace
import math

from PySide6 import QtCore as Q, QtWidgets as W
from config import Config, MPH
from resets import with_reset
import dsp
import dual_rate

DEG = math.pi / 180


class Controls(W.QWidget):
    changed = Q.Signal(bool)  # True requests a debounced preview

    def __init__(self):
        super().__init__()
        self.base = Config()
        self.swept_radius = self.base.physical.diameter/2
        self.editors = {}
        self.units = {}
        self.setObjectName("controls")
        self.setMinimumWidth(280)
        self.setMaximumWidth(360)
        layout = W.QVBoxLayout(self)
        layout.setSpacing(9)
        self.percent = W.QLabel()
        self.percent.setObjectName("accent")
        layout.addWidget(self.percent)
        self.slider = W.QSlider(Q.Qt.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.setValue(round(self.base.physical.tooth*1000))
        self.slider.setPageStep(50)
        self.slider.valueChanged.connect(self._tooth)
        self.slider.sliderReleased.connect(lambda: self.changed.emit(False))
        layout.addLayout(with_reset(self.slider, lambda: self.slider.setValue(round(Config().physical.tooth*1000)),
                                    f"{self.base.physical.tooth*100:g}%"))
        self._tooth()
        row = W.QHBoxLayout()
        row.setSpacing(2)
        for percent in (0, 1, 5, 10, 25, 50, 75, 100):
            button = W.QPushButton(str(percent))
            button.setObjectName("quick")
            button.clicked.connect(lambda _, v=percent: self.slider.setValue(10 * v))
            row.addWidget(button)
        layout.addLayout(row)
        self.dimensions = W.QLabel("Building exterior mesh…")
        self.dimensions.setObjectName("subtle")
        layout.addWidget(self.dimensions)
        self.section = W.QComboBox()
        self.section.setObjectName("section")
        self.stack = W.QStackedWidget()
        layout.addWidget(self.section)
        layout.addWidget(self.stack, 1)
        self.section.currentIndexChanged.connect(self.stack.setCurrentIndex)
        self._geometry()
        self._surface()
        self._radar()
        self._receiver()
        self._analysis()
        self._detection()
        self._constraints()

    def _tooth(self):
        self.percent.setText(f"TOOTH FRACTION     {self.slider.value()/10:.1f}%")
        self.changed.emit(self.slider.isSliderDown())

    def _page(self, title):
        self.section.addItem(title)
        scroll = W.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(W.QFrame.NoFrame)
        inner = W.QWidget()
        self.form = W.QFormLayout(inner)
        self.form.setContentsMargins(0, 6, 6, 4)
        self.form.setVerticalSpacing(8)
        self.form.setFieldGrowthPolicy(W.QFormLayout.AllNonFixedFieldsGrow)
        scroll.setWidget(inner)
        self.stack.addWidget(scroll)

    def _note(self, text):
        note = W.QLabel(text)
        note.setObjectName("subtle")
        note.setWordWrap(True)
        self.form.addRow(note)

    def _add(self, key, label, low=None, high=None, decimals=0, unit=1., choices=None, step=None):
        """key is the dataclass path. unit is SI per displayed unit."""
        parent, _, name = key.rpartition(".")
        obj = getattr(self.base, parent) if parent else self.base
        default = getattr(obj, name)
        if choices:
            editor = W.QComboBox()
            for value, text in choices:
                editor.addItem(str(text), value)
            editor.setCurrentIndex(editor.findData(default))
            read = editor.currentData
            signal = editor.currentIndexChanged
        elif isinstance(default, bool):
            editor = W.QCheckBox()
            editor.setChecked(default)
            read = editor.isChecked
            signal = editor.toggled
        else:
            editor = W.QDoubleSpinBox()
            editor.setDecimals(decimals)
            editor.setRange(low, high)
            editor.setSingleStep(step or min(1, max(10**-decimals, (high-low)/100)))
            drag_steps = {"rpm": 250, "speed": 5, "receiver.rate": 1000,
                          "receiver.lowpass": 250, "receiver.interference_hz": 100,
                          "detection.min_hz": 10, "detection.max_hz": 250,
                          "duration": 10, "physical.diameter": 5}
            if key in drag_steps:
                editor.setProperty("dragStep", drag_steps[key])
            editor.setValue((default or 0) / unit)
            if key == "rpm" and default is None:
                # RPM is derived at startup. Restore that initial reading
                # when the operator has explicitly chosen to hold RPM.
                editor.setValue(60*self.base.speed/(math.pi*self.base.physical.diameter))
            editor.setKeyboardTracking(False)
            read = lambda: int(editor.value()) if type(default) is int else editor.value() * unit
            signal = editor.valueChanged
        editor.setMinimumWidth(90)
        editor.setFocusPolicy(Q.Qt.StrongFocus)
        editor.installEventFilter(self)
        self.form.addRow(label, with_reset(editor))
        self.editors[key] = editor, read
        self.units[key] = unit
        signal.connect(self._update)
        return editor

    def eventFilter(self, obj, event):
        # Scroll over a long form without inadvertently tuning every dial.
        if event.type() == Q.QEvent.Wheel and not obj.hasFocus():
            event.ignore()
            return True
        return super().eventFilter(obj, event)

    def _geometry(self):
        self._page("Target & rotation")
        add = self._add
        self.hold = W.QComboBox()
        self.hold.addItems(["Tip speed", "RPM"])
        self.form.addRow("Hold constant", with_reset(self.hold))
        self.speed = add("speed", "Tip speed · mph", 0, 3000, 2, MPH)
        self.rpm = add("rpm", "Rotation · rpm", 0, 1e6, 1)
        self.hold.currentIndexChanged.connect(self._update)
        self.diameter = add("physical.diameter", "Diameter · mm", 25, 600, 2, .001)
        self.bar_width = add("physical.width", "Bar width · mm", .1, 350, 2, .001)
        add("physical.normalized", "Core radius", choices=[(True, "Normalized"), (False, "Literal")])
        add("physical.teeth", "Weapon", choices=[(1, "1 · Half weapon"), (2, "2 · Full bar"), (4, "4 · Cross"),
                                                (3, "3 · Triad"), (5, "5 · Five"), (6, "6 · Six")])
        add("acceleration", "Acceleration · rad/s²", -10000, 10000, 2)
        add("initial", "Start angle · °", 0, 360, 1, DEG)
        add("clockwise", "Clockwise")
        add("physical.mesh", "Mesh · mm", .1, 5, 2, .001, step=.1)
        add("angular", "Angles / turn", choices=[(n, n) for n in (1024, 2048, 4096, 8192, 16384, 32768)])
        add("interpolation", "Interpolation", choices=[("linear", "Linear"), ("cubic", "Periodic cubic")])
        self._note("At fixed tip speed, RPM follows the largest actual radius. Literal mode can reach a bar before 100%.")
        self._note("Drag values horizontally. Shift for fine adjustment, Ctrl for coarse. Half weapon keeps the hub and one tooth, ending at a half bar.")

    def _surface(self):
        self._page("Scattering & visibility")
        add = self._add
        add("physical.occlusion", "Self-occlusion")
        add("physical.weighting", "Perimeter", choices=[(k,k) for k in ("Front","Uniform","Both sides")])
        add("physical.reflectivity", "Reflectivity", 0, 5, 3, step=.1)
        add("physical.roughness", "Rough RMS · mm", 0, 2, 3, .001, step=.01)
        add("physical.correlation", "Correlation · mm", .5, 50, 2, .001)
        add("physical.seed", "Surface seed", 0, 999999)
        add("physical.diffuse", "Diffuse RMS", 0, 10, 3, step=.01)
        add("physical.edge", "Edge length · mm", 0, 100, 3, .001, step=.1)
        self._note("Zero disables each effect independently. Edge and point strengths are equivalent scattering lengths.")
        add("physical.point_strength", "Point length · mm", 0, 100, 3, .001, step=.1)
        add("physical.point_phase", "Point phase · °", 0, 360, 1, DEG)
        add("physical.point_x", "Point X · mm", -250, 250, 2, .001)
        add("physical.point_y", "Point Y · mm", -250, 250, 2, .001)
        self._note("The ideal marker sits above the metal and can extend the swept radius. Set reflectivity to zero to isolate it.")

    def _radar(self):
        self._page("Radar & propagation")
        add = self._add
        add("physical.distance", "Slant range · m", .02, 500, 3, step=.1)
        add("physical.elevation", "Elevation · °", -90, 90, 1, DEG, step=1)
        self._note("0° is level with the rotor. Positive looks down. Range stays fixed before X offset. Doppler readings are uncompensated.")
        # The model stores target displacement relative to the radar. Show
        # the opposite sign here so moving Radar X right moves the antenna right.
        self.radar_x = add("physical.offset", "Radar X · mm", -20000, 20000, 1, -.001, step=1)
        self.pointing = add("physical.pointing", "Pointing · °", -180, 180, 3, DEG, step=.01)
        aim = W.QHBoxLayout()
        self.aim_buttons = []
        for side, text in enumerate(("Left tip", "Shaft", "Right tip"), -1):
            button = W.QPushButton(text)
            button.setObjectName("quick")
            button.clicked.connect(lambda _, s=side: self.aim_at(s))
            self.aim_buttons.append(button)
            aim.addWidget(button)
        self.form.addRow(aim)
        self.beamwidth = add("physical.beamwidth", "HPBW · °", 0, 360, 3, DEG, step=.01)
        self._note("Tip buttons set azimuth tangent to the swept circle once. Positive angles turn left. HPBW 0° is isotropic. Try 0.5° for a narrow beam experiment.")
        add("physical.baseline", "TX–RX gap · mm", 0, 500, 1, .001)
        add("physical.carrier", "Carrier · GHz", .5, 150, 6, 1e9, step=.025)
        add("physical.carrier_ppm", "Carrier error · ppm", -50000, 50000, 1)
        add("receiver.phase", "Mixer phase · °", 0, 360, 1, DEG)
        add("receiver.iq", "Receiver", choices=[(False, "HB100 · real"), (True, "Ideal I/Q")])
        self._note("I/Q is a comparison receiver. The HB100 has only one real output. A zero antenna gap selects monostatic propagation.")

    def aim_at(self, side):
        p = self.config().physical
        distance = math.hypot(p.offset, p.ground_distance)
        if side and distance <= self.swept_radius:
            return
        # In the horizontal plane, sin(angle from shaft) = radius / range.
        angle = math.atan2(-p.offset, p.ground_distance)
        if side:
            angle -= side * math.asin(self.swept_radius / distance)
        self.pointing.setValue(math.degrees(angle))

    def _receiver(self):
        self._page("Receiver & ADC")
        add = self._add
        self.practical = add("receiver.practical", "Model", choices=[(False, "Ideal"), (True, "Practical")])
        add("receiver.gain", "Gain · V / field", 0, 1e6, 3)
        add("receiver.rate", "ADC rate · Hz", 1000, 500000, step=1000)
        add("receiver.clock_ppm", "Clock error · ppm", -50000, 50000, 1)
        add("receiver.full_scale", "Full scale · V", .01, 100, 3, step=.1)
        self._note("Practical model only below. These values are illustrative. Noise and interference precede gain.")
        self.chain = [
            add("receiver.bits", "ADC bits", 1, 16),
            add("receiver.bias", "Bias · V", -10, 100, 4, step=.1),
            add("receiver.leakage", "Leakage · mV", -1000, 1000, 4, .001),
            add("receiver.noise", "RMS noise · µV", 0, 1e6, 2, 1e-6),
            add("receiver.seed", "Noise seed", 0, 999999),
            add("receiver.oversample", "Oversampling", choices=[(i, f"{i}×") for i in (1, 2, 4, 8, 16)]),
            add("receiver.highpass", "High-pass · Hz", 0, 500000),
            add("receiver.lowpass", "Low-pass · Hz", 0, 500000, step=100),
            add("receiver.order", "Filter order", 1, 8),
            add("receiver.mains", "60 Hz · mV", 0, 1000, 4, .001, step=.1),
            add("receiver.interference", "Tone · mV", 0, 1000, 4, .001, step=.1),
            add("receiver.interference_hz", "Tone · Hz", 0, 500000, 2)]
        self._note("0 Hz bypasses a filter. Use at least 2× oversampling for the low-pass.")

    def _analysis(self):
        self._page("Capture & FFT")
        add = self._add
        add("duration", "Duration · ms", 1, 5000, 3, .001, step=50)
        add("dsp.size", "FFT size", choices=[(2**i, 2**i) for i in range(7, 15)])
        add("dsp.window", "Window", choices=dsp.WINDOW_NAMES.items())
        add("dsp.kaiser_beta", "Kaiser β", 0, 30, 2)
        add("dsp.overlap", "Overlap · %", 0, 90, 0, .01, step=5)
        add("dsp.pad", "Zero padding", choices=[(i, f"{i}×") for i in (1, 2, 4, 8)])
        add("dsp.remove_dc", "Remove DC")
        self._note("The capture grows to fit one FFT if needed. Padding densifies the displayed grid. Bin spacing alone cannot predict resolution or accuracy.")
        self._note("The main spectrum uses the first complete window. The spectrogram shows all windows.")

    def _detection(self):
        self._page("Detection & validity")
        add = self._add
        add("detection.min_hz", "Minimum · Hz", 0, 250000, 1)
        add("detection.max_hz", "Maximum · Hz", 0, 250000, 1)
        add("detection.snr_db", "Above floor · dB", 0, 160, 1)
        add("detection.fixed_db", "Fixed edge · dBV", -250, 60, 1)
        add("detection.min_bins", "Minimum bins", 1, 1000)
        add("detection.width_hz", "Cluster width · Hz", 0, 250000, 1)
        add("detection.consecutive", "Consecutive FFTs", 1, 1000)
        add("detection.max_clip", "Max clipping · %", 0, 100, 3, .01, step=.1)
        add("detection.percentile", "Power · %", .1, 100, 3, .01, step=.1)
        self._note("Maximum 0 follows Nyquist. Filtered results require consecutive valid windows. Ground truth never sets the detection band.")

    def _constraints(self):
        for widget in self.chain:
            widget.setEnabled(self.practical.currentData())
        self.speed.setEnabled(self.hold.currentIndex() == 0)
        self.rpm.setEnabled(self.hold.currentIndex() == 1)
        with Q.QSignalBlocker(self.bar_width):
            self.bar_width.setMaximum(math.floor(100*self.diameter.value()/math.sqrt(2))/100)
        duration = self.editors["duration"][0]
        with Q.QSignalBlocker(duration):
            n = self.editors["dsp.size"][1]()
            fs = self.editors["receiver.rate"][1]()
            duration.setMinimum(math.ceil(n / fs * 1e6) / 1000)

    def lock_rates(self, active):
        """Temporarily show the harmonic stage settings on the dual-rate page."""
        rate = self.editors["receiver.rate"][0]
        size = self.editors["dsp.size"][0]
        duration = self.editors["duration"][0]
        with Q.QSignalBlocker(rate), Q.QSignalBlocker(size), Q.QSignalBlocker(duration):
            if active:
                self.previous_capture = rate.value(), size.currentIndex(), duration.value(), duration.maximum()
                rate.setValue(dual_rate.SLOW_RATE)
                size.setCurrentIndex(size.findData(dual_rate.SLOW_SIZE))
                duration.setMaximum(200000)
                self._constraints()
                duration.setValue(dual_rate.slow_config(self.config()).duration*1000)
            else:
                fs, index, ms, maximum = self.previous_capture
                rate.setValue(fs)
                size.setCurrentIndex(index)
                self._constraints()
                duration.setMaximum(maximum)
                duration.setValue(ms)
            for editor in (rate, size, duration):
                editor.setEnabled(not active)

    def _update(self):
        self._constraints()
        duration = self.editors["duration"][0]
        if not duration.isEnabled():
            with Q.QSignalBlocker(duration):
                duration.setValue(dual_rate.slow_config(self.config()).duration*1000)
        self.changed.emit(False)

    def load_config(self, config):
        """Restore a sweep cell without queuing an intermediate simulation.

        Retain SI values beyond the displayed precision until that control
        changes. This matters particularly for fractional harmonic alignment.
        """
        self.base = config
        with Q.QSignalBlocker(self):
            self.hold.setCurrentIndex(int(config.rpm is not None))
            self.slider.setValue(round(config.physical.tooth * 1000))
            self._tooth()
            self.original = {}
            for key, (widget, read) in self.editors.items():
                parent, _, name = key.rpartition(".")
                value = getattr(getattr(config, parent) if parent else config, name)
                if value is None:
                    continue
                with Q.QSignalBlocker(widget):
                    if isinstance(widget, W.QComboBox):
                        if widget.findData(value) < 0:
                            widget.addItem(str(value), value)
                        widget.setCurrentIndex(widget.findData(value))
                    elif isinstance(widget, W.QCheckBox):
                        widget.setChecked(value)
                    else:
                        number = value / self.units[key]
                        widget.setRange(min(number, widget.minimum()), max(number, widget.maximum()))
                        widget.setValue(number)
                self.original[key] = read(), value
            self._constraints()
        self.changed.emit(False)

    def config(self):
        fields = {group: {} for group in ("physical", "receiver", "dsp", "detection", "")}
        for key, (_, read) in self.editors.items():
            group, _, name = key.rpartition(".")
            displayed, exact = getattr(self, "original", {}).get(key, (None, None))
            fields[group][name] = exact if read() == displayed else read()
        fields["physical"]["tooth"] = self.slider.value() / 1000
        if round(self.base.physical.tooth * 1000) == self.slider.value():
            fields["physical"]["tooth"] = self.base.physical.tooth
        top = fields.pop("")
        if self.hold.currentIndex() == 0:
            top["rpm"] = None
        return Config(**top, **{key: replace(getattr(self.base, key), **values)
                                for key, values in fields.items()})

    def show_result(self, result):
        m = result.mesh
        self.swept_radius = m.radius
        p = result.config.physical
        for button in self.aim_buttons[::2]:
            button.setEnabled(math.hypot(p.offset, p.ground_distance) > m.radius)
        self.dimensions.setText(f"Core Ø {2000*m.core:.2f} mm   ·   Radius {1000*m.radius:.2f} mm\n"
                                f"Width {1000*result.config.physical.width:.2f} mm   ·   Tooth {1000*m.exposed:.2f} mm\n"
                                f"{len(m.xy):,} elements   ·   {result.config.angular:,} angles")
        inactive, value = ((self.rpm, result.rotation*60) if self.speed.isEnabled()
                           else (self.speed, result.speed/MPH))
        with Q.QSignalBlocker(inactive):
            inactive.setValue(value)
