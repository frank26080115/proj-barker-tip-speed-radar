"""Competing measurements made strictly from the instrument side of the simulation."""

from dataclasses import dataclass

import numpy as np

from config import Detection
from dsp import Spectrum

METHODS = ("Strongest bin", "Peak fit", "Fixed edge", "Cluster edge", "Power percentile")
VALID = "Valid estimate"
ABSENT = "No detectable return"
WEAK = "Insufficient SNR"
CLIPPED = "Clipping"
ALIAS = "Aliasing risk"
AMBIGUOUS = "Ambiguous spectrum"


@dataclass(frozen=True)
class Estimate:
    hz: float | None             # Absolute frequency in the first observation
    filtered_hz: float | None    # Median absolute frequency after confirmation
    status: str
    valid: bool
    signed_hz: float | None      # Retain the actual peak location on I/Q plots


def estimate(spectrum: Spectrum, detection: Detection, clipping: float) -> dict[str, Estimate]:
    """Compare first-frame readings and medians of N consecutive valid frames.

    Keep useful raw readings even if clipping, low SNR or ambiguity disqualify
    the measurement. A missing reading is None, never a synthetic zero.
    """
    d = detection
    if not 0 < d.percentile <= 1 or d.min_bins < 1 or d.consecutive < 1:
        raise ValueError("Invalid detection percentile, cluster size or observation count")
    hz = spectrum.hz
    band = (np.abs(hz) >= d.min_hz) & (hz != 0)
    if d.max_hz:
        band &= np.abs(hz) <= d.max_hz
    if not band.any():
        raise ValueError("No nonzero FFT bin lies within the measurement limits")
    order = np.flatnonzero(band)
    if spectrum.iq:
        order = order[np.argsort(np.abs(hz[order]))]
    observations = [
        _measure(frame, spectrum, d, band, order)
        for frame in spectrum.frames[:d.consecutive]
    ]
    result = {}
    for i, method in enumerate(METHODS):
        signed, status = observations[0][i]
        filtered = None
        if clipping > d.max_clip:
            status = CLIPPED
        elif status == VALID:
            if len(observations) < d.consecutive:
                status = "Too few observations"
            else:
                status = next((row[i][1] for row in observations if row[i][1] != VALID), VALID)
                if status == VALID:
                    filtered = float(np.median([abs(row[i][0]) for row in observations]))
        raw = None if signed is None else abs(signed)
        result[method] = Estimate(raw, filtered, status, status == VALID, signed)
    return result


def _measure(a, s, d, band, order):
    hz = s.hz
    step = hz[1] - hz[0]
    peak = order[np.argmax(a[order])]
    # Separate roundoff from a physical signal before the relative SNR test.
    eps = max(1e-12, a.max() * 1e-12)
    if a[peak] <= eps:
        return [(None, ABSENT)] * len(METHODS)

    # A robust in-band median is an empirical spectral floor. It can also
    # reject broadband targets, which is a meaningful detector limitation.
    threshold = max(eps, np.median(a[order]) * 10 ** (d.snr_db / 20))
    status = VALID if a[peak] >= threshold else WEAK
    # Strong energy in the last two native bins or 1% of Nyquist merits
    # a warning. Also flag any detector selecting a weaker line there. Deeply
    # folded aliases cannot in general be identified from the ADC alone.
    guard_start = s.rate / 2 - max(2 * s.spacing, .005 * s.rate)
    guard = np.abs(hz) >= guard_start
    if np.any(a[guard] >= max(threshold, 0.1 * a[peak])):
        status = ALIAS

    peak_status = status
    significant = (a >= threshold) & band
    # Reject near ties between distinct local maxima for the peak methods.
    # Mirrored I/Q lines at the same speed do not constitute a tie in speed.
    near = (a >= a[peak] * 10 ** (-1 / 20)) & significant
    near &= np.abs(np.abs(hz) - abs(hz[peak])) > 2 * s.spacing
    near[1:-1] &= (a[1:-1] >= a[:-2]) & (a[1:-1] >= a[2:])
    if near.any() and status == VALID:
        peak_status = AMBIGUOUS
    fitted = hz[peak]
    if 0 < peak < len(a) - 1 and band[peak - 1] and band[peak + 1]:
        left, center, right = np.log(np.maximum(a[peak - 1:peak + 2], eps))
        curvature = left + right - 2 * center
        if curvature < 0:
            fitted += step * np.clip((left - right) / (2 * curvature), -0.5, 0.5)

    fixed = order[a[order] >= 10 ** (d.fixed_db / 20)]
    fixed_edge = float(hz[fixed[-1]]) if len(fixed) else None

    # Require width in native-bin units so padding cannot turn a lone
    # spectral sample into many independent observations.
    boundaries = np.diff(np.r_[False, significant, False].astype(np.int8))
    starts = np.flatnonzero(boundaries == 1)
    ends = np.flatnonzero(boundaries == -1)
    wide = (ends - starts) * step >= max(d.width_hz, d.min_bins * s.spacing) * (1 - 1e-10)
    edges = hz[np.r_[starts[wide], ends[wide] - 1]]
    cluster_edge = float(edges[np.argmax(abs(edges))]) if len(edges) else None

    power = a[order] ** 2
    if not s.iq and np.isclose(hz[order[-1]], s.rate / 2, rtol=1e-12):
        power[-1] *= 2  # Nyquist has no negative-frequency counterpart.
    cumulative = np.cumsum(power)
    percentile = hz[order[np.searchsorted(cumulative, d.percentile * cumulative[-1])]]
    readings = [
        (float(hz[peak]), peak_status),
        (float(fitted), peak_status),
        (fixed_edge, status if fixed_edge is not None else ABSENT),
        (cluster_edge, status if cluster_edge is not None else WEAK),
        (float(percentile), status),
    ]
    return [(f, ALIAS if f is not None and abs(f) >= guard_start else quality)
            for f, quality in readings]
