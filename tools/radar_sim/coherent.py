"""Exploratory fit to positive complex phasors on an observed harmonic lattice."""
from dataclasses import dataclass, field

import numpy as np
from scipy.fft import fft, next_fast_len
from scipy.optimize import least_squares

from bessel_math import integrated
from config import TAU
from edge_fit import Fit, _anchor, _score, _snr


@dataclass
class CoherentFit(Fit):
    angle: float = np.nan  # mechanical radians modulo symmetry and mixer ambiguities
    complex_predicted: np.ndarray = field(default_factory=lambda: np.empty(0, complex))


def _basis(n, response, iq):
    """Orthogonal linear nuisance columns after factoring out B and rotation.

    IQ admits a single complex gain. For real IF, Re(A i**n) has disjoint
    even and odd supports for Re(A) and Im(A). A two-blade IF cannot recover
    Im(A), so we leave propagation phase undefined in that case.
    """
    i_n = np.array([1., 1j, -1., -1j])[n % 4]
    return response * (i_n[None, :] if iq else np.stack([i_n.real, -i_n.imag]))


def _grid(y, n, basis, iq, multiples):
    """Profile amplitude and time origin out of each coarse beta trial.

    The inner products at equally spaced angles form an FFT. Absolute order
    affects the real projection, hence the phase factor for the first line.
    """
    grid = np.linspace(n[0], n[-1], int(4 * (n[-1] - n[0])) + 1)
    radial = integrated(n, grid[:, None])
    # A real projection oscillates rapidly with the *absolute* harmonic
    # index. An FFT grid alone can miss the right phase wrap, even in
    # noiseless data. Adjacent lines on the same quadrature give a second
    # angle estimate independent of the absolute phase and template scale.
    lag = 1 if iq or np.all(n % 2 == 0) else 2
    demod = y * np.conj(basis.sum(axis=0))
    seed = np.angle(np.vdot(demod[:-lag], demod[lag:])) / lag
    length = next_fast_len(max(128, min(4096, 16 * (len(n) if iq else multiples[-1]))))
    angles = np.append(TAU * np.arange(length) / length, seed)
    start = np.exp(-1j * multiples[0] * angles[:-1])
    energy = np.full((len(grid), length + 1), np.vdot(y, y).real)
    for axis in basis:
        if not np.any(axis):
            continue
        templates = radial * axis
        power = (abs(templates)**2).sum(axis=1, keepdims=True)
        products = y * np.conj(templates)
        dot = fft(products, n=length, axis=1) * start
        extra = np.sum(products * np.exp(-1j * seed * multiples), axis=1)
        dot = np.column_stack((dot, extra))
        projected = abs(dot) if iq else dot.real
        energy -= projected**2 / np.maximum(power, 1e-30)
    k = np.argmin(energy, axis=1)
    return grid, np.maximum(energy[np.arange(len(k)), k], 0.) / len(y), angles[k], energy.size


