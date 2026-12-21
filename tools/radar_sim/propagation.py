"""One-way Gaussian field pattern and coherent two-leg propagation."""

from math import atan2, cos, exp, log, pi, sin

import numpy as np
from numba import njit


@njit(cache=True)
def antenna(dx, dy, pointing, width, height=0., elevation=0.):
    """Field gain about the tilted boresight. Positive height points down."""
    if width == 0:
        return 1.
    # Signed angle relative to boresight (-sin(pointing),cos(pointing)).
    c, s = cos(pointing), sin(pointing)
    across, forward = -c * dx - s * dy, -s * dx + c * dy
    if elevation:
        ce, se = cos(elevation), sin(elevation)
        vertical = height*ce - forward*se
        angle = atan2((across**2 + vertical**2)**.5, forward*ce + height*se)
    else:
        angle = atan2(across, forward)
    return exp(-2. * log(2.) * (angle / width) ** 2)


@njit(cache=True)
def path(k, tx_range, rx_range):
    """Two-leg phase and geometric spreading. Distances and wavelength in m."""
    phase = -k * (tx_range + rx_range)
    return complex(cos(phase), sin(phase)) / (tx_range * rx_range)


def point_field(wavelength, ranges, strength=1.):
    """Monostatic isotropic reference point at one or more changing ranges."""
    r = np.asarray(ranges, dtype=float)
    if np.any(r <= 0):
        raise ValueError("Point range must be positive")
    return _points(2 * pi / wavelength, r.ravel()).reshape(r.shape) * strength


@njit(cache=True, nogil=True)
def _points(k, ranges):
    out = np.empty(len(ranges), dtype=np.complex128)
    for i, r in enumerate(ranges):
        out[i] = path(k, r, r)
    return out
