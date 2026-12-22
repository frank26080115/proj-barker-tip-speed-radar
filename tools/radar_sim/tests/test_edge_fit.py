"""Test the inverse problem separately from signal generation and FFT leakage."""
from dataclasses import replace

import numpy as np
import pytest

from bessel_math import integrated, reference_integral
import edge_fit as ef


def data(beta=33.1, symmetry=2):
    n = np.arange(symmetry, 85, symmetry)
    return n*137., abs(integrated(n, beta)), 137.*symmetry, symmetry


@pytest.mark.parametrize("symmetry", [1, 2, 3, 4, 5, 6])
@pytest.mark.parametrize("beta", [21.375, 37.621, 59.932])
def test_exact_recovers_non_integer_order(symmetry, beta):
    x, a, spacing, n = data(beta, symmetry)
    result = ef.fit_all(x, 3.7*a, spacing, n, 0.)["Bessel"]
    assert result.status == "VALID"
    assert result.beta == pytest.approx(beta, abs=1e-6)
    assert result.scale == pytest.approx(3.7, rel=1e-6)
    assert result.hz == pytest.approx(137*beta)
    assert result.rms < 1e-6
    assert result.cost_values.min() == pytest.approx(result.cost)
    assert result.predicted.shape == x.shape
    assert np.array_equal(result.indices, np.arange(8)+result.indices[0])


@pytest.mark.parametrize("loss", ef.LOSSES)
@pytest.mark.parametrize("observation", ef.OBSERVATIONS)
def test_independent_quadrature_and_nuisance_parameters(loss, observation):
    beta, scale, phase = 31.19, 2.3, .49
    n = np.arange(1, 56)
    y = scale*abs(np.array([reference_integral(k, beta) for k in n]))
    noise = 0.
    if observation in ("Floor", "Power"):
        noise = .01
        y = np.hypot(y, noise)
    if observation == "Real mixer":
        y *= abs(np.cos(phase + n*np.pi/2))
    settings = ef.FitSettings(loss=loss, observation=observation)
    result = ef.fit_all(n*130., y, 130., 1, noise, settings)["Bessel"]
    assert result.status == "VALID"
    assert result.beta == pytest.approx(beta, abs=1e-6)
    assert result.scale == pytest.approx(scale, abs=1e-6)
    if observation == "Real mixer":
        assert result.phase == pytest.approx(phase, abs=1e-6)


def test_single_parity_mixer_cannot_resolve_phase():
    result = ef.fit_all(*data(), 0., ef.FitSettings(observation="Real mixer"))
    assert np.isnan(result["Bessel"].phase)
    assert result["Bessel"].scale == pytest.approx(1.)


def test_reference_is_never_an_input_to_the_optimizers():
    settings = ef.FitSettings(norm="Theoretical")
    first = ef.fit_all(*data(), 0., settings, 1.)
    second = ef.fit_all(*data(), 0., settings, 2.)
    assert first["Crossing"].hz != second["Crossing"].hz
    for name in ef.METHODS[1:]:
        assert first[name].beta == second[name].beta
        assert first[name].scale == second[name].scale
    unavailable = ef.fit_all(*data(), 0., settings)
    assert unavailable["Crossing"].status != "VALID"
    assert np.isnan(unavailable["Crossing"].hz)


def test_normalizations_use_distinct_regions_and_linear_magnitudes():
    f, a, spacing, n = data()
    settings = ef.FitSettings(manual=(400., 1000.), trim=.25)
    fits = ef.fit_all(f, a, spacing, n, 0., settings)
    values = ef.references(f, a, settings, 1., fits)
    assert tuple(values) == ef.NORMS
    assert np.isfinite(list(values.values())).all()
    assert values["Max"] == a.max()
    assert values["Scale"] == pytest.approx(1.)
    assert values["Manual"] == np.median(a[(f >= 400.) & (f <= 1000.)])
    interior = a[(f >= .25*137*32) & (f <= .75*137*32)]
    k = int(.25*len(interior))
    assert values["Trimmed"] == np.sort(interior)[k:-k].mean()
    crossing = fits["Crossing"]
    assert crossing.threshold_sensitivity_hz > 0
    assert crossing.reference_sensitivity_hz > 0
    assert -1 <= fits["Airy"].residual_lag <= 1
    assert crossing.threshold**2 == pytest.approx(values["Median"]**2/9)
    assert 20*np.log10(crossing.threshold/crossing.scale) == pytest.approx(-9.542425, abs=1e-6)


