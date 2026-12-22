"""Numerical checks against independent angular and quadrature references."""
from dataclasses import replace

import numpy as np
import pytest
from scipy.integrate import quad
from scipy.special import airy, jv

from bessel_math import (KINDS, NORMALIZATIONS, Profile, airy_comparison, airy_edge,
                         beta_from, coefficients, fft_reference, integrated,
                         real_mix, reference_integral, series, thirds, waveform)
from config import C, MPH, TAU

R = .075
WAVELENGTH = C / 10.525e9
BETA = beta_from(R, WAVELENGTH)
N = np.arange(-65, 66)


@pytest.mark.parametrize('kind', KINDS)
def test_angular_reference(kind):
    p = Profile(kind, count=2, phase=.41, angle=-1.78, power=.34)
    c = coefficients(N, BETA, R, p)
    np.testing.assert_allclose(c, fft_reference(N, BETA, R, p, 512), atol=2e-13, rtol=0.)
    # Real-only folding needs the negative orders, including their phase.
    y = real_mix(c, c[::-1], .77)
    np.testing.assert_allclose(y, fft_reference(N, BETA, R, p, 512, .77), atol=2e-13, rtol=0.)


def test_point_alias_convergence():
    p = Profile('Point', phase=.55, angle=-.87)
    n = np.arange(-30, 31)
    c = coefficients(n, BETA, R, p)
    e = [max(abs(fft_reference(n, BETA, R, p, samples) - c)) for samples in (64, 80, 128)]
    assert e[0] > .01 and 1e-8 < e[1] < .001 and e[2] < 1e-13
    # Even this noiseless point has sidebands beyond its peak Doppler.
    assert abs(coefficients(35, BETA, R, p)) > .01


@pytest.mark.parametrize('copies', [2, 3, 4])
@pytest.mark.parametrize('kind', ['Point', 'Uniform'])
def test_symmetry(copies, kind):
    p = Profile(kind, count=copies)
    forbidden = N % copies != 0
    c = coefficients(N, BETA, R, p)
    assert not c[forbidden].any()
    assert max(abs(fft_reference(N[forbidden], BETA, R, p))) < 3e-14
    np.testing.assert_allclose(c[~forbidden], copies * coefficients(N[~forbidden], BETA, R, Profile(kind)))


def test_asymmetric_points_break_symmetry():
    p = Profile('Point', 2, points=((1., 1., 0., 0.), (.61, .87, .2, -.17)))
    c = coefficients(N, BETA, R, p)
    assert max(abs(c[N % 2 == 1])) > .1
    np.testing.assert_allclose(c, fft_reference(N, BETA, R, p), atol=1e-13, rtol=0.)


@pytest.mark.parametrize('beta', [0., 1e-6, .999999, 1., BETA, 111.678, 383.5, 1000.])
def test_independent_quadrature(beta):
    # Include the oscillatory interior, negative orders and decaying tail.
    n = np.array([-3, 0, 1, round(beta/2), round(beta), round(beta)+8])
    ref = [reference_integral(i, beta) for i in n]
    np.testing.assert_allclose(integrated(n, beta), ref, rtol=0., atol=1e-12)


def test_broadcast_orders_and_beta():
    beta = np.array([[0.], [12.25], [7.5], [7.5]])
    n = np.array([-9., -4., 0., 1., 6., 1000.])
    expected = [[reference_integral(i, b) for i in n] for b in beta[:, 0]]
    np.testing.assert_allclose(integrated(n, beta), expected, rtol=0., atol=1e-13)
    for order, x in ((.5, 3.), (2, np.nan), (2, -1.), (np.inf, 1.)):
        with pytest.raises(ValueError):
            integrated(order, x)


@pytest.mark.parametrize('norm', NORMALIZATIONS)
def test_scale_and_degenerate_limit(norm):
    p = Profile('Uniform', normalization=norm)
    for beta in [0., 1e-9, BETA]:
        factor = {'Total': 1., 'Per meter': R, 'Dimensionless': beta}[norm]
        # At broadside to the blade all radii have equal phase.
        assert waveform(np.pi/2, beta, R, p) == pytest.approx(factor, abs=1e-13)
        expected = integrated(7, beta) / beta if beta else 0.
        assert coefficients(7, beta, R, p) == pytest.approx(-1j * factor * expected, abs=1e-13)
        np.testing.assert_allclose(coefficients(N, beta, R, p), fft_reference(N, beta, R, p), atol=1e-13)


