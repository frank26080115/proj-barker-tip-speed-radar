from dataclasses import replace
from inspect import signature

import numpy as np
import pytest
from shapely.geometry import Polygon

from config import Config, Physical, Detection, Receiver, DSP, MPH
from geometry import build
from simulation import simulate
from receiver import acquire
from dsp import analyze
from sweeps import sweep
import harmonics


@pytest.mark.parametrize("fraction", [0., .001, .4, .9, 1.])
def test_half_weapon(fraction):
    p = Physical(tooth=fraction, teeth=1)
    mesh = build(p)
    poly = Polygon(mesh.vertices)
    assert poly.is_valid and poly.exterior.is_ccw
    assert mesh.lengths.max() <= p.mesh + 1e-12
    x, y = mesh.vertices.T
    radius = p.diameter / 2
    length = np.sqrt(radius**2 - (p.width/2)**2)
    assert np.hypot(x, y).max() == pytest.approx(radius)
    assert x.min() == pytest.approx(-mesh.core)
    outside = np.maximum.reduce([-x, x-length, abs(y)-p.width/2])
    np.testing.assert_allclose(np.minimum(outside, np.hypot(x,y)-mesh.core), 0, atol=1e-12)
    if fraction == 1:
        assert len(mesh.corners) == 4
        assert poly.area == pytest.approx(length * p.width)


@pytest.mark.parametrize("count", [1,2,4])
@pytest.mark.parametrize("iq,pad", [(False,1), (True,4)])
def test_pass_rate(count, iq, pad):
    c = Config(physical=Physical(teeth=count), receiver=Receiver(iq=iq), dsp=DSP(pad=pad),
               detection=Detection(repeats=count, consecutive=3), clockwise=True)
    r = simulate(c)
    e = r.estimates[harmonics.METHOD]
    assert e.valid
    assert e.hz == pytest.approx(count*r.rotation, abs=.1)
    assert r.measured_speed(harmonics.METHOD, True)/MPH == pytest.approx(250, abs=.1)
    assert e.speed(replace(c.detection, repeats=count*2)) == pytest.approx(r.speed/2, abs=.1)


def test_blind_missing_fundamental_and_failures():
    assert list(signature(harmonics.measure).parameters) == ["spectrum","detection","clipping"]
    def signal(lines):
        wave = acquire(Receiver(), .25, lambda t: sum(np.exp(2j*np.pi*i*351.25*t) for i in lines))
        return analyze(wave, DSP())
    s = signal([2,3,4,6,7])
    assert harmonics.measure(s, Detection(), 0).hz == pytest.approx(351.25, abs=.2)
    assert not harmonics.measure(s, Detection(), .1).valid
    assert harmonics.measure(signal([5]), Detection(), 0).hz is None
    assert simulate(Config(physical=Physical(tooth=0.))).estimates[harmonics.METHOD].hz is None
    limited = simulate(Config(physical=Physical(teeth=1), speed=50*MPH))
    assert not limited.estimates[harmonics.METHOD].valid


def test_tachometer_sweep():
    rows = sweep(step=50, method=harmonics.METHOD).rows
    assert np.isnan(rows[0]["spacing_Hz"])
    assert rows[1]["estimated_mph"] == pytest.approx(250, abs=.05)
    assert rows[2]["comb_rpm"] == pytest.approx(14230, abs=1)
