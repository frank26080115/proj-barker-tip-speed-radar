import numpy as np
import pytest
from config import DSP, Receiver
from receiver import acquire
from dsp import passage_windows


@pytest.mark.parametrize("iq", [True, False])
def test_fit_and_stagger(iq):
    rate, f = 40000, 500
    r = Receiver(iq=iq, rate=rate, gain=1)
    wave = acquire(r, .2, lambda t: 3 + np.exp(2j*np.pi*f*t) + .25*np.exp(-2j*np.pi*8*f*t))
    d = passage_windows(wave, DSP(window="boxcar"), f)
    assert d.size == 80
    assert np.max(np.abs(d.starts - np.arange(len(d.starts))*80/3)) <= .5
    assert d.starts[-1] + 80 <= len(wave.samples) < d.starts[-1] + 107
    peak = np.argmax(d.spectrum.amplitude)
    assert d.spectrum.hz[peak] == (-4000 if iq else 4000)
    np.testing.assert_allclose(d.spectrum.frames[:, peak], .25, atol=1e-10)
    assert d.spectrum.frames[:, abs(d.spectrum.hz)==500].max() < 1e-10
    assert passage_windows(wave, DSP(), f, subtract=False).samples is wave.samples


def test_odd_window_final_bin():
    r = Receiver(rate=40500, gain=1)
    wave = acquire(r, .2, lambda t: np.exp(2j*np.pi*20000*t))
    d = passage_windows(wave, DSP(window="boxcar"), 500)
    assert d.size == 81
    assert d.spectrum.amplitude[-1] == pytest.approx(1)
    assert d.spectrum.power()[0,-1] == pytest.approx(.5)
    with pytest.raises(ValueError):
        passage_windows(wave, DSP(), None)
