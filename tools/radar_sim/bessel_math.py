"""Far-field, constant-illumination models A-D. SI units, radians, complex fields.

Fourier convention s(theta) = sum C_n exp(i n theta). Angular positions rotate
with the target. No receiver gain, ADC effects, window, or peak normalization.
"""
from dataclasses import dataclass
from functools import lru_cache
import math

import numpy as np
from scipy.fft import fft, next_fast_len
from scipy.integrate import quad
from scipy.interpolate import CubicSpline
from scipy.special import airy, itairy, jv, roots_jacobi

from config import TAU


KINDS = ('Point', 'Uniform', 'Linear', 'Quadratic', 'Decreasing', 'Power',
         'Hub', 'Tip', 'Outer', 'Piecewise', 'Blade + tip', 'Random')
NORMALIZATIONS = ('Total', 'Per meter', 'Dimensionless')
CARRIERS = (10.525e9, 24.125e9, 60e9, 77e9, 122e9)
_I = np.array([1., 1j, -1., -1j])


@dataclass(frozen=True)
class Profile:
    """Equal copies, with optional per-point overrides and radial weights.

    Each points row gives amplitude, radius/R, perturbation from the evenly
    spaced angle and scattering phase. Both angles are in radians. Each
    regions row gives inner radius/R, outer radius/R and relative strength.
    """
    kind: str = 'Uniform'
    count: int = 1
    normalization: str = 'Total'
    phase: float = 0.
    angle: float = 0.
    power: float = 2.
    inner: float = .5
    seed: int = 42
    tip: float = 1.
    regions: tuple = ((0., .5, 1.), (.5, 1., .25))
    points: tuple = ()

    def __post_init__(self):
        if self.kind not in KINDS or self.normalization not in NORMALIZATIONS:
            raise ValueError('Unknown scattering profile or normalization')
        if not isinstance(self.count, (int, np.integer)) or self.count < 1:
            raise ValueError('Expected at least one scatterer')
        if not all(map(math.isfinite, (self.power, self.inner, self.tip, self.angle, self.phase))):
            raise ValueError('Profile parameters must be finite')
        if self.power < 0 or not 0 <= self.inner < 1 or self.tip < 0 or self.seed < 0:
            raise ValueError('Invalid radial profile or seed')
        if self.kind == 'Point' and self.points:
            if len(self.points) != self.count:
                raise ValueError('Provide one scatterer row per point')
            for amplitude, u, angle, phase in self.points:
                if not 0 <= u <= 1 or amplitude < 0 or not all(map(math.isfinite, (amplitude, angle, phase))):
                    raise ValueError('Invalid scatterer')
        if self.kind == 'Piecewise':
            for lo, hi, strength in self.regions:
                if not 0 <= lo < hi <= 1 or not math.isfinite(strength):
                    raise ValueError('Expected a radial interval within [0,1] and finite weight')


def beta_from(radius, wavelength, elevation=0.):
    """Phase excursion in radians for the maximum projected radius."""
    if radius < 0 or wavelength <= 0 or not all(map(math.isfinite, (radius, wavelength, elevation))):
        raise ValueError('Invalid length or viewing angle')
    return 2 * TAU * radius * abs(math.cos(elevation)) / wavelength


def _orders(n):
    a = np.asarray(n)
    if a.dtype.kind not in 'iu' and (a.dtype.kind != 'f' or not np.all(np.isfinite(a) & (a == np.floor(a)))):
        raise ValueError('Expected integer orders')
    return a.astype(np.int64, copy=False)


def reference_integral(n, beta):
    """Independent adaptive quadrature. Subdivide long oscillatory intervals."""
    n = int(_orders(n))
    if not math.isfinite(beta) or beta < 0:
        raise ValueError('Expected nonnegative finite beta')
    parts = np.linspace(0., beta, max(1, math.ceil(beta / 32)) + 1)
    return math.fsum(quad(lambda x: jv(n, x), a, b, epsabs=2e-13, epsrel=2e-13)[0]
                     for a, b in zip(parts, parts[1:]))


@lru_cache(maxsize=24)
def _angles(length):
    return np.cos(TAU * np.arange(length) / length)


@lru_cache(maxsize=768)
def _integrals(beta):
    """All nonnegative orders up to the exponentially small tail.

    2 J'_m = J_(m-1) - J_(m+1) telescopes to
    B(n,beta) = 2 (J_(n+1) + J_(n+3) + ...), for n >= 0.
    Evaluate the sequence of J's via Jacobi-Anger on an oversampled circle.
    Unlike taking an FFT of the *blade*, this needs only the point response.
    The spare orders put both truncation and circular aliases below roundoff
    at the tested modulation indices. Test both against direct quadrature.
    """
    if not 0 <= beta <= 1e5:
        raise ValueError('Expected finite beta in [0, 100000]')
    last = int(math.ceil(beta + 14 * np.cbrt(beta) + 24))
    orders = np.arange(last + 1)
    if beta < 1:
        # Retain relative precision as all but the DC term approach zero.
        j = jv(orders, beta)
    else:
        length = next_fast_len(2 * last + 2)
        spectrum = fft(np.exp((1j * beta) * _angles(length)), norm='forward')
        j = (spectrum[:last + 1] * _I[-orders % 4]).real
    result = np.zeros(last + 1)
    for first in (0, 1):
        result[first:last:2] = 2 * np.cumsum(j[first + 1::2][::-1])[::-1]
    result.flags.writeable = False
    return result


