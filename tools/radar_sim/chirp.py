"""Fit short pieces of a rotating reflector's Doppler directly to real IF."""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import least_squares

from config import TAU
import dual_rate


# Peak Doppler / shaft Hz is a phase modulation index in radians. This
# search covers about 580 mm swept diameter at 10.525 GHz, at any RPM.
# It is independent of both the virtual target and the operator's tape.
MAX_INDEX = 128.


@dataclass
class Fits:
    rotation: float
    rate: float
    centers: np.ndarray          # sample numbers in the fast burst
    offsets: np.ndarray          # sample numbers relative to the center
    model: np.ndarray            # fitted volts, including local background
    f: np.ndarray                # signed center Hz, sign arbitrary for real IF
    g: np.ndarray                # center Hz/s divided by shaft rad/s
    quality: np.ndarray          # fraction of detrended energy explained
    cycles: np.ndarray           # absolute phase travel in cycles
    rms: np.ndarray              # detrended input volts

    @property
    def peak(self):
        return np.hypot(self.f, self.g)

    def curve(self, i, samples):
        """Project one local solution onto the time axis of the burst."""
        angle = (samples-self.centers[i]) * (TAU*self.rotation/self.rate)
        return abs(self.f[i]*np.cos(angle) + self.g[i]*np.sin(angle))

    def accepted(self, fit_min=80, floor=5, min_cycles=2.5):
        return ((self.quality >= fit_min/100) & (self.rms >= self.rms.max()*floor/100)
                & (self.cycles >= min_cycles) & (self.peak < self.rate/2)
                & (self.peak < MAX_INDEX*self.rotation))


def _detrend(rows, t):
    """Remove the best constant and linear background from each row."""
    return rows - rows.mean(axis=1, keepdims=True) - ((rows@t)/(t@t))[:, None]*t


def _seeds(y, t, a, b, limit):
    # Search center frequency and chirp rate together. A conventional FFT
    # seed struggles when the sweep spans several bins. Reversing both
    # signs is redundant for real ADC samples with an unknown mixer phase.
    # Use a sparse grid only for initialization on very long captures.
    stride = max(1, len(t)//384)
    h = len(t)//2
    index = h + stride*np.arange(-(h//stride), h//stride+1)
    t, a, b, y = t[index], a[index], b[index], y[:, index]
    da, db = .9/a[-1], 1.5/b[-1]
    n = int(np.ceil(limit/db))
    alpha, beta = np.meshgrid(np.arange(0, limit+da, da), np.arange(-n, n+1)*db)
    # Include zero center frequency for windows straddling a reversal.
    search = (np.hypot(alpha, beta) <= limit+da) & ((alpha > 0) | (beta > 0))
    alpha, beta = alpha[search], beta[search]
    phase = alpha[:, None]*a + beta[:, None]*b

    # Solve the two linear mixer coefficients for every grid candidate
    # against every window. Pick the strongest projection in each window.
    u, v = _detrend(np.cos(phase), t), _detrend(np.sin(phase), t)
    uu, uv, vv = [z.sum(axis=1)[:, None] for z in (u*u, u*v, v*v)]
    det = uu*vv-uv*uv
    yu, yv = u@y.T, v@y.T
    p, q = (yu*vv-yv*uv)/det, (yv*uu-yu*uv)/det
    i = np.argmax(p*yu+q*yv, axis=0)
    idx = i, np.arange(len(i))
    return zip(alpha[i], beta[i], p[idx], q[idx])


def _fit(row, seed, t, a, b):
    # Integrating f(t) = shaft_Hz * (alpha*cos(x) + beta*sin(x))
    # gives phase = alpha*sin(x) + beta*(1-cos(x)), x = shaft angle.
    # The two quadratures share one envelope slope. Independent slopes
    # would also let the mixer phase drift and absorb frequency errors.
    def evaluate(z, jacobian=False):
        alpha, beta, p, q, slope = z
        phase = alpha*a + beta*b
        u, v = np.cos(phase), np.sin(phase)
        tilt = np.tanh(slope)  # nonnegative envelope even at either edge
        envelope = 1 + tilt*t
        carrier = p*u + q*v
        if jacobian:
            d = envelope*(q*u-p*v)
            derivatives = np.array([a*d, b*d, envelope*u, envelope*v, t*carrier*(1-tilt**2)])
            return _detrend(derivatives, t).T
        return _detrend((envelope*carrier)[None, :], t)[0] - row

    fit = least_squares(evaluate, [*seed, 0.], jac=lambda z: evaluate(z, True),
                        method="lm", max_nfev=40)
    alpha, beta = fit.x[:2]
    cycles = np.abs(np.diff(alpha*a + beta*b)).sum()/TAU
    return alpha, beta, cycles, fit.fun, fit.success


def analyze(samples, rate, rotation, span=60):
    """One window every 5 shaft degrees, centered on up to one turn.

    Input is only the ADC, nominal rate and measured shaft frequency.
    The real channel is deliberate, even for an I/Q simulation.
    """
    if not 30 <= span <= 90 or rate <= 0 or not np.isfinite(rotation) or rotation <= 0:
        raise ValueError("Need 30–90° windows and positive sampling and shaft rates.")
    turn = rate/rotation
    half = round(turn*span/720)
    if half < 8 or 2*half+1 > len(samples):
        raise ValueError("Insufficient samples for a local chirp fit.")
    centers = len(samples)//2 + np.rint((np.arange(72)-36)*turn/72).astype(int)
    centers = centers[(centers >= half) & (centers < len(samples)-half)]
    offsets = np.arange(-half, half+1)
    t = offsets/half
    angle = offsets*(TAU/turn)
    a, b = np.sin(angle), 1-np.cos(angle)
    data = np.asarray(samples).real[centers[:, None]+offsets]
    y = _detrend(data, t)
    rms = np.sqrt(np.mean(y*y, axis=1))
    live = rms > 1e-12 * max(1., np.abs(data).max())
    if not live.any():
        raise ValueError("No varying IF to fit.")
    y = y[live]/rms[live, None]
    seeds = _seeds(y, t, a, b, min(MAX_INDEX, turn/2))
    f, g, cycles, quality = np.full((4, len(centers)), np.nan)
    model = np.full_like(data, np.nan, dtype=float)
    for i, row, seed in zip(np.flatnonzero(live), y, seeds):
        alpha, beta, travel, residual, success = _fit(row, seed, t, a, b)
        if success:
            f[i], g[i] = rotation*alpha, rotation*beta
            cycles[i] = travel
            quality[i] = 1 - np.mean(residual**2)
            model[i] = data[i] + rms[i]*residual
    return Fits(rotation, rate, centers, offsets, model, f, g, quality, cycles, rms)


def reading(slow, burst, fits, fit_min=80, floor=5, min_cycles=2.5):
    # Each window already estimates the sinusoid's maximum. Taking the
    # maximum again would let a single badly extrapolated slope win.
    det = slow.config.detection
    peaks = fits.peak[fits.accepted(fit_min, floor, min_cycles)]
    median = np.median(peaks) if len(peaks) >= 3 else np.nan
    return dual_rate.measure(burst.spacing, det.repeats, slow.config.physical.carrier,
                             np.array([median]), burst.wave.rate, burst.wave.clipping, det.max_clip)
