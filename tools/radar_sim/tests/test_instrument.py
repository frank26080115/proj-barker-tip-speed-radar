"""Exercise the integrated application, including threaded results and redraws."""
import os
from time import monotonic, sleep
from pathlib import Path
from dataclasses import replace
import csv
import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from app import application, Window
import pyqtgraph as pg
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from config import Config, MPH, TAU
from simulation import simulate, lookup, interpolator, radial_limit
from validation import angular_check
from sweeps import sweep


def test_controls_and_cache():
    c = Config()
    r = simulate(c)
    rpm = r.rotation * 60
    assert r.speed == pytest.approx(250 * MPH)
    assert radial_limit(r) == pytest.approx(r.speed)
    assert r.time_at_angle(TAU/2) == pytest.approx(.5/r.rotation)
    other = simulate(replace(c, rpm=rpm / 2, receiver=replace(c.receiver, phase=1),
                             dsp=replace(c.dsp, size=4096)))
    assert other.field is r.field
    assert other.speed == pytest.approx(r.speed / 2)
    large = replace(c.physical, diameter=.30)
    assert simulate(replace(c, physical=large, rpm=rpm)).speed == pytest.approx(2*r.speed)
    assert simulate(replace(c, physical=large)).speed == pytest.approx(r.speed)
    assert simulate(replace(c, physical=replace(c.physical, carrier_ppm=100))).field is not r.field
    assert simulate(replace(c, speed=0.)).time_at_angle(1.) is None


def test_lookup_periodic_and_convergent():
    assert angular_check()[1]
    _, a, e = lookup(Config().physical, 1024)
    for name in ("linear", "cubic"):
        at = interpolator(a, e, name)
        assert at(-.01) == pytest.approx(at(TAU - .01))
        assert at(0.) == pytest.approx(at(TAU))


def test_sweep_files(tmp_path):
    grid = sweep(step=25)
    assert grid.db.shape == (5, 1025)
    assert grid.rows[0]["status"] == "No detectable return"
    assert grid.rows[0]["ac_rms_V"] < 1e-10
    assert np.isnan(grid.rows[0]["estimated_mph"])
    assert grid.db[0].max() < -240
    assert grid.db[2].max() > -50
    for ext in ("csv", "npz"):
        grid.save(tmp_path / ("example." + ext))
    with np.load(tmp_path / "example.npz", allow_pickle=False) as data:
        np.testing.assert_allclose(grid.db, data["dbV"])
        np.testing.assert_allclose(data["true_mph"], 250)
    with (tmp_path / "example.csv").open() as f:
        rows = list(csv.reader(f))
        assert len(rows) == 6
        assert len(rows[0]) == len(rows[-1])
    assert sweep(cancelled=lambda: True) is None


def test_individual_resets():
    app = application()
    from controls import Controls
    from PySide6.QtWidgets import QComboBox, QCheckBox
    panel = Controls()
    panel.show()
    app.processEvents()
    try:
        panel.slider.setValue(10)
        panel.speed.setValue(175)
        panel.slider.reset_button.click()
        assert panel.config().physical.tooth == .5
        assert panel.speed.value() == 175
        panel.speed.reset_button.click()
        panel.hold.setCurrentIndex(1)
        panel.rpm.setValue(1000)
        panel.rpm.reset_button.click()
        assert panel.rpm.value() == pytest.approx(14229.7)
        panel.hold.reset_button.click()
        assert panel.config() == Config()
        for key, (editor, read) in panel.editors.items():
            if key == "rpm":
                continue
            if editor in panel.chain:
                panel.practical.setCurrentIndex(1)
            before = read()
            if isinstance(editor, QComboBox):
                editor.setCurrentIndex((editor.currentIndex()+1) % editor.count())
            elif isinstance(editor, QCheckBox):
                editor.toggle()
            else:
                if editor.value() == editor.maximum():
                    editor.stepDown()
                else:
                    editor.stepUp()
            assert read() != before, key
            editor.reset_button.click()
            assert read() == before, key
            panel.practical.reset_button.click()
        assert panel.config() == Config()
        panel.lock_rates(True)
        assert not panel.editors["receiver.rate"][0].reset_button.isEnabled()
        panel.lock_rates(False)
        assert panel.editors["receiver.rate"][0].reset_button.isEnabled()
    finally:
        panel.close()


