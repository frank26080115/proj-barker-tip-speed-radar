"""Fit positive-frequency harmonic magnitudes, with no access to a simulated target.

The caller supplies a *candidate* lattice. Its spacing is symmetry times
the mechanical frequency. A wrong symmetry is a real source of error.
Even in a diagnostic run, theoretical scale is used only when explicitly
selected as the crossing reference. The optimizers never see it.
"""
from dataclasses import dataclass, field
from functools import lru_cache

import numpy as np
from numba import njit
from scipy.interpolate import PchipInterpolator
from scipy.ndimage import median_filter, uniform_filter1d
from scipy.optimize import isotonic_regression, minimize_scalar
from scipy.signal import savgol_filter
from scipy.special import expit, logit

from bessel_math import airy_edge, integrated

NORMS = ("Theoretical", "Max", "Mean", "Median", "Trimmed", "Percentile",
         "Local", "Scale", "Upper", "Manual")
INTERPOLATIONS = ("Linear", "Power", "dB", "PCHIP", "Local linear", "Local monotonic")
SMOOTHINGS = ("None", "Median", "Average", "Robust local", "Isotonic", "Savitzky-Golay")
LOSSES = ("OLS", "Weighted", "Huber", "Soft-L1", "Cauchy", "Relative")
OBSERVATIONS = ("Amplitude", "Floor", "Power", "Real mixer")
METHODS = ("Crossing", "Bessel", "Airy", "Free Airy", "Empirical", "Embedded")


@dataclass(frozen=True)
class FitSettings:
    norm: str = "Median"
    ratio: float = 1/3
    interpolation: str = "Linear"
    smoothing: str = "None"
    loss: str = "Huber"
    observation: str = "Amplitude"
    band: tuple = (.25, .75)       # fractions of the detected edge
    manual: tuple = (0., 1000.)   # Hz
    trim: float = .1             # fraction removed from EACH end
    percentile: float = .8
    span: int = 8                # harmonics to fit
    smooth_size: int = 3


def _empty():
    return np.empty(0)


@dataclass
class Fit:
    status: str
    reason: str = ""
    hz: float = np.nan
    beta: float = np.nan
    scale: float = np.nan
    rms: float = np.nan
    confidence: float = 0.
    predicted: np.ndarray = field(default_factory=_empty)
    indices: np.ndarray = field(default_factory=lambda: np.empty(0, dtype=int))
    cost_beta: np.ndarray = field(default_factory=_empty)
    cost_values: np.ndarray = field(default_factory=_empty)
    alternatives: tuple = ()
    cost: float = np.nan
    noise: float = np.nan
    phase: float = np.nan
    evaluations: int = 0
    rejected: int = 0
    uncertainty_hz: float = np.nan
    width_hz: float = np.nan
    width_ratio: float = np.nan
    correlation: float = np.nan
    sensitivity_hz: float = np.nan
    residual_lag: float = np.nan
    threshold_sensitivity_hz: float = np.nan
    reference_sensitivity_hz: float = np.nan
    snr_db: float = np.nan
    threshold: float = np.nan
    fraction: float = np.nan
    curve_hz: np.ndarray = field(default_factory=_empty)
    curve_magnitude: np.ndarray = field(default_factory=_empty)


def _anchor(a, noise):
    """Last supported cluster, ignoring isolated high-frequency peaks.

    Use the third highest harmonic as the rough level so even two extreme
    spikes needn't bury the edge. Allow alternating mixer nulls. Require
    support from at least two other neighbours in the preceding four.
    """
    if a.size < 4 or not np.isfinite(a).all() or a.max() <= 0:
        return -1
    cut = max(4*noise, .25*np.partition(a, -3)[-3], 1e-12*a.max())
    strong = a >= cut
    support = np.convolve(strong, np.ones(5, dtype=int), "full")[:a.size]
    indices = np.flatnonzero(strong & (support >= 3))
    return int(indices[-1]) if indices.size else -1


