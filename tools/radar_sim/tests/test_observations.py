"""Known phasors exercise the observation path before edge estimation."""
from dataclasses import replace

import numpy as np
import pytest

import dsp
from bessel_analysis import Options, analyze
from bessel_math import Profile, waveform
from config import Config, Detection, DSP, Receiver, TAU
from observations import EXTRACTIONS, extract, observe
from receiver import Waveform
from simulation import simulate


FS = 32768.
N = 2048
DF = FS/N
# Distinct phases matter. A magnitude-only check would miss a wrong DFT sign
# or an uncorrected phase ramp when a tone lands between padded FFT bins.
PHASORS = np.array([.4, .66+.31j, .8-.27j, .22+.1j, .7j, .2, .15j, .22-.1j])


def _tones(spacing, coeff=PHASORS, iq=False, samples=N):
    """Two-sided coefficient convention. DC is deliberately large."""
    t = np.arange(samples)/FS
    orders = np.arange(1, len(coeff)+1)
    positive = np.exp(1j*TAU*t[:, None]*spacing*orders) @ coeff
    x = (positive if iq else 2*positive.real) + 3.
    return Waveform(t, positive, x, 0., float(np.std(x)), FS)


@pytest.mark.parametrize("window", dsp.WINDOWS)
def test_direct_dft_corrects_window_gain_at_every_alignment(window):
    # One analytic tone isolates scalloping loss. Disable DC removal here
    # because removing a noninteger-cycle mean also removes some signal.
    settings = DSP(size=N, window=window, remove_dc=False)
    expected = .42-.77j
    for offset in (-.49, -.25, 0., .135, .37, .5):
        hz = (61+offset)*DF
        x = expected*np.exp(1j*TAU*hz*np.arange(N)/FS)
        y = extract(x, FS, settings, hz, 1, "Direct DFT")
        np.testing.assert_allclose(y, [expected], atol=2e-12, rtol=0.)


@pytest.mark.parametrize("method", EXTRACTIONS)
@pytest.mark.parametrize("iq", [True, False])
def test_two_sided_normalization_and_dc_rejection(iq, method):
    wave = _tones(41*DF, iq=iq)
    settings = DSP(size=N)
    spec = dsp.analyze(wave, settings)
    obs = observe(wave, spec, settings, Detection(), 0, method, oracle=(41*DF, 1))
    assert obs.status == "VALID"
    np.testing.assert_allclose(obs.coeff[:len(PHASORS)], PHASORS, atol=2e-10, rtol=0.)
    k = np.searchsorted(spec.hz, 41*DF)
    # The simulator's one-sided display doubles real tones. The positive
    # coefficients used by the complex model have no such doubling.
    assert spec.amplitude[k] == pytest.approx(abs(obs.coeff[0])*(1 if iq else 2))


@pytest.mark.parametrize("iq", [True, False])
def test_nonintegral_turns_amplitude_and_phase(iq):
    spacing = 43.49*DF
    x = _tones(spacing, iq=iq).samples
    errors = {}
    for method in EXTRACTIONS:
        settings = DSP(size=N, window="hann", pad=1 if method == "FFT bin" else 4)
        y = extract(x, FS, settings, spacing, len(PHASORS), method)
        errors[method] = np.max(abs(y-PHASORS))
        if method == "FFT bin":
            # Explicitly expose the raw-bin bias as the baseline.
            assert abs(y[0]) < .9*abs(PHASORS[0])
    assert errors["Joint LS"] < 2e-10
    assert errors["Direct DFT"] < 1e-5  # residual window sidelobes
    assert errors["Peak interpolation"] < 2e-4


@pytest.mark.parametrize("pad", [1, 8])
def test_padding_cannot_separate_overlapping_lines(pad):
    spacing = 1.45*DF
    wave = _tones(spacing)
    settings = DSP(size=N, window="hann", pad=pad)
    s = dsp.analyze(wave, settings)
    band = Detection(min_hz=1., max_hz=(len(PHASORS)+.05)*spacing)
    for method in EXTRACTIONS:
        obs = observe(wave, s, settings, band, 0, method, oracle=(spacing, 1))
        assert obs.bin_hz == DF and obs.lobe_hz == 4*DF
        if method == "Joint LS":
            assert obs.status == "VALID"
            np.testing.assert_allclose(obs.coeff, PHASORS, atol=1e-11, rtol=0.)
        else:
            assert obs.status == "INSUFFICIENT_CAPTURE_DURATION"


