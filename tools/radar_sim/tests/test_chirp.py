"""Known peak, measured comb, and failure cases for local chirp fits."""
from dataclasses import replace

import numpy as np
import pytest

import chirp
import dual_rate
from config import Config, Detection, Physical, MPH, TAU


@pytest.mark.parametrize("direction", [-1, 1])
def test_predict_unseen_peak(direction):
    # Just one 60° window from ~16° to ~76°. Neither direction shows
    # the true maximum. Change amplitude by nearly 5x during that window.
    rate, rotation, peak = 500000, 200, 8000
    t = np.arange(-208, 209)/rate
    theta = .8 + direction*TAU*rotation*t
    signal = .55 + 20*t + (.2+300*t)*np.cos(.36-peak/rotation*np.cos(theta))
    d = chirp.analyze(signal, rate, rotation)
    assert d.accepted().tolist() == [True]
    assert d.peak[0] == pytest.approx(peak, abs=.01)
    predicted = d.curve(0, d.centers[0]+d.offsets)
    np.testing.assert_allclose(predicted, peak*np.sin(theta), atol=.01)
    assert predicted.max() < peak
    np.testing.assert_allclose(d.model[0], signal, atol=1e-6)


def test_point_from_measured_rotation():
    config = Config(physical=Physical(teeth=1, reflectivity=0, point_strength=.01, point_y=-.075),
                    detection=Detection(repeats=1))
    slow, burst, _, _ = dual_rate.simulate(config)
    d = chirp.analyze(burst.wave.samples, burst.wave.rate, burst.spacing)
    r = chirp.reading(slow, burst, d)
    assert r.speed/MPH == pytest.approx(250, abs=.25)
    assert r.diameter == pytest.approx(.15, abs=.001)
    # No true shaft rate, target dimensions or tape measurement in the solution.
    altered = replace(slow, omega=0.,
                      config=Config(physical=Physical(diameter=.4),
                                    detection=Detection(repeats=1, assumed_diameter=.2)))
    assert chirp.reading(altered, burst, d) == r
    assert chirp.reading(slow, burst, d, min_cycles=20).speed is None
    clipped = replace(burst, wave=replace(burst.wave, clipping=.1))
    assert chirp.reading(slow, clipped, d).speed is None


def test_fit_gates_and_no_return():
    with pytest.raises(ValueError, match="No varying IF"):
        chirp.analyze(np.full(8192, .5), 500000, 240)
    with pytest.raises(ValueError, match="Insufficient"):
        chirp.analyze(np.zeros(30), 500000, 240)
    # No imaginary channel or simulator field needed to find a real chirp.
    t = np.arange(8192)/500000
    y = np.sin(36*np.sin(TAU*200*t)) + 1j*np.cos(TAU*90000*t)
    d = chirp.analyze(y, 500000, 200)
    assert np.median(d.peak[d.accepted()]) == pytest.approx(7200, abs=.1)
    d.f[:2] = [d.rate/2, chirp.MAX_INDEX*d.rotation]
    d.g[:2] = 0.
    assert not d.accepted(0, 0, 0)[:2].any()
