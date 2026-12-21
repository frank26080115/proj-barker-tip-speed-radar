"""Check the spectral overlay analytically without opening a Qt window."""
from types import SimpleNamespace

import numpy as np
import pytest

from config import Config, DSP, Receiver
from dsp import analyze
from receiver import acquire
from visualization import angular_spectrum


@pytest.mark.parametrize("iq", [False, True])
@pytest.mark.parametrize("sign", [-1, 1])
def test_angular_overlay_matches_one_full_turn(iq, sign):
    # The sample record and angular table span one identical turn in
    # opposite directions for CW motion. Only I/Q retains the sign.
    r = Receiver(iq=iq, phase=.61, gain=4., rate=51200.)
    c = Config(receiver=r, dsp=DSP(size=512, window="boxcar", remove_dc=False))
    omega = sign * 2 * np.pi * 100
    angles = np.arange(512) * (2 * np.pi / 512)

    def field(theta):
        return .04j + .3 * np.exp(3j * theta) - .1j * np.exp(-2j * theta)

    result = SimpleNamespace(config=c, field=field(angles), omega=omega)
    hz, volts = angular_spectrum(result)
    sampled = acquire(r, .01, lambda t: field(omega * t))
    fft = analyze(sampled, c.dsp)
    assert hz[np.argmax(volts)] == pytest.approx(sign * 300 if iq else 300)
    order = np.argsort(hz)
    np.testing.assert_allclose(hz[order], fft.hz)
    np.testing.assert_allclose(volts[order], fft.amplitude, atol=1e-14)
