"""Exterior quadrature mesh in body coordinates, metres. No internal seams."""

from dataclasses import dataclass
from math import acos, asin, atan2, ceil, cos, hypot, pi, sin, sqrt
from typing import TYPE_CHECKING

import numpy as np
from scipy.ndimage import gaussian_filter1d
from shapely.geometry import Polygon

if TYPE_CHECKING:
    from config import Physical


@dataclass
class Mesh:
    vertices: np.ndarray    # CCW, implicitly closed. Element i goes from i to i+1.
    xy: np.ndarray          # element centroids
    normals: np.ndarray
    lengths: np.ndarray
    tangents: np.ndarray
    original: np.ndarray    # same connectivity before height perturbations
    feature: np.ndarray     # 0 = core, otherwise 3 face IDs per tooth
    corners: np.ndarray     # indices of physical discontinuities only
    reflectivity: np.ndarray
    radius: float
    core: float
    exposed: float
    warnings: tuple[str, ...]
    invariant: bool         # rotation-invariant *surface*, independent of optional point
    convex: bool


def _outline(r, a, b, core, teeth, step):
    """Union of disk and a half bar, full bar or crossed bars.

    Within a tooth's angular sector, its rectangle reaches farther than any
    neighbouring rectangle. Split where r(theta) changes branch between
    core, a/cos(theta) (end) and b/sin(theta) (side). In particular a
    nearly complete disk can cover the *middle* of the short end.
    """
    half = pi / max(teeth, 2)
    breaks = [0., half, atan2(b, a)]
    if core > a:
        breaks.append(acos(a / core))
    if core > b:
        breaks.append(min(half, asin(b / core)))
    breaks = sorted(set(x for x in breaks if x <= half))
    # Build the positive half sector, then mirror. Each primitive is
    # subdivided in arclength, not in polar angle along a straight line.
    parts = []
    for lo, hi in zip(breaks, breaks[1:]):
        if hi - lo < 1e-12:
            continue
        mid = (lo + hi) / 2
        end, side = a / cos(mid), b / sin(mid)
        if core >= min(end, side):
            n = ceil((hi - lo) * core / step)
            t = np.linspace(lo, hi, n + 1)
            part = core * np.column_stack((np.cos(t), np.sin(t)))
            face = 0
        elif end < side:
            x = np.array([lo, hi])
            y = a * np.tan(x)
            n = ceil((y[1] - y[0]) / step)
            part = np.column_stack((np.full(n + 1, a), np.linspace(*y, n + 1)))
            face = 1
        else:
            x = b / np.tan([lo, hi])
            n = ceil((x[0] - x[1]) / step)
            part = np.column_stack((np.linspace(*x, n + 1), np.full(n + 1, b)))
            face = 2
        parts.append((part, face))
    mirror = [(part[::-1] * [1., -1.], 3 if face == 2 else face)
              for part, face in parts[::-1]]
    if teeth == 1:
        # The right half is identical to a two-tooth rotor. Close the back
        # with the exposed semicircle and, for a small hub, the flat root.
        if 0 < core < b:
            n = ceil((b - core) / step)
            root = np.column_stack((np.zeros(n + 1), np.linspace(b, core, n + 1)))
            parts.append((root, 4))
        if core:
            n = max(2, 2 * ceil(pi * core / (2 * step)))
            t = np.linspace(pi / 2, 3 * pi / 2, n + 1)
            parts.append((core * np.column_stack((np.cos(t), np.sin(t))), 0))
        if 0 < core < b:
            parts.append((-root[::-1], 4))
        elif not core:
            n = ceil(2 * b / step)
            parts.append((np.column_stack((np.zeros(n + 1), np.linspace(b, -b, n + 1))), 4))
    vertices, features = [], []
    for tooth in range(teeth):
        t = 2 * pi * tooth / teeth
        rot = np.array([[cos(t), sin(t)], [-sin(t), cos(t)]])
        for part, face in mirror + parts:
            if len(part) > 1:
                vertices.append(part[:-1] @ rot)
                features.append(np.full(len(part) - 1, face + 3 * tooth if face else 0))
    return np.concatenate(vertices), np.concatenate(features)


def _frame(vertices):
    delta = np.roll(vertices, -1, axis=0) - vertices
    lengths = np.linalg.norm(delta, axis=1)
    if np.min(lengths) < 1e-14:
        raise ValueError("Degenerate boundary segment")
    tangent = delta / lengths[:, None]
    normal = np.column_stack((tangent[:, 1], -tangent[:, 0]))
    return vertices + 0.5 * delta, lengths, tangent, normal


def _profile(rng, s, perimeter, correlation):
    """Periodic Gaussian-correlated unit-RMS heights on a mesh-independent grid."""
    # Smoothing white noise with sigma = ell/sqrt(2) gives a covariance
    # proportional to exp(-separation^2/(2 ell^2)).
    n = max(32, ceil(8 * perimeter / correlation))
    sigma = n * correlation / (sqrt(2) * perimeter)
    h = gaussian_filter1d(rng.standard_normal(n), sigma, mode="wrap")
    h -= h.mean()
    if h.std() < 1e-12:
        raise ValueError("Correlation length too large for this perimeter")
    h /= h.std()
    return np.interp(s, np.arange(n) * perimeter / n, h, period=perimeter)


