import numpy as np
import pytest

from config import Receiver
from receiver import acquire
from crossings import analyze, crossing_positions, phase_rate, gated_phase, fit_tones


def test_interpolation_and_touches():
    np.testing.assert_allclose(crossing_positions([-1, 3, 0, 3, 0, 0, -1, 0, 2]), [.25, 4.5, 7])


def test_tone_and_pedestal():
    r = Receiver(gain=1)
    wave = acquire(r, .25, lambda t: 2 + .5*np.cos(2*np.pi*100*t) + np.sin(2*np.pi*5000*t))
    d = analyze(wave, 500, 1000)
    assert d.size == 80
    assert len(d.samples) == 160
    np.testing.assert_allclose(d.hz, 5000, atol=1)
    assert d.hz[d.best] == max(d.hz)
    assert d.start == (len(wave.samples)-160)//2
    assert analyze(wave, 500, start=0).edge


def test_no_return():
    wave = acquire(Receiver(), .25, lambda t: np.full_like(t, .123))
    d = analyze(wave, 500)
    assert d.best is None
    assert not d.local.slope_hz.size and not d.local.fit_hz.size
    assert np.isnan(d.local.hilbert_hz).all()
    for bad in [None, 1, 10000]:
        with pytest.raises(ValueError):
            analyze(wave, bad)


@pytest.mark.parametrize("freq,phase", [(5000, .3), (7847, .3), (7847, 1.67), (9000, 0.)])
def test_local_tone_estimates(freq, phase):
    # Include non-integer samples per cycle and unknown phase. Moving the
    # sinusoid vertically and changing its gain should not change speed.
    for amplitude in (.01, 1.):
        wave = acquire(Receiver(gain=1), .25,
                       lambda t: .5 + amplitude*np.sin(2*np.pi*freq*t + phase))
        d = analyze(wave, 500)
        local = d.local
        assert local.slope_hz.shape == local.fit_hz.shape == d.positions.shape
        assert local.hilbert_hz.shape == local.envelope.shape == d.samples.shape
        np.testing.assert_allclose(d.hz, freq, rtol=.05)
        np.testing.assert_allclose(local.slope_hz, freq, rtol=.01)
        np.testing.assert_allclose(local.fit_hz, freq, atol=2)
        assert local.fit_quality.min() > .999
        np.testing.assert_allclose(local.hilbert_hz, freq, rtol=.015)


def test_hilbert_null_and_sign():
    t = np.arange(100)/40000
    z = np.exp(-2j*np.pi*6000*t)
    rate = phase_rate(z, 40000)
    np.testing.assert_allclose(rate, -6000)
    z[50] *= .02
    gated = gated_phase(rate, abs(z), 5)
    np.testing.assert_array_equal(np.flatnonzero(np.isnan(gated)), [49,50,51])
    np.testing.assert_allclose(gated_phase(rate, abs(z), 0), rate)
    z[50] = 0j
    assert np.isnan(phase_rate(z, 40000)[49:52]).all()


def test_fit_energy_and_edges():
    t = np.arange(200)/40000
    x = np.sin(2*np.pi*5000*t) + np.sin(2*np.pi*10000*t)
    f, quality = fit_tones(x, np.array([0., 80., 199.]), 40000, 31)
    assert np.isnan(f[[0,2]]).all()
    assert .4 < quality[1] < .6
    with pytest.raises(ValueError):
        fit_tones(x, np.array([80]), 40000, 10)


def test_reference_speed_and_estimator_isolation():
    from dataclasses import replace
    from config import Config, Physical
    from simulation import simulate, tip_radial_speed
    p = Physical(point_strength=.01, point_x=.1)
    r = simulate(Config(physical=p))
    t = np.array([0., .25/r.rotation])
    np.testing.assert_allclose(tip_radial_speed(r, t),
                               [r.speed*p.distance/np.hypot(.1,p.distance), 0], atol=1e-9)
    a = analyze(r.wave, 500).local
    b = analyze(replace(r.wave, field=np.zeros_like(r.wave.field)), 500).local
    for name in ("fit_hz", "slope_hz", "hilbert_hz"):
        np.testing.assert_allclose(getattr(a, name), getattr(b, name))