def fit_coherent(coefficients, spacing, symmetry=1, *, iq=True, response=None,
                 noise=0., span=8, detail=True):
    """Fit unknown beta, angle and gain. No geometry, speed or diameter input.

    coefficients[j-1] belongs to j * spacing Hz in two-sided Fourier units.
    response is an optional calibrated complex transfer at those frequencies.
    It multiplies the prediction, avoiding division by small filter gains.
    """
    y = np.asarray(coefficients, dtype=complex)
    h = np.ones_like(y) if response is None else np.asarray(response, dtype=complex)

    def reject(status, reason):
        return CoherentFit(status, reason, predicted=np.full(y.size, np.nan))

    if (y.ndim != 1 or h.shape != y.shape or not np.isfinite(y).all() or
            not np.isfinite(h).all() or not np.isfinite(noise) or noise < 0):
        return reject("INSUFFICIENT_SIGNAL", "Expected finite phasors and receiver response")
    if (not np.isfinite(spacing) or spacing <= 0 or not np.isfinite(symmetry) or
            symmetry < 1 or int(symmetry) != symmetry):
        return reject("HARMONIC_AMBIGUITY", "Missing harmonic spacing or symmetry")
    if len(y) < 4 or not 4 <= span <= 12:
        return reject("INSUFFICIENT_HARMONICS", "Need four or more measured harmonics")
    if abs(y).max() <= max(4 * noise, 1e-14):
        return reject("INSUFFICIENT_SIGNAL", "No return above the noise floor")
    # Estimate the fitting band in input-referred units. Only correct lines
    # already above the observed noise floor, and skip true filter nulls.
    visible = (abs(y) > 4 * noise) & (abs(h) > 1e-12)
    level = np.divide(abs(y), abs(h), out=np.zeros(y.size), where=visible)
    anchor = _anchor(level, 0.)
    if anchor < 0:
        return reject("INSUFFICIENT_HARMONICS", "No supported cluster of three lines")
    if anchor == len(y)-1:
        return reject("ALIASING_RISK", "Signal reaches the last measured line")

    size = min(len(y), span)
    start = min(max(0, anchor + 1 - size // 2), len(y) - size)
    region = start + np.arange(size)
    symmetry = int(symmetry)
    j = region + 1
    if j[-1] * symmetry > 100000 or symmetry > 32 or j[-1] > 2048:
        return reject("INSUFFICIENT_HARMONICS", "Lattice outside coherent search limits")
    n = j * symmetry
    basis = _basis(n, h[region], iq)
    if np.count_nonzero(abs(h[region]) > 1e-12) < 4:
        return reject("INSUFFICIENT_SIGNAL", "No usable passband around the transition")
    peak = abs(y[region]).max()
    target = y[region] / peak
    grid, curve, angles, trials = _grid(target, n, basis, iq, j)
    best = np.argmin(curve)

    def project(params):
        beta, angle = params
        templates = basis * (integrated(n, beta) * np.exp(1j * j * angle))
        dot = np.sum(target * np.conj(templates), axis=1)
        power = (abs(templates)**2).sum(axis=1)
        gains = (dot if iq else dot.real) / np.maximum(power, 1e-30)
        residual = target - (gains[:, None] * templates).sum(axis=0)
        return gains, residual.view(float)

    # Refine the best sampled basin in modulation index and time origin.
    opt = least_squares(lambda x: project(x)[1], [grid[best], angles[best]],
                        bounds=([grid[0], -np.inf], [grid[-1], np.inf]),
                        ftol=1e-12, xtol=1e-12, gtol=1e-12, max_nfev=50)
    beta, angle = opt.x
    gains, residual = project(opt.x)
    gains *= peak
    gain = gains[0] if iq else complex(*gains)
    fr = spacing / symmetry
    all_n = symmetry * np.arange(1, len(y)+1)
    prediction = ((_basis(all_n, h, iq) * gains[:, None]).sum(axis=0) * integrated(all_n, beta)
                  * np.exp(1j * all_n * (angle / symmetry)))
    cost = np.dot(residual, residual) / size
    mismatch = np.sqrt(cost)
    # Conditional on a correct lattice. Projecting out gain already removes
    # the corresponding nuisance directions from the local Jacobian.
    sigma = np.inf
    if np.linalg.matrix_rank(opt.jac) == 2:
        sigma = np.linalg.norm(np.linalg.pinv(opt.jac)[0]) * max(noise / peak, mismatch)
    minima = np.flatnonzero((curve <= np.r_[np.inf, curve[:-1]]) &
                            (curve < np.r_[curve[1:], np.inf]) &
                            (abs(grid - beta) >= .5 * symmetry))
    alternatives = tuple((float(grid[i]), float(curve[i])) for i in minima[np.argsort(curve[minima])[:6]])
    status, reason = "VALID", ""
    if alternatives and alternatives[0][1] <= cost * 1.08 + (noise / peak)**2 / size + 1e-12:
        status, reason = "MULTIPLE_FIT_MINIMA", "Comparable minima in coherent search"
    elif not opt.success or opt.active_mask[0] or sigma > .75 * symmetry:
        status, reason = "LOW_CONFIDENCE", "Poorly identified coherent edge"
    elif abs(gain) / 3 <= 3 * noise:
        status, reason = "EDGE_BELOW_NOISE", "Fitted edge below the measured floor"
    elif mismatch > .18:
        status, reason = "MODEL_MISMATCH", "Complex RMS exceeds 18% of measured peak"
    snr = _snr(abs(gain) / 3, noise)
    confidence = _score(snr, sigma / symmetry, mismatch) if status == "VALID" else 0.
    result = CoherentFit(status, reason, hz=beta*fr, beta=beta, scale=abs(gain),
                         rms=peak*mismatch, confidence=confidence, predicted=abs(prediction),
                         complex_predicted=prediction, indices=region, alternatives=alternatives,
                         cost=cost, noise=noise, phase=np.angle(gain) if iq or symmetry % 2 else np.nan,
                         angle=(angle % TAU) / symmetry, evaluations=trials+opt.nfev,
                         uncertainty_hz=sigma*fr, snr_db=snr)
    if detail:
        slot = grid.searchsorted(beta)
        result.cost_beta = np.insert(grid, slot, beta)
        result.cost_values = np.insert(curve, slot, cost)
    return result
