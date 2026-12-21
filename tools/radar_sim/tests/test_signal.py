"""Checks on known voltages and synthetic tones, independent of a rotating target."""

from dataclasses import replace

import numpy as np
import pytest
from scipy.io import wavfile

from config import DSP, Detection, Receiver
import dsp
import estimators
import receiver
import validation_signal


def tone(hz, peak=0.2):
    return lambda t: peak * np.exp(2j * np.pi * hz * t)


def test_validation_report():
    for name, passed, detail in validation_signal.checks():
        assert passed, (name, detail)


@pytest.mark.parametrize("iq", [False, True])
def test_padding_and_psd(iq):
    r = Receiver(iq=iq, gain=1)
    w = receiver.acquire(r, .25, tone(-5000))
    s = dsp.analyze(w, DSP(pad=4))
    bin_width = s.hz[1] - s.hz[0]
    assert s.hz[np.argmax(s.amplitude)] == (-5000 if iq else 5000)
    assert len(s.times) == 8
    assert s.amplitude.max() == pytest.approx(.2)
    assert s.enbw == pytest.approx(1.5 * s.spacing)
    assert bin_width == s.spacing / 4
    assert np.allclose(dsp.values(s, "PSD", 1).sum(axis=1) * bin_width, w.rms**2)
    for mode in dsp.MODES:
        assert dsp.values(s, mode, 1).shape == (8, len(s.hz))
    result = estimators.estimate(s, Detection(consecutive=2), 0.)
    assert result["Strongest bin"].filtered_hz == 5000
    assert result["Peak fit"].signed_hz == pytest.approx(-5000 if iq else 5000)


def test_spectrum_display_scales():
    w = receiver.acquire(Receiver(gain=1), .1, tone(5000))
    s = dsp.analyze(w, DSP())
    for quantity, linear in (("Amplitude", .2), ("Full scale", .4), ("Peak relative", 1.),
                             ("Power", .02), ("PSD", .02/s.enbw)):
        factor = 10 if quantity in ("Power", "PSD") else 20
        assert dsp.display_frame(s, quantity, 1, False).max() == pytest.approx(linear)
        assert dsp.display_frame(s, quantity, 1, True).max() == pytest.approx(factor*np.log10(linear))
    assert np.isfinite(dsp.decibels(np.zeros(4))).all()


def test_dc_and_nyquist_have_no_conjugate_partner():
    w = receiver.acquire(Receiver(gain=1), .1, lambda t: .3 + tone(20000)(t))
    s = dsp.analyze(w, DSP(window="boxcar", remove_dc=False))
    assert np.allclose(s.amplitude[[0, -1]], [.3, .2])
    assert np.allclose(s.power()[0, [0, -1]], [.09, .04])
    assert estimators.estimate(s, Detection(), 0.)["Strongest bin"].status == estimators.ALIAS


def test_no_signal_or_invalid_measurement():
    r = Receiver(practical=True)
    w = receiver.acquire(r, .25, tone(0))
    assert np.ptp(w.samples) == 0
    silence = dsp.analyze(w, DSP())
    assert all(not m.valid and m.hz is None for m in estimators.estimate(silence, Detection(), 0.).values())
    w = receiver.acquire(r, .25, tone(5000))
    assert w.clipping > .5
    assert w.samples.min() == 0 and w.samples.max() == 1
    s = dsp.analyze(w, DSP())
    result = estimators.estimate(s, Detection(), w.clipping)
    assert all(m.status == estimators.CLIPPED and m.filtered_hz is None for m in result.values())


def test_filtering_precedes_aliasing():
    # 35 kHz aliases onto 5 kHz after the 40 kS/s ADC. A filter applied
    # after this point would pass both tones at the same strength.
    r = Receiver(practical=True, gain=1, lowpass=10000, order=6)
    wanted = receiver.acquire(r, .25, tone(5000))
    unwanted = receiver.acquire(r, .25, tone(35000))
    assert wanted.rms > .13
    assert unwanted.rms < .005 * wanted.rms
    assert np.allclose(unwanted.field, tone(35000)(unwanted.time))
    with pytest.raises(ValueError, match="oversampling"):
        receiver.acquire(replace(r, oversample=1), .25, tone(35000))


