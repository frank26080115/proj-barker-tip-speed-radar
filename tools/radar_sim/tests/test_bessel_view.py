"""Offscreen integration of the normal instrument and Bessel laboratory."""
from dataclasses import replace
import os
from time import monotonic, sleep
from xml.etree import ElementTree

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from app import application, Window, save_svg
from bessel_analysis import Options
from bessel_view import Settings, fft_coeff
from dsp import Spectrum
import pyqtgraph as pg
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest


def test_real_fft_coefficients():
    # A real tone with unit peak amplitude has conjugate lines of 0.5.
    s = Spectrum(np.array([0., 1., 2.]), np.array([0.]), np.ones((1, 3)), 1., 4., 1., False)
    np.testing.assert_allclose(fft_coeff(s, 0), [1., .5, 1.])
    np.testing.assert_allclose(s.frames[0], 1.)
    np.testing.assert_allclose(fft_coeff(replace(s, iq=True), 0), 1.)


def test_bessel_settings_round_trip():
    app = application()
    panel = Settings()
    o = Options()
    assert panel.options() == o
    profile = replace(o.profile, kind="Point", count=2, phase=np.pi/13,
                      points=((1., 1., 0., 0.), (.75, .91, .01, .25)))
    changed = replace(o, profile=profile, fit=replace(o.fit, ratio=.27, manual=(12.3456789, 6789.)))
    panel.load(changed)
    assert panel.options() == changed
    panel.fields["fit.ratio"][0].reset_button.click()
    assert panel.options().fit.ratio == 1/3
    assert panel.options().profile == profile
    panel.fields["profile.points"][0].setText("[1, 2]")
    with pytest.raises(ValueError):
        panel.options()
    panel.fields["profile.points"][0].reset_button.click()
    assert panel.options().profile.points == ()
    panel.close()
    app.processEvents()


def test_bessel_desktop(tmp_path):
    app = application()
    window = Window()
    window.show()
    b = window.bessel
    page, settings = b.spectrum, b.settings

    def wait(condition, timeout=40):
        start = monotonic()
        while not condition():
            app.processEvents()
            sleep(.01)
            assert monotonic()-start < timeout, (b.status.text(), window.message.toolTip())
        app.processEvents()

    try:
        window.tabs.setCurrentWidget(b)
        wait(lambda: b.data is not None)
        original = b.data
        assert original.result is window.result
        assert original.options == Options()
        assert page.display.linear.isChecked()
        assert window.readouts.currentWidget() is b.panel
        assert len(b.charts()) == 2
        assert b.export.isEnabled()
        assert b.panel.rows.rowCount() == len(original.fits)
        page.display.bars.click()
        assert any(isinstance(item, pg.BarGraphItem) for item in page.fft.listDataItems())
        page.display.log.click()
        page.legend["Signed"].click()
        assert page.fft.viewRange()[0][0] < 0
        for i in range(page.units.count()):
            page.units.setCurrentIndex(i)
        for i in range(page.quantity.count()):
            page.quantity.setCurrentIndex(i)
        page.zoom.click()
        np.testing.assert_allclose(page.fft.viewRange()[0], page.edge.viewRange()[0])
        page.zoom.reset_button.click()
        page.display.curve.reset_button.click()
        page.display.linear.reset_button.click()
        page.units.setCurrentText("Hz")
        page.quantity.reset_button.click()
        page.legend["Signed"].reset_button.click()
        assert b.data is original

        # The last of a burst of edits must win, even with worker jobs pending.
        settings.source.setCurrentText("Analytical")
        settings.oracle.click()
        settings.norm.setCurrentText("Theoretical")
        wait(lambda: b.data.options == settings.options())
        assert b.data.result is original.result
        assert not settings.extraction.isEnabled()
        assert b.data.fits["Bessel"].beta == pytest.approx(b.data.beta, rel=1e-4)
        page.legend["Airy"].click()
        page.legend["Collapse"].click()
        assert abs(sum(page.edge.viewRange()[0])) < .01
        settings.norm.setCurrentText("Manual")
        wait(lambda: b.data.options.fit.norm == "Manual")
        page.region.setRegion((1250., 3456.))
        wait(lambda: b.data.options.fit.manual == (1250., 3456.))
        assert save_svg(page.fft, tmp_path/"edge.svg")
        assert ElementTree.parse(tmp_path/"edge.svg").getroot().tag.endswith("svg")
        for tab in (b.fit, b.lattice, b.coefficients, b.transition, b.tails):
            b.tabs.setCurrentWidget(tab)
            app.processEvents()
        assert b.fit.cost.listDataItems()
        assert b.fit.residual.listDataItems()
        assert b.lattice.references.rowCount() == len(b.data.references)
        assert b.coefficients.ideal.model().rowCount() == len(b.data.orders)
        assert b.transition.sample.rowCount() >= 8
        b.tails.start.click()
        wait(lambda: b.tails.curves is not None)
        assert b.tails.summary.rowCount() == 4

        # Click a real heatmap cell. Retain exact SI values even though the
        # geometry editors round the selected diameter and tooth percentage.
        settings.source.reset_button.click()
        settings.oracle.reset_button.click()
        settings.norm.reset_button.click()
        wait(lambda: b.data.options == settings.options())
        sweep = b.sweep
        b.tabs.setCurrentWidget(sweep)
        sweep.preset.setCurrentText("grid")
        sweep.xs.setText("12.345, 45")
        sweep.ys.setText("101.111, 200")
        sweep.start.click()
        wait(lambda: sweep.worker is None)
        assert sweep.study, sweep.message.text()
        chosen = sweep.study.records[0].case
        assert len(sweep.study.records) == 4
        pos = sweep.image.mapFromScene(sweep.image.getViewBox().mapViewToScene(QPointF(0, 0)))
        QTest.mouseClick(sweep.image.viewport(), Qt.LeftButton, pos=pos)
        wait(lambda: b.data.result.config == chosen.config and b.data.options == chosen.options)
        assert window.controls.config() == chosen.config
        assert b.tabs.currentWidget() is page
        window.controls.slider.setValue(0)
        wait(lambda: b.data.result.config.physical.tooth == 0)
        assert b.data.observed.status != "VALID"
        assert "Indeterminate" in b.panel.reading.text()
        for tab in (b.lattice, b.coefficients, b.fit):
            b.tabs.setCurrentWidget(tab)
            app.processEvents()
        window.tabs.setCurrentWidget(window.signals)
        assert window.readouts.currentIndex() == 0
    finally:
        window.close()