def test_random_attached_to_rotor():
    p = Profile('Random')
    t = np.linspace(0., TAU, 21)
    np.testing.assert_allclose(waveform(t, BETA, R, p), waveform(t + TAU, BETA, R, p), atol=1e-13)
    assert not np.allclose(waveform(t, BETA, R, p), waveform(t, BETA, R, replace(p, seed=p.seed + 1)))


@pytest.mark.parametrize('p', [.22, 1., 2., 8.])
def test_power_weight_accuracy(p):
    profile = Profile('Power', power=p)
    b = 384.
    dense = coefficients(np.arange(401), b, R, profile)
    for n in (4, 200, 384):
        q = quad(lambda u: u**p * jv(n, b*u), 0, 1, epsabs=1e-13, epsrel=1e-13, limit=100)[0]
        assert coefficients(n, b, R, profile) == pytest.approx((1+p)*q, abs=1e-12)
        assert dense[n] == pytest.approx((1+p)*q, abs=1e-12)


def test_one_third():
    t = thirds()
    assert t['n'][-1] == 1000
    assert np.all(np.diff(t['absolute']) < 0)
    assert 0 < t['relative'][-1] < .0025
    assert t['b'][-1] == pytest.approx(reference_integral(1000, 1000), abs=1e-12)
    # Amplitude and power thresholds need distinct axis conversions.
    assert (1/3)**2 == pytest.approx(1/9)
    assert 20*np.log10(1/3) == pytest.approx(10*np.log10(1/9))


def test_airy_edge():
    z = np.array([-4., -1., 0., 1., 3., 8.])
    ref = [quad(lambda t: airy(t)[0], a, np.inf, epsabs=1e-13, epsrel=1e-13)[0] for a in z]
    np.testing.assert_allclose(airy_edge(z), ref, atol=2e-13, rtol=0.)
    assert airy_edge(0.) == pytest.approx(1/3, abs=1e-13)
    for beta in [16., 128., 1024.]:
        a = airy_comparison(beta)
        np.testing.assert_allclose(a['z'], (a['n']-beta)*np.cbrt(2/beta))
        edge = abs(a['z']) <= 1
        assert np.all(np.diff(a['airy'][edge]) < 0)
        assert np.all(np.diff(a['b'][edge]) < 0)
        assert max(abs(a['signed'][edge])) < .1*beta**(-2/3)


def test_speed_doppler_and_projection():
    speed = 250 * MPH
    assert speed == pytest.approx(111.76)
    fr = speed / (TAU * R)
    assert fr == pytest.approx(237.16, abs=.01)
    for elevation in (0., np.pi/3, -np.pi/3):
        beta = beta_from(R, WAVELENGTH, elevation)
        projected = speed * abs(np.cos(elevation))
        assert fr * beta == pytest.approx(2 * projected / WAVELENGTH)
        assert beta * fr * WAVELENGTH / (2 * abs(np.cos(elevation))) == pytest.approx(speed)
    data = series(N, BETA, R, fr, WAVELENGTH, Profile('Point'))
    np.testing.assert_allclose(data['frequency'], N * fr)
    np.testing.assert_allclose(data['apparent'], speed * N / BETA)
    np.testing.assert_allclose(data['magnitude'], abs(data['j']))
    np.testing.assert_allclose(data['power'], data['j']**2)
    np.testing.assert_allclose(data['db'], 10*np.log10(data['power']))


def test_midpoint_converges_in_angular_and_time_spectra():
    from bessel_analysis import Options, analyze
    from config import Config, Physical
    from simulation import simulate
    # The analytical source ignores geometry except for R and midpoint
    # spacing, so hold the physical simulation fixed through this check.
    r = simulate(Config(physical=Physical(mesh=.005)))
    stale = ((1., 1., 0., 0.),)
    ref = analyze(r, Options(source="Closed form", oracle=True,
                             profile=Profile(count=2, points=stale)), detail=False)
    assert ref.observed.symmetry == 2
    errors = []
    for mesh in (.005, .001):
        config = replace(r.config, physical=replace(r.config.physical, mesh=mesh))
        data = analyze(replace(r, config=config), Options(source="Sampled blade", oracle=True,
                       profile=Profile("Linear", count=2)), detail=False)
        assert data.options.profile.kind == "Uniform"
        errors.append([np.max(abs(data.spectrum.frames-ref.spectrum.frames)),
                       np.max(abs(data.observed.coeff-ref.observed.coeff))])
    assert np.all(np.array(errors[0]) > 1e-3)
    assert np.all(np.array(errors[1]) < 1e-4)
