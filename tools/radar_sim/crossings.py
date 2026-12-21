"""Four experimental frequency measurements from the same real ADC residual."""
from dataclasses import dataclass

import numpy as np
from scipy import signal, fft, ndimage

# Evaluate the same local polynomial on a fine grid within half a sample
# of a discrete peak. Precompute the interpolation weights once.
_PEAK_NODES = np.arange(-4, 5)
_PEAK_WEIGHTS = (np.vander(np.linspace(-.5, .5, 33), 9, increasing=True)
                 @ np.linalg.inv(np.vander(_PEAK_NODES, increasing=True)))
_SLOPE_NODES = np.arange(-4, 6)
_SLOPE_COEFF = np.linalg.inv(np.vander(_SLOPE_NODES, increasing=True))


@dataclass
class LocalEstimates:
    slope_hz: np.ndarray       # per crossing, NaN if extrema cannot bracket it
    fit_hz: np.ndarray         # per crossing, before the quality gate
    fit_quality: np.ndarray    # fraction of energy explained by the local sine
    hilbert_hz: np.ndarray     # signed instantaneous frequency per ADC sample
    envelope: np.ndarray       # analytic magnitude in volts


@dataclass
class Crossings:
    start: int
    size: int
    rate: float
    cutoff: float
    samples: np.ndarray
    baseline: np.ndarray
    positions: np.ndarray  # fractional sample indices relative to start
    hz: np.ndarray         # adjacent intervals interpreted as half cycles
    best: int | None
    edge: bool
    local: LocalEstimates


def crossing_positions(residual):
    """Interpolate sign changes. Count an exact-zero plateau once, only if crossed."""
    y = np.asarray(residual)
    nz = np.flatnonzero(y)
    flips = np.flatnonzero(np.diff(np.signbit(y[nz])))
    left, right = nz[flips], nz[flips+1]
    return np.where(right == left+1, left + y[left]/(y[left]-y[right]), (left+right)/2)


def normalized_slope(y, positions, rate):
    """Estimate |dy/dt| / (2 pi A) at each crossing, using the adjacent lobes."""
    out = np.full(len(positions), np.nan)
    extrema = np.sort(np.r_[signal.find_peaks(y)[0], signal.find_peaks(-y)[0]])
    if len(extrema) < 2:
        return out
    # At five samples/cycle the raw peak can miss nearly 20% of amplitude.
    extrema = extrema[(extrema >= 4) & (extrema < len(y)-4)]
    heights = np.empty(len(extrema))
    for start in range(0, len(extrema), 4096):
        idx = extrema[start:start+4096]
        nearby = y[idx[:, None]+_PEAK_NODES] @ _PEAK_WEIGHTS.T
        heights[start:start+len(idx)] = np.where(y[idx] > 0, nearby.max(axis=1), nearby.min(axis=1))
    right = np.searchsorted(extrema, positions)
    valid = ((right > 0) & (right < len(extrema)) &
             (positions >= 4) & (positions < len(y)-5))
    i = right[valid]
    amplitude = abs(heights[i]-heights[i-1]) / 2
    # Differentiate a ten-point interpolating polynomial at the fractional
    # zero. A simple first difference loses slope at several kHz on this ADC.
    x = positions[valid]
    base = x.astype(int)
    coeff = y[base[:, None]+_SLOPE_NODES] @ _SLOPE_COEFF.T
    powers = np.arange(1, 10)
    slope = np.sum(coeff[:, 1:] * powers * (x-base)[:, None]**(powers-1), axis=1)
    usable = (heights[i]*heights[i-1] < 0) & (amplitude > 1e-12)
    out[np.flatnonzero(valid)[usable]] = abs(slope[usable])*rate / (2*np.pi*amplitude[usable])
    return out