def test_multiple_filter_blocks_noise_and_adc_clock():
    r = Receiver(practical=True, gain=1, oversample=7, clock_ppm=300, noise=.001, seed=9)
    w = receiver.acquire(r, .9, tone(5000))
    assert len(w.samples) == 36000
    assert w.time[1] == pytest.approx(1 / (40000 * 1.0003))
    assert np.allclose(w.field, tone(5000)(w.time))
    assert np.array_equal(w.samples, receiver.acquire(r, .9, tone(5000)).samples)
    assert not np.array_equal(w.samples, receiver.acquire(replace(r, seed=2), .9, tone(5000)).samples)


def test_estimator_flags_and_limits():
    r = Receiver(gain=1)
    wave = receiver.acquire(r, .25, lambda t: tone(5000)(t) + tone(7500)(t))
    s = dsp.analyze(wave, DSP())
    readings = estimators.estimate(s, Detection(), 0.)
    assert readings["Strongest bin"].status == estimators.AMBIGUOUS
    assert readings["Cluster edge"].hz == 7500 + s.spacing
    assert estimators.estimate(s, Detection(max_hz=7000), 0.)["Strongest bin"].hz == 5000
    assert estimators.estimate(s, Detection(width_hz=500), 0.)["Cluster edge"].hz is None
    assert estimators.estimate(s, Detection(consecutive=12), 0.)["Fixed edge"].filtered_hz is None


def test_weak_line_near_nyquist_warns_edge_methods():
    # The strongest-bin measurement is far from the uncertain edge.
    w = receiver.acquire(Receiver(gain=1), .25, lambda t: tone(5e3)(t) + tone(19921.875, .002)(t))
    s = dsp.analyze(w, DSP())
    readings = estimators.estimate(s, Detection(), 0.)
    assert readings["Strongest bin"].valid
    assert readings["Cluster edge"].status == estimators.ALIAS


def test_low_snr_and_filtered_median():
    w = receiver.acquire(Receiver(gain=1), .25, tone(5e3))
    s = dsp.analyze(w, DSP())
    s.frames[1] = np.roll(s.frames[0], 4)
    s.frames[2] = np.roll(s.frames[0], 2)
    measured = estimators.estimate(s, Detection(consecutive=3), 0.)["Strongest bin"]
    assert measured.hz == 5000
    assert measured.filtered_hz == 5000 + 2 * s.spacing
    s.frames[:] = .01
    s.frames[:, 200] = .011
    assert estimators.estimate(s, Detection(), 0.)["Strongest bin"].status == estimators.WEAK


@pytest.mark.parametrize("iq", [False, True])
def test_waveform_round_trip(tmp_path, iq):
    r = Receiver(practical=True, iq=iq, gain=1)
    wave = receiver.acquire(r, .1, tone(5000))
    expected = (np.column_stack((wave.samples.real, wave.samples.imag))
                if iq else wave.samples[:, None])
    for suffix in ("csv", "npy", "wav", "bin"):
        receiver.export(wave, r, tmp_path / f"tone.{suffix}")
    assert np.allclose(np.loadtxt(tmp_path / "tone.csv", delimiter=",", skiprows=1)[:, 1:], expected)
    assert np.array_equal(np.load(tmp_path / "tone.npy"), wave.samples)
    rate, volts = wavfile.read(tmp_path / "tone.wav")
    assert rate == r.rate and np.allclose(volts.reshape(expected.shape), expected)
    codes = np.fromfile(tmp_path / "tone.bin", dtype="<u2")
    assert np.allclose(codes.reshape(expected.shape) * (1 / 4095), expected)
