"""The fast ADC is a second acquisition. Truth and tape diameter are excluded."""
from dataclasses import replace

import numpy as np
import pytest

import dual_rate
from config import Config, Physical, Receiver, Detection
from simulation import interpolator
from receiver import acquire
from crossings import analyze


def test_dual_timing():
    config = Config(clockwise=True, initial=.12, receiver=Receiver(clock_ppm=300))
    slow, fast, d, readings = dual_rate.simulate(config, gap=.007)
    assert slow.wave.rate == 30000 and len(slow.wave.samples) == 4096
    assert fast.wave.rate == 500000 and len(fast.wave.samples) == 8192
    assert d.rate == 500000 and d.size == round(500000/fast.spacing)
    assert fast.start_time == pytest.approx(4096/30000/1.0003+.007)
    assert np.diff(fast.wave.time).mean() == pytest.approx(1/500000/1.0003)
    expected = interpolator(slow.angles, slow.field, config.interpolation)(
        config.initial + slow.omega*(fast.start_time+fast.wave.time))
    np.testing.assert_allclose(fast.wave.field, expected)
    assert readings["Sine fit"].rpm == pytest.approx(60*fast.spacing/2)
    assert fast.start_time > slow.wave.time[-1]


def test_independent_diameter_and_pass_count():
    slow, burst, d, readings = dual_rate.simulate()
    reading = readings["Sine fit"]
    assert reading.speed > 0
    assert reading.diameter == pytest.approx(60*reading.speed/(np.pi*reading.rpm))
    # Neither the assumed diameter nor the simulated radius may determine velocity.
    config = replace(slow.config, detection=Detection(assumed_diameter=.24),
                     physical=Physical(diameter=.35))
    altered = replace(slow, config=config)
    assert dual_rate.readings(altered, burst, d) == readings
    single = replace(slow, config=replace(config, detection=Detection(repeats=1)))
    changed = dual_rate.readings(single, burst, d)["Sine fit"]
    assert changed.speed == reading.speed
    assert changed.rpm == 2*reading.rpm
    assert changed.diameter == pytest.approx(reading.diameter/2)


def test_no_lock_and_overrange():
    with pytest.raises(ValueError, match="No RPM lock"):
        dual_rate.simulate(Config(physical=Physical(tooth=0)))
    for values, clip in (([],0), ([np.nan],0), ([260000],0), ([8000],.03)):
        r = dual_rate.measure(470, 2, 10.525e9, np.array(values), 500000, clip, .001)
        assert r.speed is None and r.diameter is None
        assert r.rpm == 14100


def test_practical_burst_and_confirmation():
    config = Config(receiver=Receiver(practical=True, gain=5, noise=.00001),
                    detection=Detection(consecutive=2))
    slow, burst, d, _ = dual_rate.simulate(config)
    assert len(slow.spectrum.frames) == 2
    assert burst.receiver.noise == pytest.approx(.00001*np.sqrt(500/30))
    assert burst.receiver.seed != slow.config.receiver.seed
    assert burst.wave.clipping == 0
    np.testing.assert_array_equal(dual_rate.acquire_fast(slow).wave.samples, burst.wave.samples)


def test_faster_sine_fit():
    # Independent of the angular scattering model, 250 mph on the HB100.
    wave = acquire(Receiver(rate=500000, gain=1), .02, lambda t: np.sin(2*np.pi*7847.26*t))
    d = analyze(wave, 474.3, fit_length=113)
    np.testing.assert_allclose(d.local.fit_hz, 7847.26, atol=6)
    assert d.local.fit_quality.min() > .99