@pytest.mark.parametrize("iq", [True, False])
def test_blind_spacing_with_missing_first_line_and_offset_frame(iq):
    spacing = 41.135*DF
    coeff = PHASORS.copy()
    coeff[0] = 0.
    wave = _tones(spacing, coeff, iq, samples=2*N)
    settings = DSP(size=N, window="hann", pad=4, overlap=.5)
    s = dsp.analyze(wave, settings)
    obs = observe(wave, s, settings, Detection(), 1, "Direct DFT")
    assert obs.status == "VALID"
    assert obs.spacing == pytest.approx(spacing, abs=1e-4)
    assert obs.stability < 1e-5
    assert np.isfinite(obs.spacing_sigma)
    assert obs.hz[-1] < FS/2
    candidates = [c for c in obs.candidates if c["spacing"] == obs.spacing]
    assert {c["symmetry"] for c in candidates} == set(range(1, 7))
    for c in candidates:
        assert c["missing"] == 1
        assert c["supported"] == list(range(2, len(coeff)+1))
        assert c["fr"]*c["symmetry"] == pytest.approx(obs.spacing)
    # Phase is measured relative to this frame's first sample.
    j = np.arange(1, len(coeff)+1)
    expected = coeff * np.exp(1j*TAU*spacing*j*(N//2)/FS)
    np.testing.assert_allclose(obs.coeff[:len(coeff)], expected, rtol=0., atol=1e-5)


def test_oracle_cannot_repair_clipping_or_underresolved_regression():
    wave = _tones(40.*DF)
    settings = DSP(size=N)
    s = dsp.analyze(wave, settings)
    clipped = observe(replace(wave, clipping=.25), s, settings, Detection(), 0,
                      "Direct DFT", oracle=(20.*DF, 2))
    assert clipped.status == "ADC_CLIPPING"
    with pytest.raises(ValueError, match="INSUFFICIENT_CAPTURE_DURATION"):
        extract(wave.samples, FS, settings, .9*DF, 10, "Joint LS")
    with pytest.raises(ValueError, match="TOO_MANY_TONES"):
        extract(wave.samples, FS, settings, 2*DF, 257, "Joint LS")


@pytest.mark.parametrize("oracle", [None, (20.*DF, 2)])
def test_bad_samples_or_bins_refuse_measurement(oracle):
    wave = _tones(40.*DF)
    settings = DSP(size=N)
    s = dsp.analyze(wave, settings)
    broken = wave.samples.copy()
    broken[10] = np.nan
    bins = s.frames.copy()
    bins[0, 10] = np.inf
    for w, spectrum in ((replace(wave, samples=broken), s),
                        (wave, replace(s, frames=bins)),
                        (replace(wave, samples=wave.samples[:-1]), s)):
        bad = observe(w, spectrum, settings, Detection(), 0, "Direct DFT", oracle=oracle)
        assert bad.status == "INSUFFICIENT_SIGNAL"
        assert not bad.coeff.size


def test_frame_to_frame_rate_change_rejects_unstable_lattice():
    a, b = _tones(40.*DF), _tones(43.*DF)
    wave = replace(a, time=np.arange(2*N)/FS, samples=np.r_[a.samples, b.samples])
    settings = DSP(size=N, overlap=0.)
    s = dsp.analyze(wave, settings)
    obs = observe(wave, s, settings, Detection(), 0, "Direct DFT")
    assert obs.stability == pytest.approx(.075, abs=1e-6)
    assert obs.status == "HARMONIC_AMBIGUITY"


def test_blind_adc_fit_does_not_follow_changed_truth():
    # Keep every measured sample fixed while changing simulated diameter,
    # RPM, tooth count, the synthetic field and independent tachometer
    # assumptions. Only the forward reference and error labels may follow.
    c = Config(receiver=Receiver(rate=FS), dsp=DSP(size=N, pad=4))
    r = simulate(c)
    z = waveform(TAU*r.wave.time*237.162+1.11, 33.088, .075, Profile(count=2))
    wave = replace(r.wave, samples=z.real+.14, clipping=0.)
    r = replace(r, wave=wave, spectrum=dsp.analyze(wave, c.dsp))
    changed = replace(c, physical=replace(c.physical, diameter=.45, teeth=5),
                      rpm=600., speed=1., detection=replace(c.detection, repeats=5, assumed_diameter=.9))
    fake = replace(r, config=changed, mesh=replace(r.mesh, radius=.225), omega=TAU*10,
                   wave=replace(wave, field=np.zeros_like(wave.field)), field=np.zeros_like(r.field))
    options = Options(source="ADC", oracle=False, symmetry=0)
    a, b = (analyze(x, options, detail=False) for x in (r, fake))
    assert a.edge_hz != b.edge_hz and a.beta != b.beta and a.fr != b.fr
    np.testing.assert_array_equal(a.observed.coeff, b.observed.coeff)
    assert a.observed.spacing == b.observed.spacing == pytest.approx(474.324, abs=.001)
    assert a.observed.symmetry == b.observed.symmetry == 2
    assert a.fits["Bessel"].status == "VALID"
    assert a.fits["Bessel"].hz == pytest.approx(237.162*33.088, abs=.01)
    for name in a.fits:
        assert a.fits[name].status == b.fits[name].status
        np.testing.assert_equal(a.fits[name].hz, b.fits[name].hz)
