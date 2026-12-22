"""Phase fitting tests include shifts of time origin and IF nulls."""
import numpy as np
import pytest

from bessel_math import Profile, fft_reference
from coherent import fit_coherent


@pytest.mark.parametrize("beta", [33.088, 383.55, 1000.])
@pytest.mark.parametrize("count", [1, 2, 3])
@pytest.mark.parametrize("iq", [True, False])
def test_shifted_phasors(beta, count, iq):
    p = Profile(count=count, phase=-.41, angle=2.356)
    orders = np.arange(count, int(beta*1.3)+10, count)
    # Independent time reference and known single-pole receiver response.
    h = 1 / (1 + 1j * orders / 31)
    y = fft_reference(orders, beta, .075, p, mixer=None if iq else .93) * h
    fit = fit_coherent(y, 220*count, count, iq=iq, response=h)
    assert fit.status == "VALID"
    assert fit.beta == pytest.approx(beta, abs=1e-7)
    assert fit.hz == pytest.approx(220*beta, abs=2.2e-5)
    np.testing.assert_allclose(fit.complex_predicted, y, atol=1e-10, rtol=0.)
    if not iq and count == 2:
        assert np.isnan(fit.phase)


def test_suppressed_quadrature_and_invalid_input():
    null = fft_reference(np.arange(2, 80, 2), 33.09, .075, Profile(count=2), mixer=np.pi/2)
    for y in (null, [1j], np.ones(24), [0., 1., np.nan, 5.]):
        assert fit_coherent(y, 480., 2, iq=False).status != "VALID"
    assert fit_coherent(np.ones(24), 0.).status == "HARMONIC_AMBIGUITY"