def test_desktop():
    app = application()
    window = Window()
    window.show()

    def wait(condition, timeout=30):
        start = monotonic()
        while not condition():
            app.processEvents()
            sleep(.01)
            assert monotonic() - start < timeout, window.message.text()
        app.processEvents()

    def screenshot(name):
        if os.getenv("RADAR_SCREENSHOTS"):
            Path("out").mkdir(exist_ok=True)
            app.processEvents()
            assert window.grab().save(f"out/{name}.png")

    def bars(chart):
        return [item for item in chart.listDataItems() if isinstance(item, pg.BarGraphItem)]

    try:
        wait(lambda: window.result is not None)
        assert window.controls.config() == Config()
        window.target.pause.setChecked(True)
        window.target.scrub.setValue(322)
        pose = window.target.angle
        screenshot("instrument")
        controls = window.controls
        controls.section.setCurrentIndex(2)
        controls.beamwidth.setValue(.5)
        controls.aim_buttons[2].click()
        wait(lambda: window.result.config.physical.pointing < 0)
        p = window.result.config.physical
        assert -np.sin(p.pointing)*p.ground_distance == pytest.approx(.075, abs=.00002)
        screenshot("right-tip")
        window.tabs.setCurrentWidget(window.double_windows)
        wait(lambda: window.double_windows.data is not None)
        window.double_windows.display.linear.click()
        screenshot("right-tip-fft")
        window.double_windows.display.log.click()
        window.tabs.setCurrentWidget(window.signals)
        window.target.full.click()
        controls.radar_x.setValue(75)
        controls.pointing.reset_button.click()
        wait(lambda: window.result.config.physical.offset == -.075 and window.result.config.physical.pointing == 0)
        screenshot("radar-scale")
        window.target.full.reset_button.click()
        controls.radar_x.reset_button.click()
        controls.beamwidth.reset_button.click()
        controls.section.setCurrentIndex(0)
        wait(lambda: window.result.config == Config())
        sig = window.signals
        captured = window.result
        sig.display.bars.click()
        assert bars(sig.fft)[0].opts["y0"] == sig.floor.value()
        screenshot("spectrum-bars-log")
        sig.display.linear.click()
        assert not sig.floor.isEnabled()
        np.testing.assert_allclose(bars(sig.fft)[0].opts["y1"], captured.spectrum.amplitude)
        screenshot("spectrum-bars-linear")
        sig.display.curve.reset_button.click()
        assert not bars(sig.fft)
        sig.display.log.reset_button.click()
        assert sig.display.log.isChecked()
        assert window.result is captured
        window.tabs.setCurrentWidget(window.windows)
        view = window.windows
        wait(lambda: view.data is not None)
        assert view.data.size == 84
        np.testing.assert_array_equal(view.data.starts[:3], [0,28,56])
        screenshot("window-ffts")
        longer = window.double_windows
        window.tabs.setCurrentWidget(longer)
        wait(lambda: longer.result is window.result and longer.data is not None)
        assert longer.data.size == 169
        np.testing.assert_array_equal(longer.data.starts[:3], [0, 56, 112])
        assert longer.result is view.result
        screenshot("window-ffts-2x")
        elevation = window.controls.editors["physical.elevation"][0]
        elevation.setValue(30)
        longer.display.linear.click()
        wait(lambda: 216 < longer.radial < 217)
        assert longer.tip == pytest.approx(250.)
        screenshot("elevation-30")
        elevation.reset_button.click()
        wait(lambda: longer.radial == longer.tip)
        longer.periods.setCurrentText("4")
        wait(lambda: longer.data.size == 337)
        longer.periods.reset_button.click()
        wait(lambda: longer.data.size == 169)
        assert view.periods.currentText() == "1"
        window.tabs.setCurrentWidget(view)
        wait(lambda: "windows" not in window.jobs)
        view.display.bars.click()
        view.display.linear.click()
        assert len(bars(view.fft)) == 3
        np.testing.assert_allclose(view.image.image, view.data.spectrum.frames)
        screenshot("window-bars")
        view.traces[1].click()
        assert len(bars(view.fft)) == 2
        view.traces[1].click()
        view.display.log.click()
        view.display.curve.click()
        view.slider.setValue(view.slider.maximum())
        view.subtract.click()
        wait(lambda: view.data.samples is window.result.wave.samples)
        view.periods.setCurrentText("2")
        wait(lambda: view.data.size == 169)
        assert len(view.fft.listDataItems()) == 3
        window.tabs.setCurrentWidget(window.crossings)
        cross = window.crossings
        wait(lambda: cross.data is not None)
        assert cross.data.size == 84 and cross.data.best is not None
        screenshot("crossings")
        assert len(cross.traces) == 4
        for toggle in cross.traces:
            assert "mph" in toggle.text()
            toggle.click()
        assert not cross.speeds.listDataItems()
        cross.field.click()
        cross.tip.click()
        cross.traces[3].click()
        assert len(cross.speeds.listDataItems()) == 3
        screenshot("hilbert")
        cross.fit_min.setValue(95)
        cross.floor.setValue(10)
        cross.length.setCurrentText("15")
        cross.cutoff.setValue(500)
        cross.start.setValue(100)
        wait(lambda: cross.data.cutoff == 500 and cross.data.start == 100)
        assert not cross.center.isChecked()
        cross.start.reset_button.click()
        wait(lambda: cross.center.isChecked() and cross.data.start != 100)
        window.tabs.setCurrentWidget(window.dual)
        dual = window.dual
        wait(lambda: dual.burst is not None)
        assert window.result.wave.rate == 30000
        assert dual.data.rate == 500000
        assert "RPM" in dual.panel.metrics[0].text()
        assert "mph" in dual.panel.metrics[1].text()
        assert "mm" in dual.panel.metrics[2].text()
        screenshot("dual-rate")
        dual.gap.setValue(5.)
        wait(lambda: dual.last_delay == .005)
        window.tabs.setCurrentWidget(window.chirp)
        chirp = window.chirp
        wait(lambda: chirp.data is not None)
        assert chirp.gap.value() == 5. and not dual.panel.method.isVisible()
        np.testing.assert_array_equal(chirp.burst.wave.samples, dual.burst.wave.samples)
        chirp.gap.reset_button.click()
        wait(lambda: chirp.last_delay == 0.)
        assert "mph" in dual.panel.metrics[1].text()
        screenshot("chirp")
        QTest.mouseClick(chirp.wave.viewport(), Qt.LeftButton, pos=chirp.wave.rect().center())
        wait(lambda: not chirp.auto.isChecked())
        assert 34 <= chirp.index.value() <= 39
        chirp.index.reset_button.click()
        assert chirp.auto.isChecked()
        chirp.fit_min.setValue(100)
        assert dual.panel.metrics[1].text() == "—"
        chirp.span.setValue(45)
        wait(lambda: len(chirp.data.offsets) < 300)
        window.tabs.setCurrentWidget(window.dual)
        wait(lambda: dual.last_delay == 0. and dual.panel.method.isVisible())
        window.controls.slider.setValue(0)
        wait(lambda: "No RPM lock" in dual.title.text())
        assert dual.burst is None
        assert all(label.text() == "—" for label in dual.panel.metrics)
        window.controls.slider.setValue(500)
        window.tabs.setCurrentWidget(window.signals)
        wait(lambda: window.result.config == Config())
        def drag(editor, pixels):
            origin = editor.rect().center()
            end = origin + QPoint(pixels, 0)
            QTest.mousePress(editor, Qt.LeftButton, pos=origin)
            QTest.mouseMove(editor, end)
            QTest.mouseRelease(editor, Qt.LeftButton, pos=end)
            assert not window.scrubber.dragging

        drag(window.controls.speed.lineEdit(), 20)
        wait(lambda: window.result.speed / MPH > 270 and window.result.config.angular == 4096)
        drag(window.controls.speed.lineEdit(), -20)
        drag(window.controls.editors["physical.teeth"][0], -24)
        window.tabs.setCurrentWidget(window.comb)
        drag(window.comb.repeats, -24)
        wait(lambda: window.result.config.physical.teeth == 1 and window.result.config.detection.repeats == 1)
        assert "250.00 mph" in window.comb.readout.text()
        screenshot("harmonics")
        window.comb.display.linear.click()
        window.comb.display.bars.click()
        assert len(bars(window.comb.orders)) == 1
        assert len(window.comb.orders.listDataItems()) == 2  # gold peak markers
        screenshot("harmonic-bars")
        drag(window.controls.editors["physical.teeth"][0], 24)
        drag(window.comb.repeats, 24)
        wait(lambda: window.result.config == Config())
        window.tabs.setCurrentWidget(window.signals)
        window.signals.freeze.click()
        window.controls.slider.setValue(0)
        wait(lambda: window.result.config.physical.tooth == 0)
        assert window.target.angle == pose
        assert len(window.signals.references) == 1
        assert window.result.estimates["Strongest bin"].hz is None
        window.controls.slider.setSliderDown(True)
        for tooth in (150, 325, 850, 1000):
            window.controls.slider.setValue(tooth)
        wait(lambda: window.result.config.angular == 1024)
        window.controls.slider.setSliderDown(False)
        wait(lambda: window.result.config.angular == 4096)
        assert window.result.config.physical.tooth == 1
        sig.display.bars.click()
        assert len(bars(sig.fft)) == 2
        screenshot("frozen-bars")
        sig.display.curve.click()
        window.signals.clear.click()
        window.tabs.setCurrentWidget(window.diag)
        screenshot("diagnostics")
        diag = window.diag
        diag.display.log.click()
        diag.display.bars.click()
        assert len(bars(diag.fft)) == 1
        assert len(diag.fft.listDataItems()) == 2
        screenshot("diagnostic-bars")
        diag.overlay.click()
        assert len(diag.fft.listDataItems()) == 1
        window.tabs.setCurrentWidget(window.heat)
        window.heat.step.setCurrentText("1" if os.getenv("RADAR_SCREENSHOTS") else "25")
        window.heat.start.click()
        wait(lambda: window.heat.sweep is not None)
        screenshot("sweep")
        if os.getenv("RADAR_SCREENSHOTS"):
            assert window.heat.plot.grab().save("out/tooth-sweep.png")
            window.heat.sweep.save("out/tooth-sweep.npz")
        window.heat.relative.setChecked(True)
        window.heat.display.linear.click()
        assert window.heat.img.image.max() == pytest.approx(1)
        assert not window.heat.img.image[0].any()
        window.heat.display.log.click()
        window.tabs.setCurrentWidget(window.validation)
        window.run_tests.click()
        wait(lambda: window.run_tests.isEnabled())
        assert "13 / 13" in window.log.toPlainText()
        window.tabs.setCurrentWidget(window.signals)
        window.controls.section.setCurrentIndex(3)
        window.controls.practical.setCurrentIndex(1)
        window.controls.editors["receiver.iq"][0].setCurrentIndex(1)
        wait(lambda: window.result.config.receiver.iq)
        assert window.result.config.receiver.practical
        window.signals.units.setCurrentText("kHz")
        window.signals.harmonics.setChecked(True)
        for i in range(window.signals.mode.count()):
            window.signals.mode.setCurrentIndex(i)
        screenshot("iq")
        sig.display.bars.click()
        assert bars(sig.fft)[0].opts["x"][0] < 0
    finally:
        window.close()
