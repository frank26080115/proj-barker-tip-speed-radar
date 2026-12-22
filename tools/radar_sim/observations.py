"""Harmonic measurements on the instrument side. No target or simulator input.

The only exception is an explicit oracle tuple (shaft Hz, repeats) for
diagnostic experiments. Coefficients use two-sided Fourier normalization.
"""
from dataclasses import dataclass, replace

import numpy as np
from scipy import linalg, signal

import dsp
import harmonics
import estimators


EXTRACTIONS = ("Direct DFT", "FFT bin", "Peak interpolation", "Joint LS")


@dataclass
class Observation:
    hz: np.ndarray
    coeff: np.ndarray
    spacing: float
    symmetry: int
    noise: float
    status: str
    candidates: list
    bin_hz: float
    lobe_hz: float
    turns: float
    stability: float
    spacing_sigma: float = np.nan

    @property
    def amplitude(self):
        return np.abs(self.coeff)


def extract(x, rate, settings, spacing, count, method):
    """Complex phasors at 1..count multiples, referred to sample zero.

    Joint regression fits DC and both signs. Toeplitz normal equations
    avoid allocating a samples × tones matrix. Reject ill conditioning
    instead of trusting super-resolution in a fraction of a cycle.
    """
    if not count:
        return np.empty(0, complex)
    n = len(x)
    orders = np.arange(1, count+1)
    if method == "Joint LS":
        if count > 256 or 2*count+1 > n or spacing < rate/n:
            raise ValueError("INSUFFICIENT_CAPTURE_DURATION" if count <= 256 else "TOO_MANY_TONES")
        k = np.arange(2*count+1) * spacing / rate
        col = np.exp(-1j*np.pi*(n-1)*k)*np.sinc(n*k)/np.sinc(k)
        rhs = signal.zoom_fft(x, [-count*spacing, (count+1)*spacing],
                              2*count+1, fs=rate) / n
        answer = linalg.solve_toeplitz(col, rhs)
        if not np.isfinite(answer).all() or np.linalg.norm(answer) > 4*np.linalg.norm(x)/np.sqrt(n):
            raise ValueError("INSUFFICIENT_CAPTURE_DURATION")
        return answer[count+1:]
    if settings.remove_dc:
        x = x-x[0]
        x -= x.mean()
    win = dsp.window(settings)
    y = x * (win/win.sum())
    if method == "Direct DFT":
        # Bluestein DFT evaluates the exact off-grid frequencies together.
        return signal.zoom_fft(y, [spacing, (count+1)*spacing], count, fs=rate)
    length = settings.pad*n
    z = np.fft.fft(y, length)
    return from_bins(z, n, orders*spacing*length/rate, method)


def from_bins(z, n, k, method):
    """Estimate complex coefficients using only an unshifted FFT grid."""
    length = len(z)
    mid = np.rint(k).astype(int)
    if method == "FFT bin":
        return z[mid]
    if method != "Peak interpolation":
        raise ValueError("Unknown extraction method")
    # Quadratic interpolation of log magnitude about the nearest bin.
    # Interpolate phase only after removing the phase ramp of a centered tone.
    delta = k-mid
    ix = mid[:, None] + [-1, 0, 1]
    triplet = z[ix % length]
    weights = np.stack((delta*(delta-1)/2, 1-delta**2, delta*(delta+1)/2), axis=1)
    level = np.sum(weights * np.log(np.maximum(1e-30, np.abs(triplet))), axis=1)
    centered = triplet*np.exp(1j*np.pi*(ix-k[:, None])*n/length)
    phase = np.angle(np.sum(weights*centered, axis=1))
    # A zero bin next to a peak can otherwise extrapolate an enormous value.
    return np.exp(np.minimum(level, np.log(2*np.abs(triplet).max(axis=1)+1e-30))+1j*phase)