def _upper(x, y, edge):
    """Theil-Sen line through local upper quartiles, evaluated at the edge."""
    if y.size < 2:
        return np.nan
    blocks = np.array_split(np.arange(y.size), min(8, max(2, y.size//3)))
    u = np.array([x[b].mean() for b in blocks])
    v = np.array([np.quantile(y[b], .75) for b in blocks])
    i, j = np.triu_indices(u.size, 1)
    slope = np.median((v[j]-v[i]) / (u[j]-u[i]))
    value = np.median(v + slope*(edge-u))
    return value if value > 0 else np.nan


def _interior(x, y, edge, settings, norm):
    if not y.size:
        return np.nan
    if norm == "Mean":
        return y.mean()
    if norm == "Median":
        return np.median(y)
    if norm == "Trimmed":
        k = int(np.floor(settings.trim*y.size))
        return np.sort(y)[k:y.size-k].mean()
    if norm == "Percentile":
        return np.quantile(y, settings.percentile)
    if norm == "Upper":
        return _upper(x, y, edge)
    return np.nan


def references(hz, amplitude, settings, theoretical, fits):
    """Return linear magnitude references. Undefined statistics remain NaN."""
    f, a = np.asarray(hz), np.asarray(amplitude)
    values = dict.fromkeys(NORMS, np.nan)
    if (not a.size or a.ndim != 1 or a.shape != f.shape or
            not np.isfinite(a).all() or not np.isfinite(f).all() or
            np.any(a < 0) or np.any(np.diff(f) <= 0)):
        return values
    values["Theoretical"] = np.nan if theoretical is None else theoretical
    values["Max"] = a.max()
    bessel = fits.get("Bessel")
    if bessel is not None:
        values["Scale"] = bessel.scale
    manual = a[(f >= settings.manual[0]) & (f <= settings.manual[1])]
    if manual.size:
        values["Manual"] = np.median(manual)
    noise = bessel.noise if bessel is not None and np.isfinite(bessel.noise) else 0.
    i = _anchor(a, noise)
    if i < 0:
        return values
    values["Local"] = np.median(a[max(i-4, 0):i])
    lo, hi = np.multiply(settings.band, f[i])
    inside = (f >= lo) & (f <= hi)
    for norm in ("Mean", "Median", "Trimmed", "Percentile", "Upper"):
        values[norm] = _interior(f[inside], a[inside], f[i], settings, norm)
    return values


def _smooth(a, s):
    size = min(s.smooth_size, (len(a)-1)//2*2+1)
    if s.smoothing == "Median":
        a = median_filter(a, size, mode="nearest")
    elif s.smoothing == "Average":
        a = uniform_filter1d(a, size, mode="nearest")
    elif s.smoothing == "Robust local":
        # Local linear fits on a regular grid with bisquare residual weights.
        d = np.arange(len(a))[None, :] - np.arange(len(a))[:, None]
        kernel = np.maximum(0., 1-(abs(d)/(size//2+1))**3)**3
        weights = kernel
        for _ in range(3):
            u, v = (weights*d).sum(1), (weights*d*d).sum(1)
            denom = weights.sum(1)*v-u*u
            fit = np.divide((weights@a)*v - ((weights*d)@a)*u, denom,
                            out=a.copy(), where=denom > 1e-12)
            r = abs(a-fit)
            weights = kernel*np.maximum(0., 1-(r/max(6*np.median(r), 1e-15))**2)**2
        a = np.maximum(fit, 0.)
    elif s.smoothing == "Savitzky-Golay" and size >= 3:
        a = np.maximum(savgol_filter(a, size, min(size-2, 2)), 0.)
    if s.smoothing == "Isotonic" or s.interpolation == "Local monotonic":
        a = isotonic_regression(a, increasing=False).x
    return a


def _crossings(f, a, noise, s, reference, ratios, result=None):
    """Evaluate the entire threshold sweep after a single edge search."""
    t = reference*np.atleast_1d(ratios)
    hz = np.full(t.shape, np.nan)
    status = np.full(t.shape, "INSUFFICIENT_HARMONICS", dtype="<U32")
    if not np.isfinite(reference) or reference <= 0:
        status[:] = "INSUFFICIENT_SIGNAL"
        return hz, status
    anchor = _anchor(a, noise)
    if anchor < 0:
        return hz, status
    # Only smooth a neighbourhood of the edge, never the oscillatory interior.
    lo = max(0, anchor-s.span+1)
    hi = min(len(f), anchor+s.span+1)
    x, raw = f[lo:hi], a[lo:hi]
    y = _smooth(raw, s)
    # Require support in the raw signal even when using a smoothed curve.
    j = np.arange(y.size-1)
    previous = np.maximum(raw[np.maximum(j-1, 0)], raw[np.maximum(j-2, 0)])
    supported = (j > 0) & (previous >= np.maximum(3*noise, .25*t[:, None]))
    falls = (y[:-1] >= t[:, None]) & (y[1:] < t[:, None]) & supported
    # A remote spur can give another downward crossing. Use the supported
    # crossing nearest the cluster, preferring the outside on an exact tie.
    distance = abs(j+lo-anchor-.1)
    k = np.where(falls, distance, np.inf).argmin(axis=1)
    u, v = y[k], y[k+1]
    dx = x[k+1]-x[k]
    linear = np.divide(u-t, u-v, out=np.zeros_like(t), where=u > v)
    dense = np.linspace(x[0], x[-1], 16*(len(x)-1)+1) if result is not None else None
    interp = s.interpolation
    if interp == "PCHIP":
        spline = PchipInterpolator(x, y)
        left, right = np.zeros_like(t), np.ones_like(t)
        for _ in range(32):
            mid = (left+right)/2
            above = spline(x[k]+mid*dx) >= t
            left = np.where(above, mid, left)
            right = np.where(above, right, mid)
        frac = (left+right)/2
        if result is not None:
            result.curve_magnitude = spline(dense)
    elif interp == "Local linear":
        # Four samples centred on the bracket wherever available.
        start = np.clip(k-1, 0, len(x)-4)
        window = y[start[:, None]+np.arange(4)]
        slope = window @ np.array([-.3, -.1, .1, .3])
        offset = window.mean(axis=1)
        frac = start+1.5-k + np.divide(t-offset, slope, out=np.full_like(t, np.nan),
                                      where=slope < 0)
        if result is not None:
            dense = x[start[0]:start[0]+4]
            result.curve_magnitude = offset[0] + slope[0]*(np.arange(4)-1.5)
    else:
        values, target = y, t
        if interp == "Power":
            values, target = y*y, t*t
        elif interp == "dB":
            values, target = np.log(np.maximum(y, 1e-15*reference)), np.log(t)
        drop = values[k]-values[k+1]
        frac = np.divide(values[k]-target, drop, out=np.zeros_like(t), where=drop > 0)
        if result is not None:
            curve = np.interp(dense, x, values)
            if interp == "Power":
                curve = np.sqrt(curve)
            elif interp == "dB":
                curve = np.exp(curve)
            result.curve_magnitude = curve
    found = falls.any(axis=1) & np.isfinite(frac) & (frac >= 0) & (frac <= 1)
    hz[found] = (x[k]+dx*frac)[found]
    status[found] = "VALID"
    status[t <= 3*noise] = "EDGE_BELOW_NOISE"
    if anchor == len(f)-1:
        status[:] = "ALIASING_RISK"
    if result is not None:
        result.predicted = np.full(len(f), np.nan)
        result.predicted[lo:hi] = y
        result.curve_hz = dense
        if found[0]:
            result.indices = lo+k[0]+np.arange(2)
            result.fraction = frac[0]
            # Propagate a magnitude perturbation through the local slope.
            # The interpolation discrepancy is a separate discretization term.
            result.uncertainty_hz = dx[0]*np.hypot(noise/(u[0]-v[0]),
                                                   frac[0]-linear[0])
            result.snr_db = _snr(t[0], noise)
            result.confidence = _score(result.snr_db, result.uncertainty_hz/dx[0], 0.)
    return hz, status


def thresholds(hz, amplitude, noise, settings, reference, ratios):
    """Batched descending crossings. Apply the caller's lattice/capture gates too."""
    f, a = np.asarray(hz, float), np.asarray(amplitude, float)
    ratios = np.atleast_1d(np.asarray(ratios, float))
    if (a.ndim != 1 or f.shape != a.shape or not np.isfinite(f).all() or
            not np.isfinite(a).all() or np.any(a < 0) or np.any(np.diff(f) <= 0) or
            not np.isfinite(noise) or noise < 0 or reference is None):
        return (np.full(ratios.shape, np.nan),
                np.full(ratios.shape, "INSUFFICIENT_SIGNAL", dtype="<U32"))
    return _crossings(f, a, noise, settings, reference, ratios)


def _snr(magnitude, noise):
    return 20*np.log10(max(magnitude, 1e-15)/noise) if noise > 0 else np.inf


def _score(snr_db, sigma_bins, mismatch):
    # A ranking for coverage sweeps, deliberately not a probability.
    return float(np.clip((snr_db-6)/18, 0, 1)/(1+sigma_bins+4*mismatch))


@njit(cache=True, nogil=True)
def _profiles(table, y, orders, noise, loss, obs):
    """Profile out nonnegative scale for every proposed shape.

    All magnitudes here are normalized by the measured local peak. Use
    analytic least squares for linear models and IRLS for robust losses.
    The RMS floor model needs a Gauss-Newton scale update. For a uniform
    blade the real mixer has gains |A cos phase| and |A sin phase| on
    even and odd orders respectively, so we can fit them independently.
    """
    count = table.shape[0]
    costs = np.zeros(count)
    gains = np.zeros((count, 2))
    floor, power, mixer = obs == 1, obs == 2, obs == 3
    delta = max(.06, 1.5*noise)
    robust = 2 <= loss <= 4
    for row in range(count):
        for parity in range(2 if mixer else 1):
            gain = 0.
            steps = 5 if robust or floor else 1
            for step in range(steps+1):
                xy, xx = 0., 0.
                for j in range(y.size):
                    if mixer and orders[j] % 2 != parity:
                        continue
                    x, target = table[row, j], y[j]
                    if power:
                        x, target = x*x, target*target-noise*noise
                    prediction = x*gain
                    if floor:
                        if step == 0:
                            target = np.sqrt(max(0., target*target-noise*noise))
                        else:
                            prediction = np.hypot(prediction, noise)
                            x = x*x*gain/max(prediction, 1e-30)
                    r = target-prediction
                    # Weighted LS assumes variance proportional to magnitude.
                    # Relative squares divide by a *squared* bounded reference.
                    d = max(abs(target), .05, 3*noise)
                    weight, cost = 1., r*r
                    if loss == 1 or loss == 5:
                        weight = 1/d if loss == 1 else 1/(d*d)
                        cost *= weight
                    elif step > 0:
                        if loss == 2 and abs(r) > delta:
                            weight = delta/abs(r)
                            cost = delta*(2*abs(r)-delta)
                        elif loss == 3:
                            root = np.hypot(1., r/delta)
                            weight = 1/root
                            cost = 2*r*r/(root+1)
                        elif loss == 4:
                            weight = 1/(1+(r/delta)**2)
                            cost = delta*delta*np.log1p((r/delta)**2)
                    if step == steps:
                        costs[row] += cost
                    else:
                        xy += weight*x*r
                        xx += weight*x*x
                if xx > 1e-24:
                    gain = max(0., gain+xy/xx)
            gains[row, parity] = np.sqrt(gain) if power else gain
        if not mixer:
            gains[row, 1] = gains[row, 0]
    return costs/y.size, gains


@lru_cache(maxsize=1)
def embedded_table():
    """Fixed 4098-byte flash image. Generate once on desktop, outside the search."""
    values = np.abs(airy_edge(np.linspace(-12., 12., 2049)))
    return np.rint(32768*values).astype(np.uint16)


@lru_cache(maxsize=256)
def _bessel_grid(orders):
    n = np.array(orders)
    b = np.arange(n[0], n[-1]+.125, .25)
    return b, abs(integrated(n, b[:, None]))


def _shapes(method, n, beta, width, ratio):
    if method == "Bessel":
        return abs(integrated(n, beta[:, None] if len(beta) > 1 else beta[0])).reshape(-1, len(n))
    z = (n-beta[:, None])/width[:, None]
    if method == "Empirical":
        # Parameterize directly by the requested fractional crossing. The
        # logistic midpoint equals beta only when the ratio is one half.
        return expit(logit(ratio)-z)
    if method == "Embedded":
        position = np.clip((z+12)*(2048/24), 0., 2048.)
        i = np.minimum(position.astype(int), 2047)
        lut = embedded_table()
        return ((1-(position-i))*lut[i] + (position-i)*lut[i+1])/32768
    return abs(airy_edge(z))


def _predict(shapes, n, gains, observation, noise):
    a = shapes * gains[n % 2]
    return np.hypot(a, noise) if observation in ("Floor", "Power") else a


def _search(method, n, y, noise, s):
    """Search the whole detected transition band, then refine the best basin.

    Widths for the two free fits are specified *in observed line spacings*.
    These estimates in Hz don't require deciding the mechanical order.
    """
    simple = method == "Embedded"
    free = method in ("Free Airy", "Empirical")
    obs = "Amplitude" if simple else s.observation
    loss = "OLS" if simple else s.loss
    args = LOSSES.index(loss), OBSERVATIONS.index(obs)
    step = n[1]-n[0]
    count = 0

    def evaluate(table):
        nonlocal count
        count += len(table)
        return _profiles(table, y, n, noise, *args)

    if method == "Bessel":
        grid, table = _bessel_grid(tuple(n))
    else:
        samples = 32 if simple else 8
        grid = np.linspace(n[0], n[-1], samples*(len(n)-1)+1)
    if free:
        # A very narrow slope can collapse onto one sample. Reject boundary
        # optima rather than treating a failed width measurement as certain.
        widths = step*np.geomspace(.12, s.span, 15)
        b, w = np.repeat(grid, len(widths)), np.tile(widths, len(grid))
    else:
        b = grid
        w = np.cbrt(.5*b)
    if method != "Bessel":
        table = _shapes(method, n, b, w, s.ratio)
    costs, gains = evaluate(table)
    if free:
        # A sloping valley in (edge, width) is common. Refining only the best
        # pair on the initial coarse mesh can trap the location more than a
        # full harmonic away. Profile width at *every* coarse location first.
        dw = np.log(widths[1]/widths[0])
        for _ in range(3):
            row = np.arange(len(grid))
            columns = costs.reshape(len(grid), -1).argmin(axis=1)
            centers = w.reshape(len(grid), -1)[row, columns]
            offsets = np.exp(dw*np.arange(-3, 4)/3)
            b = np.repeat(grid, 7)
            w = np.clip((centers[:, None]*offsets).ravel(), widths[0], widths[-1])
            table = _shapes(method, n, b, w, s.ratio)
            costs, gains = evaluate(table)
            dw /= 3
    curve = costs.reshape(len(grid), -1).min(axis=1)
    best = int(costs.argmin())
    beta, width, gain, cost = b[best], w[best], gains[best], costs[best]
    db = grid[1]-grid[0]
    if free:
        # Refine position and log(width) together. A profiled curve includes
        # the best width in each coarse column, not a slice at fixed width.
        dw = max(dw, .08)
        offsets = np.arange(-3, 4)/3.
        for _ in range(4):
            bb = np.repeat(np.clip(beta+offsets*db, grid[0], grid[-1]), 7)
            ww = np.tile(np.clip(width*np.exp(offsets*dw), widths[0], widths[-1]), 7)
            fine, scales = evaluate(_shapes(method, n, bb, ww, s.ratio))
            k = int(fine.argmin())
            beta, width, gain, cost = bb[k], ww[k], scales[k], fine[k]
            db, dw = db/3, dw/3
    elif not simple:
        def objective(trial):
            shape = _shapes(method, n, np.array([trial]), np.array([np.cbrt(.5*trial)]), s.ratio)
            return evaluate(shape)[0][0]

        opt = minimize_scalar(objective, bounds=(max(grid[0], beta-db), min(grid[-1], beta+db)),
                              method="bounded", options={"xatol": 1e-10})
        if opt.fun < cost:
            beta, width, cost = opt.x, np.cbrt(.5*opt.x), opt.fun
            shape = _shapes(method, n, np.array([beta]), np.array([width]), s.ratio)
            gain = evaluate(shape)[1][0]
    # Refit on the inner harmonics. Include the refined candidate to avoid
    # interpreting coarse-grid quantization as sensitivity to the region.
    sensitivity = np.nan
    if len(n) >= 6:
        refined = _shapes(method, n, np.array([beta]), np.array([width]), s.ratio)
        inner = np.ascontiguousarray(np.vstack((table, refined))[:, 1:-1])
        inner_costs, _ = _profiles(inner, y[1:-1], n[1:-1], noise, *args)
        chosen = int(inner_costs.argmin())
        sensitivity = abs(beta-b[chosen]) if chosen < len(b) else 0.
    minima = np.flatnonzero((curve <= np.r_[np.inf, curve[:-1]]) &
                            (curve < np.r_[curve[1:], np.inf]) &
                            (abs(grid-beta) >= .5*step))
    alternatives = tuple((float(grid[k]), float(curve[k]))
                         for k in minima[np.argsort(curve[minima])[:6]])
    edge = beta == grid[0] or beta == grid[-1]
    if free:
        edge |= width <= widths[0] or width >= widths[-1]
    # Add the refined point so the cost plot includes the reported optimum.
    if cost < curve.min():
        slot = grid.searchsorted(beta)
        grid, curve = np.insert(grid, slot, beta), np.insert(curve, slot, cost)
    return (beta, width, gain, cost, grid, curve, alternatives, sensitivity, edge, count)


def _fit(method, f, a, orders, fr, region, noise, s):
    n, y = orders[region], a[region]
    peak = y.max()
    (beta, width, gains, cost, grid, curve, alternatives, sensitivity, boundary,
     count) = _search(method, n, y/peak, noise/peak, s)
    gains = gains*peak
    obs = "Amplitude" if method == "Embedded" else s.observation
    parity = obs == "Real mixer" and np.any(n % 2 == 1) and np.any(n % 2 == 0)
    scale = np.hypot(*gains) if parity else max(gains)
    phase = np.arctan2(gains[1], gains[0]) if parity else np.nan

    # Show the exact prediction at all measured orders. Airy is a local
    # approximation and should not be drawn as a model of the whole comb.
    predicted = np.full(len(f), np.nan)
    idx = slice(None) if method == "Bessel" else region
    shape = _shapes(method, orders[idx], np.array([beta]), np.array([width]), s.ratio)
    predicted[idx] = _predict(shape[0], orders[idx], gains, obs, noise)
    residual = y-predicted[region]
    rms = np.sqrt(np.mean(residual**2))
    mismatch = rms/peak
    ratio = s.ratio if method == "Empirical" else 1/3
    snr = _snr(scale*ratio, noise)
    uncertainty, correlation = _uncertainty(
        method, n, beta, width, gains, obs, noise, ratio, rms)
    step = n[1]-n[0]
    if method == "Embedded":
        uncertainty = max(uncertainty, step/64)
    # Never promote an alternative solution to a valid speed just because
    # its residual is slightly smaller. These are model diagnostics only.
    status, reason = "VALID", ""
    if alternatives and alternatives[0][1] <= cost*1.08 + max((noise/peak)**2/len(y), 1e-12):
        status, reason = "MULTIPLE_FIT_MINIMA", "Separated minima have comparable cost"
    elif boundary:
        status, reason = "LOW_CONFIDENCE", "Optimum lies on an edge or width search bound"
    elif scale*ratio <= 3*noise:
        status, reason = "EDGE_BELOW_NOISE", "Fitted edge does not clear the measured floor"
    elif mismatch > .18:
        status, reason = "MODEL_MISMATCH", "Local RMS exceeds 18% of the measured peak"
    elif not np.isfinite(uncertainty) or uncertainty > .75*step or sensitivity > step:
        status, reason = "LOW_CONFIDENCE", "Weak identification or unstable fitting region"
    confidence = _score(snr, uncertainty/step, mismatch) if status == "VALID" else 0.
    fit = Fit(status, reason, hz=beta*fr, beta=beta, scale=scale, rms=rms,
              predicted=predicted, indices=region, cost_beta=grid, cost_values=curve,
              cost=cost, noise=noise, phase=phase, alternatives=alternatives,
              width_hz=width*fr, width_ratio=width/np.cbrt(.5*beta),
              uncertainty_hz=uncertainty*fr, sensitivity_hz=sensitivity*fr,
              correlation=correlation, snr_db=snr, evaluations=count,
              confidence=confidence)
    # Adjacent residuals of the same sign flag structure even when a smooth
    # approximation fits rather well on average. Don't interpret roundoff.
    err = residual-residual.mean()
    energy = err@err
    if energy > (1e-7*peak)**2:
        fit.residual_lag = (err[:-1]@err[1:])/energy
    if method == "Empirical":
        fit.curve_hz = np.linspace(f[region[0]], f[region[-1]], 161)
        envelope = scale*expit(logit(ratio)-(fit.curve_hz/fr-beta)/width)
        fit.curve_magnitude = np.hypot(envelope, noise) if obs in ("Floor", "Power") else envelope
    return fit


def _uncertainty(method, n, beta, width, gains, obs, noise, ratio, rms):
    """Local linearization in magnitude space, conditional on a correct lattice."""
    free = method in ("Free Airy", "Empirical")
    h = 1e-4 if method != "Embedded" else .01
    b = beta + h*np.array([1., -1., 0., 0., 0.])
    w = width + h*np.array([0., 0., 1., -1., 0.]) if free else np.cbrt(.5*b)
    shape = _shapes(method, n, b, w, ratio)
    values = _predict(shape, n, gains, obs, noise)
    deriv = [(values[0]-values[1])/(2*h)]
    if free:
        deriv.append((values[2]-values[3])/(2*h))
    # Use the derivative w.r.t. log scale to keep columns in similar units.
    level = values[4]
    if obs in ("Floor", "Power"):
        level = (level**2-noise**2)/np.maximum(level, 1e-30)
    if obs == "Real mixer":
        deriv.extend(level*(n % 2 == p) for p in (0, 1) if np.any(level[n % 2 == p] > 0))
    else:
        deriv.append(level)
    jac = np.array(deriv)
    if len(n) <= len(jac):
        return np.inf, np.nan
    try:
        covariance = np.linalg.inv(jac@jac.T)
    except np.linalg.LinAlgError:
        return np.inf, np.nan
    if np.any(covariance.diagonal() <= 0):
        return np.inf, np.nan
    sigma = max(noise, rms*np.sqrt(len(n)/(len(n)-len(jac))))
    corr = covariance[0, 1]/np.sqrt(covariance[0, 0]*covariance[1, 1]) if free else np.nan
    return np.sqrt(covariance[0, 0])*sigma, corr


def fit_all(hz, amplitude, spacing, symmetry, noise, settings=FitSettings(), theoretical=None):
    """Compare methods using the same observations. Frequencies start at one spacing."""
    f, a = np.asarray(hz, float), np.asarray(amplitude, float)
    s = settings

    def invalid(status, reason):
        return {key: Fit(status, reason, noise=noise, predicted=np.full(f.size, np.nan))
                for key in METHODS}

    if (a.ndim != 1 or f.shape != a.shape or not np.all(np.isfinite(a)) or
            not np.all(np.isfinite(f)) or np.any(a < 0) or not np.isfinite(noise) or noise < 0):
        return invalid("INSUFFICIENT_SIGNAL", "Expected finite nonnegative magnitudes")
    if (not np.isfinite(spacing) or spacing <= 0 or not np.isfinite(symmetry) or
            int(symmetry) != symmetry or symmetry < 1 or
            not np.allclose(f, spacing*np.arange(1, len(f)+1))):
        return invalid("HARMONIC_AMBIGUITY", "Missing or inconsistent harmonic lattice")
    if len(f) < 4:
        return invalid("INSUFFICIENT_HARMONICS", "Need at least four observed harmonics")
    if a.max() <= max(4*noise, 1e-14):
        return invalid("INSUFFICIENT_SIGNAL", "No clear AC return above the floor")
    if (not .01 <= s.ratio <= .99 or not 0 <= s.trim < .5 or
            not 0 <= s.percentile <= 1 or not 4 <= s.span <= 12):
        raise ValueError("Invalid crossing ratio, trim, percentile or fit span")
    anchor = _anchor(a, noise)
    if anchor < 0:
        return invalid("INSUFFICIENT_HARMONICS", "No supported cluster of three lines")
    if anchor == len(f)-1:
        return invalid("ALIASING_RISK", "Strong return continues to the last observed harmonic")
    fr = spacing/symmetry
    orders = np.arange(1, len(f)+1)*int(symmetry)
    size = min(len(f), s.span)
    start = min(max(0, anchor+1-size//2), len(f)-size)
    region = start+np.arange(size)
    if orders[region[-1]] > 100000:
        return invalid("INSUFFICIENT_HARMONICS", "Order outside the integration domain")
    fits = {name: _fit(name, f, a, orders, fr, region, noise, s) for name in METHODS[1:]}
    ref = references(f, a, s, theoretical, fits)[s.norm]
    crossing = Fit("VALID", scale=ref, threshold=s.ratio*ref, noise=noise,
                   predicted=np.full(f.size, np.nan))
    ratios = [s.ratio, max(.01, s.ratio-.03), min(.99, s.ratio+.03)]
    # Move just the reference region. Hold the detector, interpolation and
    # raw observations fixed. Do all five crossings in one vectorized pass.
    if s.norm in ("Mean", "Median", "Trimmed", "Percentile", "Upper", "Manual") and ref > 0:
        for offset in (-.05, .05):
            band = np.array(s.manual) if s.norm == "Manual" else np.multiply(s.band, f[anchor])
            lo, hi = band + offset*f[anchor]
            region = (f >= lo) & (f <= hi)
            norm = "Median" if s.norm == "Manual" else s.norm
            adjusted = _interior(f[region], a[region], f[anchor], s, norm)
            if np.isfinite(adjusted) and adjusted > 0:
                ratios.append(s.ratio*adjusted/ref)
    result, status = _crossings(f, a, noise, s, ref, np.array(ratios), crossing)
    crossing.hz, crossing.status = result[0], str(status[0])
    crossing.beta = crossing.hz/fr
    if np.all(status[:3] == "VALID"):
        crossing.threshold_sensitivity_hz = abs(result[1]-result[2])
    if len(result) == 5 and np.all(status[[0, 3, 4]] == "VALID"):
        crossing.reference_sensitivity_hz = np.ptp(result[[0, 3, 4]])
    if crossing.status != "VALID":
        crossing.confidence = 0.
        crossing.reason = {
            "INSUFFICIENT_SIGNAL": "Reference is unavailable or zero",
            "EDGE_BELOW_NOISE": "Threshold does not clear three times the measured floor",
        }.get(crossing.status, "No supported descending bracket near the edge")
    return {"Crossing": crossing, **fits}
