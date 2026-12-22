"""Window FFTs ×2 is the sole measured spectrum for the linked Bessel page."""
from dataclasses import replace
import json
import os
from time import monotonic, sleep

import numpy as np
import pytest

os.environ.setdefault("QT_QPA_PLATFORM","offscreen")
from app import Window, application
from bessel_analysis import Options, analyze, restore, export_analysis
from bessel_cases import Plan
from bessel_sweeps import run
from config import Config, Receiver
import dsp
import simulation


@pytest.mark.parametrize("iq,subtract,pad,method", [
    (False, True, 8, "Peak interpolation"),
    (False, False, 1, "FFT bin"),
    (True, True, 1, "FFT bin"),
    (True, False, 4, "Peak interpolation"),
])
def test_passage_coefficients_and_replay(tmp_path, monkeypatch, iq, subtract, pad, method):
    r = simulation.simulate(Config(receiver=Receiver(iq=iq)))
    settings = dsp.PassageSettings(manual=474.3, pad=pad, subtract=subtract)
    capture = dsp.passage_capture(r, settings)
    # Absolute starts are independently rounded. Later windows exercise
    # the drift that a constant integer hop or main FFT overlap would cause.
    i = 19
    start, n = capture.starts[i],capture.size
    assert n%2==1 and start!=i*round(n/3)
    samples = capture.samples[start:start+n]
    w = np.hanning(n+1)[:-1]
    z = np.fft.fft((samples-samples.mean())*w, n*pad)/w.sum()
    expected = np.fft.fftshift(z) if iq else z[:n*pad//2+1]
    np.testing.assert_allclose(capture.coefficients[i],expected,atol=2e-15)
    opt = Options(passage=settings,frame=i,extraction=method,symmetry=2)
    with monkeypatch.context() as patch:
        patch.setattr(dsp,"analyze",lambda *a,**kw: pytest.fail("recomputed the FFT"))
        # Neither the main FFT nor time samples should supply the fit.
        dummy = replace(r,wave=replace(r.wave,samples=None),
                        spectrum=replace(r.spectrum,frames=None))
        a = analyze(dummy,opt,passage=replace(capture,samples=None))
    assert a.spectrum is capture.spectrum and list(a.spectra)==["ADC"]
    assert a.diagnostics["start_sample"]==start
    if method=="FFT bin":
        k = np.rint(a.observed.hz*n*pad/r.wave.rate).astype(int)
        np.testing.assert_allclose(a.observed.coeff,z[k],atol=2e-15)
    export_analysis(a,tmp_path)
    cfg,options=restore(json.loads((tmp_path/"config.json").read_text()))
    assert cfg==r.config and options==opt
    replay=analyze(simulation.simulate(cfg),options)
    np.testing.assert_array_equal(a.observed.coeff,replay.observed.coeff)
    np.testing.assert_allclose(np.loadtxt(tmp_path/"ADC.csv",delimiter=",",skiprows=1)[:,1],
                               capture.spectrum.frames[i])


def test_short_windows_and_invalid_sources():
    r = simulation.simulate()
    options = Options(passage=dsp.PassageSettings(periods=1.,pad=16),extraction="FFT bin")
    a = analyze(r,options)
    assert a.observed.status=="INSUFFICIENT_CAPTURE_DURATION"
    assert all(f.status!="VALID" for f in a.fits.values())
    for changes in [dict(source="Analytical"),dict(oracle=True),dict(extraction="Direct DFT")]:
        with pytest.raises(ValueError,match="Window FFTs"):
            analyze(r,replace(options,**changes))


def test_all_windows_use_their_own_spectrum():
    r = simulation.simulate(Config(duration=.052))
    settings = dsp.PassageSettings(manual=475.5,periods=4.)
    capture = dsp.passage_capture(r,settings)
    opt = Options(passage=settings,extraction="Peak interpolation",symmetry=2)
    study = run(r.config,opt,Plan("passages"),capture=capture,result=r)
    assert len(study.records)==len(capture.starts)
    for i,record in enumerate(study.records):
        assert record.case.x==i+1 and record.case.options.frame==i
        a = analyze(r,record.case.options,passage=capture)
        for name,f in a.fits.items():
            assert record.readings[name]["status"]==f.status
            np.testing.assert_allclose(record.readings[name]["hz"],f.hz)
        hz=capture.spectrum.hz
        mag=capture.spectrum.frames[i]
        assert record.readings["Strongest bin"]["hz"]==hz[np.argmax(mag)]


def test_linked_tabs():
    app=application()
    w=Window()
    w.show()
    source,b=w.double_windows,w.window_bessel
    def wait(predicate):
        began=monotonic()
        while not predicate():
            app.processEvents()
            sleep(.01)
            assert monotonic()-began < 30, (b.status.text(),w.message.toolTip())
        app.processEvents()

    try:
        w.tabs.setCurrentWidget(source)
        wait(lambda:source.data is not None)
        source.first.setValue(7)
        w.tabs.setCurrentWidget(b)
        wait(b.export.isEnabled)
        assert b.first.value()==7 and b.data.spectrum is source.data.spectrum
        assert [d.options.frame for d in b.spectrum.windows]==[6,7,8]
        b.pick.button(2).click()
        assert b.data.options.frame==8 and b.panel.data is b.data
        b.first.setValue(13)
        wait(lambda:b.export.isEnabled() and b.data.options.frame==14)
        assert source.first.value()==source.slider.value()==13
        w.tabs.setCurrentWidget(source)
        source.pad.setCurrentText("4")
        source.subtract.click()
        w.tabs.setCurrentWidget(b)
        wait(lambda:b.export.isEnabled() and b.data.options.passage.pad==4)
        assert not b.data.options.passage.subtract
        assert b.data.spectrum is source.data.spectrum
        # Sweep replay can select either of the last two complete frames.
        last=len(source.data.starts)-1
        b.sweep.load.emit(w.result.config,replace(b.data.options,frame=last))
        wait(lambda:b.export.isEnabled() and b.data.options.frame==last)
        assert b.first.value()==last-1
        w.controls.slider.setValue(0)
        wait(lambda:b.data is None and "manual spacing" in b.status.text())
        assert not b.export.isEnabled()
        w.tabs.setCurrentWidget(w.bessel)
        wait(w.bessel.export.isEnabled)
        assert w.bessel.data.options==Options()
    finally:
        w.close()