def fit_tones(y, positions, rate, length):
    """Least squares against local sine/cosine pairs with free amplitude and phase."""
    if length < 5 or length % 2 == 0 or length > 255:
        raise ValueError("Choose an odd fit length from 5 to 255 samples.")
    hz = np.full(len(positions), np.nan)
    quality = np.zeros(len(positions))
    half = length//2
    center = np.rint(positions).astype(int)
    keep = np.flatnonzero((center >= half) & (center+half < len(y)))
    # A symmetric grid makes sine and cosine orthogonal. The real and
    # imaginary parts of the centered DFT give both projections. Normalize
    # separately: these basis vectors have different energies in a short fit.
    # A longer fit at 500 kS/s needs a finer frequency search grid.
    size = max(512, 2*fft.next_fast_len(8*length))
    omega = 2*np.pi*np.arange(1, size//2)/size
    angles = omega[:, None]*np.arange(-half, half+1)
    cos2 = np.sum(np.cos(angles)**2, axis=1)
    sin2 = length-cos2
    rotate = np.exp(1j*omega*half)
    block = 262144//size
    for start in range(0, len(keep), block):
        idx = keep[start:start+block]
        windows = y[center[idx, None] + np.arange(-half, half+1)]
        z = fft.rfft(windows, size, axis=1)[:, 1:-1] * rotate
        power = z.real**2/cos2 + z.imag**2/sin2
        k = power.argmax(axis=1)
        energy = np.sum(windows**2, axis=1)
        # A maximum at the search boundary isn't a resolved tone.
        ok = (k > 0) & (k < len(omega)-1) & (energy > length*1e-24)
        left, peak, right = power[ok][np.arange(ok.sum())[:, None], k[ok, None]+[-1,0,1]].T
        delta = .5*(left-right) / np.minimum(left-2*peak+right, -1e-30)
        hz[idx[ok]] = (k[ok]+1+delta)*rate/size
        quality[idx[ok]] = np.clip(peak/energy[ok], 0, 1)
    return hz, quality


def phase_rate(z, rate):
    """Signed phase derivative in Hz. A null also invalidates its neighbors."""
    freq = np.gradient(np.unwrap(np.angle(z))) * rate/(2*np.pi)
    freq[ndimage.minimum_filter1d(abs(z), 3) <= 1e-12] = np.nan
    return freq


def gated_phase(hz, amplitude, percent):
    """Exclude weak samples from a centered phase difference, leaving gaps."""
    threshold = amplitude.max()*percent/100
    return np.where(ndimage.minimum_filter1d(amplitude, 3) >= threshold, hz, np.nan)


def analyze(wave, spacing, cutoff=0., start=None, order=2, fit_length=9):
    """Score two periods. Surrounding samples support the filters and local fits."""
    if not spacing or not 0 < spacing < wave.rate/2:
        raise ValueError("No reliable spacing. Enter a manual spacing or increase FFT size.")
    n = round(wave.rate / spacing)
    if n < 8 or 2*n > len(wave.samples):
        raise ValueError("Need two complete periods with at least eight samples each.")
    last = len(wave.samples) - 2*n
    start = last//2 if start is None else min(max(0, start), last)
    cutoff = cutoff or 2*spacing
    if not 0 < cutoff < wave.rate/2:
        raise ValueError("Set LPF cutoff below ADC Nyquist.")
    # Context avoids fitting a baseline to artificial reflections at both
    # ends of every short excerpt. Forward/backward filtering cancels delay.
    margin = max(64, n, int(np.ceil(3*wave.rate/cutoff)))
    lo = max(0, start-margin)
    hi = min(len(wave.samples), start+2*n+margin)
    src = wave.samples.real[lo:hi]
    sos = signal.butter(order, cutoff, fs=wave.rate, output="sos")
    # Center before filtering so a constant ADC pedestal gives exact zero.
    filtered = signal.sosfiltfilt(sos, src-src[0], padlen=min(len(src)-1, 3*(order+1))) + src[0]
    region = slice(start-lo, start-lo+2*n)
    samples = src[region]
    baseline = filtered[region]
    positions = crossing_positions(samples-baseline)
    hz = wave.rate / (2*np.diff(positions))
    residual = src-filtered
    x = positions + region.start
    slope = normalized_slope(residual, x, wave.rate)
    fit, quality = fit_tones(residual, x, wave.rate, fit_length)
    # Keep the FFT Hilbert transform's periodic seam outside the displayed
    # excerpt. Even in I/Q mode the four measurements use I alone.
    analytic = signal.hilbert(residual)
    local = LocalEstimates(slope, fit, quality, phase_rate(analytic, wave.rate)[region],
                           abs(analytic[region]))
    return Crossings(start, n, wave.rate, cutoff, samples, baseline, positions, hz,
                     int(hz.argmax()) if len(hz) else None, start < margin or last-start < margin, local)
