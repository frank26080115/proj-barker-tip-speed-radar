"""Blind line-spacing measurement. No geometry, simulated phase or speed inputs."""
from dataclasses import dataclass
import numpy as np
from scipy.signal import correlate, find_peaks
from estimators import ABSENT, WEAK, CLIPPED, AMBIGUOUS, VALID

METHOD = "Harmonic spacing"


@dataclass
class Reading:
    hz: float | None             # line spacing, NOT a Doppler shift
    status: str
    lags: np.ndarray
    correlation: np.ndarray
    lines: np.ndarray            # interpolated peaks, in positive Hz
    matches: int = 0
    filtered_hz: float | None = None

    @property
    def valid(self):
        return self.status == VALID

    def speed(self, detection, filtered=False):
        spacing = self.filtered_hz if filtered else self.hz
        if spacing is None:
            return None
        return np.pi * detection.assumed_diameter * spacing / detection.repeats


def folded(spectrum, frame):
    """Use the stronger of the two signed I/Q lines once at each |f|."""
    if not spectrum.iq:
        return frame
    mid = len(frame)//2
    return np.maximum(frame[mid::-1], np.r_[frame[mid:], 0.][:mid+1])


def _measure(s, frame, d):
    a = folded(s, frame)
    step = s.hz[1] - s.hz[0]
    x = np.arange(len(a)) * step
    band = (x >= max(d.min_hz, s.spacing)) & (x <= (d.max_hz or s.rate/2))
    result = Reading(None, ABSENT, x, np.zeros_like(x), np.array([]))
    if not band.any() or a[band].max() <= max(1e-12, a.max()*1e-12):
        return result
    result.status = WEAK
    # Suppress leakage and resolve at most one peak per native main lobe.
    # Padding changes plotting density but cannot buy narrower resolution.
    threshold = max(a[band].max()*.02, np.median(a[band]) * 10**(d.snr_db/20))
    peaks = find_peaks(a, height=threshold, distance=2*s.spacing/step)[0]
    peaks = peaks[band[peaks]]
    if len(peaks) < 3:
        return result
    peaks = np.sort(peaks[np.argsort(a[peaks])[-96:]])
    left, mid, right = np.log(np.maximum(a[peaks[:, None] + [-1, 0, 1]], 1e-30)).T
    shift = .5 * (left - right) / np.minimum(left - 2*mid + right, -1e-12)
    lines = result.lines = (peaks + np.clip(shift, -.5, .5)) * step
    weights = np.sqrt(a[peaks] / a[peaks].max())
    train = np.zeros_like(a)
    train[peaks] = weights
    # Linear, not circular, autocorrelation. The strongest lag can be a
    # multiple of the fundamental when some orders are weak or absent.
    ac = correlate(train, train, mode="full", method="fft")[len(a)-1:]
    result.correlation = np.clip(ac/ac[0], 0, 1)
    top = find_peaks(result.correlation, height=.02)[0]
    top = top[np.argsort(ac[top])[-24:]]
    if not len(top):
        return result
    # Adjacent differences also seed the fit at sub-bin precision. Test
    # small divisors to recover a missing first order. A real comb must
    # land on integer orders measured from zero, not just repeat in lag.
    trial = np.r_[x[top], np.diff(lines)]
    trial = np.unique((trial[:, None] / np.arange(1, 5)).ravel())
    trial = trial[trial >= 3*s.spacing, None]
    if not len(trial):
        return result
    for tolerance in (1.1, .65, .45):
        orders = np.rint(lines / trial)
        matched = (orders >= 1) & (abs(lines - orders * trial) < tolerance*s.spacing)
        w = weights * matched
        den = np.sum(w * orders**2, axis=1, keepdims=True)
        trial = np.divide(np.sum(w * orders * lines, axis=1, keepdims=True),
                          den, out=trial, where=den > 0)
    # Penalize subharmonics that explain the same lines but leave empty
    # teeth between every pair. Don't reward a single dominant sinusoid.
    neighbours = ((np.diff(orders) == 1) & matched[:, :-1] & matched[:, 1:]).sum(axis=1)
    coverage = w.sum(axis=1) / weights.sum()
    score = coverage * (.7 + .3 * neighbours / np.maximum(1, matched.sum(axis=1)-1))
    score[matched.sum(axis=1) < 3] = 0
    best = score.argmax()
    if not score[best]:
        return result
    result.hz = float(trial[best, 0])
    result.matches = int(matched[best].sum())
    other = abs(trial[:, 0] - result.hz) > .5*s.spacing
    ambiguous = (coverage[best] < .6 or neighbours[best] < 2 or
                 np.any(score[other] >= .95*score[best]))
    result.status = AMBIGUOUS if ambiguous else VALID
    return result


def measure(spectrum, detection, clipping):
    if detection.repeats < 1 or detection.assumed_diameter <= 0:
        raise ValueError("Enter positive repetitions and swept diameter")
    result = _measure(spectrum, spectrum.amplitude, detection)
    if clipping > detection.max_clip:
        result.status = CLIPPED
    if not result.valid:
        return result
    n = detection.consecutive
    if n > len(spectrum.frames):
        result.status = "Too few observations"
        return result
    hz = [result.hz]
    for frame in spectrum.frames[1:n]:
        other = _measure(spectrum, frame, detection)
        if not other.valid or abs(other.hz - result.hz) > spectrum.spacing:
            result.status = AMBIGUOUS
            return result
        hz.append(other.hz)
    result.filtered_hz = float(np.median(hz))
    return result