def integrated(n, beta):
    """Signed integral of J_n from 0 to beta. Broadcast orders and beta."""
    n, beta = _orders(n), np.asarray(beta, dtype=float)
    index = np.abs(n)
    sign = np.where((n < 0) & (n % 2 != 0), -1., 1.)
    if beta.ndim == 0:
        return sign * np.take(_integrals(float(beta)), index, mode='clip')
    # A coarse search typically evaluates the same orders at many beta
    # values. Reuse one row per beta, without allocating a beta x max(n) LUT.
    b, index = np.broadcast_arrays(beta, index)
    flat = b.ravel()
    perm = np.argsort(flat, kind='stable')
    groups = np.split(perm, 1 + np.flatnonzero(np.diff(flat[perm])))
    result = np.empty(b.size)
    indices = index.ravel()
    for rows in groups:
        if rows.size:
            table = _integrals(float(flat[rows[0]]))
            result[rows] = table[np.minimum(indices[rows], table.size - 1)]
    return sign * result.reshape(b.shape)


@lru_cache(maxsize=1)
def _airy_integral():
    # Integrate backwards to avoid subtractive cancellation in the positive
    # tail. The remaining integral above 24 is below 1e-35. scipy.itairy
    # loses accuracy for moderate positive arguments on some SciPy builds.
    x = np.linspace(-24., 64., 44_001)
    return CubicSpline(x, airy(-x)[0]).antiderivative()


def airy_edge(z):
    """Integral from z to infinity of Ai(t). Local B approximation near n=beta."""
    z = np.asarray(z, dtype=float)
    out = _airy_integral()(np.clip(-z, -24., 64.))
    low = z < -64
    if np.any(low):
        out[low] = 1 / 3 + itairy(-z[low])[2]
    return out


def real_mix(positive, negative, phase=0.):
    """C_n and C_-n -> Y_n for y = Re{exp(i phase) s}."""
    rotation = np.exp(1j * np.asarray(phase))
    return .5 * (rotation * positive + np.conj(rotation * negative))


@lru_cache(maxsize=32)
def _intervals(p):
    if p.kind == 'Outer':
        return ((p.inner, 1., 1.),)
    if p.kind == 'Piecewise':
        return p.regions
    if p.kind == 'Random':
        # One random scene, attached to 64 radial cells of the rotor.
        rng = np.random.default_rng(p.seed)
        weights = (rng.normal(size=64) + 1j * rng.normal(size=64)) / math.sqrt(2.)
        return tuple((i / 64, (i + 1) / 64, w) for i, w in enumerate(weights))
    if p.kind in ('Uniform', 'Blade + tip'):
        return ((0., 1., 1.),)
    return ()


@lru_cache(maxsize=64)
def _nodes(kind, power, size):
    # Jacobi nodes absorb u**p into the measure. Fractional powers are
    # allowed, so approximating u**p as a polynomial near zero is risky.
    p = {'Linear': 1., 'Quadratic': 2., 'Power': power, 'Tip': 8.}.get(kind, 0.)
    x, w = roots_jacobi(size, 0., p)
    u, w = .5 * (x + 1), w / (2. ** (p + 1))
    if kind == 'Decreasing':
        w *= 1. - u
    if kind == 'Hub':
        w *= .1 + (1. - u)**8
    return u, w


@lru_cache(maxsize=32)
def _weighted_orders(kind, power, beta):
    """Batched Jacobi-Anger transforms for a dense, smooth-profile grid."""
    u, w = _nodes(kind, power, math.ceil(.5 * beta) + 32)
    last = int(math.ceil(beta + 14 * np.cbrt(beta) + 24))
    length = next_fast_len(2 * last + 2)
    q = (1j * beta) * _angles(length)
    series = np.zeros(last + 1, dtype=complex)
    for i in range(0, len(u), 32):
        z = np.exp(q[None, :] * u[i:i + 32, None])
        s = fft(z, axis=1, norm='forward')[:, :last]
        series[:last] += np.sum(w[i:i + 32, None] * s, axis=0)
    return (series * _I[-np.arange(last + 1) % 4]).real