@pytest.mark.parametrize("mode", ef.INTERPOLATIONS)
@pytest.mark.parametrize("smoothing", ef.SMOOTHINGS)
def test_thresholds_reuse_the_interactive_bracket(mode, smoothing):
    f, a, spacing, n = data()
    settings = ef.FitSettings(interpolation=mode, smoothing=smoothing)
    fit = ef.fit_all(f, a, spacing, n, 0., settings)["Crossing"]
    ratios = np.append(np.arange(1, 100)*.01, 1/3)
    speed, status = ef.thresholds(f, a, 0., settings, fit.scale, ratios)
    assert fit.status == status[-1] == "VALID"
    assert fit.hz == pytest.approx(speed[-1], abs=1e-6)
    assert 0. <= fit.fraction <= 1.
    assert len(fit.curve_hz) == len(fit.curve_magnitude) > 1
    assert f[fit.indices[0]] <= fit.hz <= f[fit.indices[1]]
    assert np.isfinite(speed[status == "VALID"]).all()


def test_power_interpolation_has_a_linear_magnitude_threshold():
    y = np.array([1., 1., 1., .5, .25, 0., 0.])
    hz = np.arange(1, len(y)+1)*100
    settings = ef.FitSettings(interpolation="Power")
    estimate, status = ef.thresholds(hz, y, 0., settings, 1., [1/3])
    assert status[0] == "VALID"
    assert estimate[0] == pytest.approx(400+100*(.5**2-1/9)/(.5**2-.25**2))


def test_isolated_spur_does_not_redefine_the_edge():
    f, amplitude, spacing, n = data()
    reference = ef.fit_all(f, amplitude, spacing, n, 0.)
    amplitude[-3] = 100.
    spur = ef.fit_all(f, amplitude, spacing, n, 0.)
    for method in ef.METHODS:
        assert spur[method].hz == reference[method].hz


def test_alias_missing_support_and_nonfinite_observations():
    f, a, spacing, n = data()
    for values, status in [
        (np.zeros_like(a), "INSUFFICIENT_SIGNAL"),
        (np.ones_like(a), "ALIASING_RISK"),
        (np.full_like(a, np.nan), "INSUFFICIENT_SIGNAL"),
        (np.full_like(a, np.inf), "INSUFFICIENT_SIGNAL"),
        (np.r_[1., 0., 0., 0., 1., 0.], "INSUFFICIENT_HARMONICS"),
    ]:
        fits = ef.fit_all(f[:len(values)], values, spacing, n, 0.)
        assert all(r.status == status and np.isnan(r.hz) for r in fits.values())
        _, flags = ef.thresholds(f[:len(values)], values, 0., ef.FitSettings(), 1., [1/3])
        assert "VALID" not in flags
    assert ef.fit_all(f+1., a, spacing, n, 0.)["Bessel"].status == "HARMONIC_AMBIGUITY"
    assert ef.fit_all(f, a, spacing, n, 1.)["Crossing"].status == "INSUFFICIENT_SIGNAL"


def test_competing_blade_radii_are_flagged_as_ambiguous():
    orders = np.arange(2, 52, 2)
    y = .58*abs(integrated(orders, 8.))+.42*abs(integrated(orders, 12.))
    fit = ef.fit_all(orders*100., y, 200., 2, 0.)["Bessel"]
    assert fit.status == "MULTIPLE_FIT_MINIMA"
    assert abs(fit.beta-fit.alternatives[0][0]) >= 1.
    assert fit.confidence == 0


@pytest.mark.parametrize("span", [4, 8, 12])
def test_embedded_table_and_resolution(span):
    assert ef.embedded_table().nbytes < 16*1024
    fit = ef.fit_all(*data(), 0., ef.FitSettings(span=span))
    assert fit["Embedded"].status == "VALID"
    assert fit["Embedded"].evaluations == 32*(span-1)+1
    assert abs(fit["Embedded"].beta-fit["Bessel"].beta) < .25
    assert len(fit["Embedded"].indices) == span


def test_free_width_does_not_require_a_chosen_symmetry():
    x, a, spacing, n = data()
    f = ef.fit_all(x, a, spacing, n, 0.)
    g = ef.fit_all(x, a, spacing, 3, 0.)
    for name in ("Free Airy", "Empirical"):
        assert f[name].hz == pytest.approx(g[name].hz, rel=1e-5)
        assert f[name].width_hz == pytest.approx(g[name].width_hz, rel=1e-5)
        assert -1 <= f[name].correlation <= 1


def test_logistic_reports_requested_fraction():
    x = np.arange(1., 40.)
    y = 2./(1.+np.exp((x-18.)/1.1))
    settings = ef.FitSettings(ratio=.5)
    middle = ef.fit_all(x, y, 1., 1, 0., settings)["Empirical"]
    lower = ef.fit_all(x, y, 1., 1, 0., replace(settings, ratio=.25))["Empirical"]
    assert middle.hz == pytest.approx(18., abs=.02)
    assert lower.hz == pytest.approx(18.+1.1*np.log(3.), abs=.02)