def _subdivide(vertices, original, features, step):
    """Large slopes can stretch an originally short element past the limit."""
    lengths = _frame(vertices)[1]
    counts = np.ceil(lengths / step - 1e-10).astype(int).clip(min=1)
    if counts.max() == 1:
        return vertices, original, features
    index = np.repeat(np.arange(len(vertices)), counts)
    t = (np.arange(len(index)) - (counts.cumsum() - counts)[index]) / counts[index]

    def split(xy):
        delta = np.roll(xy, -1, axis=0) - xy
        return xy[index] + t[:, None] * delta[index]

    return split(vertices), split(original), features[index]


def build(p: "Physical") -> Mesh:
    r, b = p.diameter / 2, p.width / 2
    if p.teeth not in range(1, 7) or not 0 < b <= r * np.sin(pi / max(4, p.teeth)) + 1e-14:
        raise ValueError("Use 1–6 teeth. Width exceeds the available angular sector or diameter / √2.")
    if not (0 <= p.tooth <= 1 and p.mesh > 0 and p.correlation > 0):
        raise ValueError("Invalid tooth fraction, mesh size or correlation length")
    a = sqrt(r * r - b * b)
    # A half bar never encloses the back of the disk. Both modes use the
    # whole radius range so the 100% endpoint reaches a flat-backed half bar.
    core = r * (1 - p.tooth) + (p.tooth * b if p.normalized and p.teeth != 1 else 0)
    # With a second perpendicular bar the long side ends at that bar, at
    # the latest. Count only the exposed length along the straight flank.
    # Adjacent bars intersect at the sector boundary. Material behind
    # that point is internal, regardless of the disk radius.
    hidden = max(b / np.tan(pi/p.teeth) if p.teeth >= 3 else 0.,
                 sqrt(max(0., core * core - b * b)))
    exposed = max(0., a - hidden)
    warnings = []
    step = p.mesh
    if (p.roughness or p.diffuse) and step > p.correlation / 4:
        step = p.correlation / 4
        warnings.append(f"Mesh refined to {step * 1000:g} mm for surface correlation")
    if step > p.wavelength / 8:
        warnings.append("Coarse mesh for this wavelength. Check refinement.")

    # The pure disk has no geometric corners, even at the buried bar tips.
    if p.tooth == 0:
        n = 4 * ceil(2 * pi * r / (4 * step))
        t = np.arange(n) * (2 * pi / n)
        original = r * np.column_stack((np.cos(t), np.sin(t)))
        features = np.zeros(n, dtype=int)
    else:
        original, features = _outline(r, a, b, core, p.teeth, step)
    vertices = original
    if p.roughness:
        _, lengths, _, normal = _frame(original)
        s = lengths.cumsum() - lengths
        h = _profile(np.random.default_rng(p.seed), s, lengths.sum(), p.correlation)
        vertex_normal = normal + np.roll(normal, 1, axis=0)
        vertex_normal /= np.linalg.norm(vertex_normal, axis=1)[:, None]
        displacement = h[:, None] * vertex_normal
        # Moving a sharp corner by many element widths may fold a facet.
        # Retain the realization but back off the amplitude, reporting it.
        for i in range(20):
            rms = p.roughness * 0.75 ** i
            vertices = original + rms * displacement
            polygon = Polygon(vertices)
            if polygon.is_valid and polygon.exterior.is_ccw:
                if i:
                    warnings.append(f"Roughness reduced to {rms*1000:.3g} mm to avoid folds")
                break
        else:
            raise ValueError("Rough surface self-intersects. Reduce roughness.")
        vertices, original, features = _subdivide(vertices, original, features, step)

    xy, lengths, tangent, normal = _frame(vertices)
    # Only physical feature changes count. Mesh refinement on an arc cannot
    # add point scatterers. At the square limit some neighbours are coplanar.
    original_normal = _frame(original)[3] if p.roughness else normal
    bend = np.linalg.norm(original_normal - np.roll(original_normal, 1, axis=0), axis=1)
    corners = np.flatnonzero((features != np.roll(features, 1)) & (bend > 1e-9))
    reflectivity = np.full(len(vertices), p.reflectivity, dtype=np.complex128)
    if p.diffuse:
        rng = np.random.default_rng([p.seed, 1])
        s = lengths.cumsum() - lengths / 2
        real, imag = (_profile(rng, s, lengths.sum(), p.correlation) for _ in range(2))
        reflectivity += p.diffuse / sqrt(2) * (real + 1j * imag)
    radius = np.linalg.norm(vertices, axis=1).max() if p.roughness else r
    if p.point_strength:
        radius = max(radius, hypot(p.point_x, p.point_y))
    if not -pi/2 <= p.elevation <= pi/2:
        raise ValueError("Elevation must be within ±90°")
    projected = min(hypot(p.offset + side * p.baseline / 2, p.ground_distance) for side in (-1, 1))
    if projected <= radius and p.occlusion:
        warnings.append("Overhead view. Planar shadowing skipped for antennas above the rotor disk.")
    if hypot(projected, p.height) <= radius + 1e-12:
        raise ValueError("Place both antennas outside the swept radius")
    invariant = not (p.tooth or p.diffuse or p.roughness)
    convex = not p.roughness and (p.tooth == 0 or (p.teeth == 2 and core <= b))
    return Mesh(vertices, xy, normal, lengths, tangent, original, features, corners,
                reflectivity, radius, core, exposed, tuple(warnings), invariant, convex)