def observe(wave, spectrum, settings, detection, frame, method, symmetry=0, oracle=None, *, passage=None):
    s, fs = spectrum, spectrum.rate
    if not 0 <= frame < len(s.frames):
        raise ValueError("Select a complete frame")
    n = settings.size
    if passage is None:
        hop = max(1, round(n*(1-settings.overlap)))
        x = wave.samples[frame*hop:frame*hop+n]
        usable = len(x)==n and np.isfinite(x).all()
        silent = np.ptp(x.real) + np.ptp(x.imag) <= 1e-13
    else:
        # Passage starts are rounded independently. Never infer a sample
        # offset from the ordinary spectrogram's fixed overlap here.
        usable = passage.coefficients is not None
        silent = np.max(s.frames[frame, s.hz!=0], initial=0.) <= 1e-13
    if not usable or not np.isfinite(s.frames[frame]).all():
        return Observation(np.empty(0), np.empty(0, complex), 0., symmetry or 1, 0.,
                           "INSUFFICIENT_SIGNAL", [], s.spacing, np.nan, 0., np.nan)
    start = replace(s, frames=s.frames[frame:frame+1])
    result = harmonics.measure(start, replace(detection, consecutive=1), wave.clipping)
    lobe = 2*s.spacing*dict(boxcar=1, hann=2, hamming=2, blackman=3, blackmanharris=4,
                            flattop=5, kaiser=np.hypot(1, settings.kaiser_beta/np.pi))[settings.window]
    status = {estimators.WEAK: "INSUFFICIENT_HARMONICS", estimators.ABSENT: "UNOBSERVABLE_TARGET",
              estimators.AMBIGUOUS: "HARMONIC_AMBIGUITY", estimators.CLIPPED: "ADC_CLIPPING"}
    state = status.get(result.status, "VALID" if result.valid else "INSUFFICIENT_SIGNAL")
    spacing = result.hz or 0.
    if passage is not None:
        # Use the same measured/manual spacing that placed the windows.
        # The short FFT alone is often too short to rediscover its comb.
        spacing = passage.spacing
        state = "VALID" if wave.clipping <= detection.max_clip else "ADC_CLIPPING"
    elif oracle:
        fr, symmetry = oracle
        spacing = fr * symmetry
        state = "VALID" if wave.clipping <= detection.max_clip else "ADC_CLIPPING"
    if silent:
        state = "UNOBSERVABLE_TARGET"
    if spacing <= 0 or not np.isfinite(spacing):
        return Observation(np.empty(0), np.empty(0, complex), 0., symmetry or 1, 0.,
                           state if state != "VALID" else "INSUFFICIENT_HARMONICS",
                           [], s.spacing, lobe, 0., np.nan)
    # Reject unresolved neighbours even when the oracle supplies the spacing.
    # Allow half a sample of rounding when targeting exactly two Hann periods.
    tolerance = .5*spacing/n if passage is not None else 0.
    if spacing + tolerance < (s.spacing if method == "Joint LS" else .5*lobe) and state == "VALID":
        state = "INSUFFICIENT_CAPTURE_DURATION"
    lines = result.lines
    candidates = []
    for trial in (spacing, spacing/2, spacing/3, spacing*2, spacing*3):
        order = np.rint(lines/trial)
        residual = lines-order*trial
        ok = (np.abs(residual) < .45*s.spacing) & (order >= 1)
        matched = np.unique(order[ok]).size
        rms = np.sqrt(np.mean(residual[ok]**2)) if matched else np.nan
        missing = int(order[ok].max()) - matched if matched else 0
        if trial == spacing:
            sigma = rms/np.sqrt(np.sum(order[ok]**2)) if matched else np.nan
        for repeats in range(1, 7):
            candidates.append(dict(spacing=trial, symmetry=repeats, fr=trial/repeats,
                                   matches=matched, missing=missing, rms=rms,
                                   quality=matched/max(1, len(lines)) * matched/max(1, missing+matched),
                                   supported=order[ok].astype(int).tolist()))
    stability = np.nan
    if len(s.frames) > 1 and passage is None:
        other = harmonics.measure(replace(s, frames=s.frames[[(frame+1) % len(s.frames)]]),
                                  replace(detection, consecutive=1), wave.clipping)
        if other.valid:
            stability = abs(other.hz-spacing)/spacing
            if not oracle and stability > .03 and state == "VALID":
                state = "HARMONIC_AMBIGUITY"
    # Exclude DC and Nyquist. Estimate a robust per-line amplitude floor
    # from the full usable passband, before selecting any edge observations.
    top = min(np.nextafter(fs/2, 0), detection.max_hz or fs/2)
    band = (s.hz >= max(s.spacing, detection.min_hz)) & (s.hz <= top)
    floor = np.median(s.frames[frame, band])/(1 if s.iq else 2) if band.any() else 0.
    count = min(2048, int(top/spacing))
    try:
        if passage is None:
            coeff = extract(x, fs, settings, spacing, count, method)
        else:
            z = passage.coefficients[frame]
            length = settings.pad*n
            if s.iq:
                z = np.fft.ifftshift(z)
            else:
                # Restore the conjugate side for interpolation at Nyquist.
                z = np.r_[z, np.conj(z[(length-1)//2:0:-1])]
            coeff = from_bins(z, n, np.arange(1,count+1)*spacing*length/fs, method)
    except (ValueError, np.linalg.LinAlgError) as error:
        state, coeff = str(error), np.empty(0, complex)
    repeats = symmetry or 1
    return Observation(spacing*np.arange(1, len(coeff)+1), coeff, spacing, repeats, floor,
                       state, candidates, s.spacing, lobe, spacing/s.spacing/repeats, stability, sigma)