def _blade(argument, beta, radius, p, angular):
    """Integrate in u = r/R using closed intervals or smooth quadrature."""
    intervals = _intervals(p)
    out = np.zeros_like(argument, dtype=complex)
    mass = 0.
    if angular:
        q = beta * np.cos(argument)
    for lo, hi, w in intervals:
        span = hi - lo
        mass += abs(w) * span
        if angular:
            # np.sinc(x) uses sin(pi*x)/(pi*x), including its limit at zero.
            term = span * np.exp(.5j * (lo + hi) * q) * np.sinc(span * q / TAU)
        elif beta == 0:
            term = span * (argument == 0)
        else:
            term = integrated(argument, beta * hi)
            if lo:
                term -= integrated(argument, beta * lo)
            term /= beta
        out += w * term
    if not intervals and p.kind != 'Piecewise':
        # Increase order with oscillation rate. Bound temporary storage for
        # long time traces and high carrier frequencies.
        nodes, weights = _nodes(p.kind, p.power, math.ceil(.5 * beta) + 32)
        mass = weights.sum()
        if not angular and argument.size > 40 and beta >= 1:
            # A J_n call per (node,order) becomes expensive at mm-wave
            # carriers. Sum batches of all signed orders from point FFTs.
            table = _weighted_orders(p.kind, p.power, beta)
            sign = np.where((argument < 0) & (argument % 2 != 0), -1., 1.)
            out += sign * np.take(table, np.abs(argument), mode='clip')
        else:
            for i in range(0, nodes.size, 32):
                u, w = nodes[i:i + 32], weights[i:i + 32]
                values = np.exp(1j * q[..., None] * u) if angular else jv(argument[..., None], beta * u)
                out += np.sum(values * w, axis=-1)
    if p.kind == 'Blade + tip':
        mass += p.tip
        out += p.tip * (np.exp(1j * q) if angular else jv(argument, beta))
    # Total is unit integrated absolute strength PER blade. Scaling is
    # independent of harmonic order, receiver phase and spectrum peaks.
    factor = {'Total': 1. / mass if mass else 0., 'Per meter': radius, 'Dimensionless': beta}
    return out * factor[p.normalization]


def _copies(p):
    for i in range(p.count):
        a, u, offset, phase = p.points[i] if p.kind == 'Point' and p.points else (1., 1., 0., 0.)
        yield a * np.exp(1j * (phase + p.phase)), u, p.angle + TAU * i / p.count + offset


def _check(beta, radius):
    if not math.isfinite(beta) or beta < 0 or not math.isfinite(radius) or radius < 0:
        raise ValueError('Expected finite nonnegative beta and radius')


def coefficients(n, beta, radius, profile=Profile()):
    """Complex C_n, evaluated at signed integer orders."""
    _check(beta, radius)
    n, p = _orders(n), profile
    if p.kind == 'Point' and p.points:
        return _I[n % 4] * sum(a * jv(n, beta * u) * np.exp(1j * n * theta)
                               for a, u, theta in _copies(p))
    radial = jv(n, beta) if p.kind == 'Point' else _blade(n, beta, radius, p, False)
    # Exact roots-of-unity sum protects true symmetry nulls from roundoff.
    copies = np.where(n % p.count == 0, p.count, 0)
    return _I[n % 4] * radial * copies * np.exp(1j * (n * p.angle + p.phase))


def waveform(theta, beta, radius, profile=Profile()):
    """Independent time reference. theta is mechanical rotation angle."""
    _check(beta, radius)
    theta = np.asarray(theta, dtype=float)
    out = np.zeros_like(theta, dtype=complex)
    for a, u, offset in _copies(profile):
        x = theta + offset
        if profile.kind == 'Point':
            out += a * np.exp(1j * beta * u * np.cos(x))
        else:
            out += a * _blade(x, beta, radius, profile, True)
    return out


def series(n, beta, radius, fr, wavelength, profile=Profile()):
    """Signed harmonic axis and apparent velocity for a diagnostic table."""
    n = _orders(n)
    c = coefficients(n, beta, radius, profile)
    mag = np.abs(c)
    with np.errstate(divide='ignore'):
        db = 20 * np.log10(mag)
    return dict(n=n, j=jv(n, beta), b=integrated(n, beta), coefficient=c, magnitude=mag,
                power=mag**2, db=db, frequency=n * fr, apparent=n * fr * wavelength / 2)


def fft_reference(n, beta, radius, profile=Profile(), samples=4096, mixer=None):
    """Exactly one turn. Deliberately allow sparse grids to expose aliasing."""
    field = waveform(TAU * np.arange(samples) / samples, beta, radius, profile)
    if mixer is not None:
        field = (np.exp(1j * mixer) * field).real
    return fft(field, norm='forward')[_orders(n) % samples]


def thirds():
    n = np.arange(1, 1001)
    b = integrated(n, n)
    signed = b - 1 / 3
    return dict(n=n, b=b, signed=signed, absolute=np.abs(signed), relative=3 * np.abs(signed))


def airy_comparison(beta):
    """Local Airy errors at physical integer orders, restricted to |z| <= 4."""
    if not math.isfinite(beta) or beta <= 0:
        raise ValueError('Expected positive finite beta')
    width = np.cbrt(beta / 2)
    n = np.arange(max(0, math.ceil(beta - 4 * width)), math.floor(beta + 4 * width) + 1)
    z = (n - beta) / width
    b = integrated(n, beta)
    estimate = airy_edge(z)
    return dict(n=n, b=b, z=z, airy=estimate, signed=estimate - b)
