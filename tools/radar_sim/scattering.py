"""Coherent scalar perimeter quadrature. The ADC is downstream of this module.

The cost is linear in angle count. Each angle reuses the body-frame mesh,
moving the two phase centres instead of transforming thousands of facets.
Only one angle's visibility accelerator and diagnostics exist in memory.
"""
from dataclasses import dataclass
from math import cos, pi, sin, sqrt

import numpy as np
from numba import njit

from geometry import Mesh
from propagation import antenna, path


@dataclass
class Snapshot:
    xy: np.ndarray
    normals: np.ndarray
    incident: np.ndarray
    contributions: np.ndarray
    velocity: np.ndarray
    front: np.ndarray
    visible: np.ndarray
    points: np.ndarray
    point_fields: np.ndarray


def field(p, mesh: Mesh, angles):
    """Coherent field for any 1D vector of rotation angles in radians."""
    angles = np.ascontiguousarray(angles, dtype=np.float64)
    # A smooth disk has no material landmarks. Integrate in a fixed spatial
    # frame so the quadrature grid does not become an artificial rotating gear.
    if mesh.invariant and not p.point_strength and len(angles):
        return np.full(len(angles), _evaluate(p, mesh, angles[:1])[0][0])
    return _evaluate(p, mesh, angles)[0]


def inspect(p, mesh: Mesh, angle, omega):
    """Fields and velocities at a single instant in the world frame.

    Positive velocity is receding. For separated phase centres, the displayed
    radial component is the mean of the two one-way range rates.
    """
    _, state, centers = _evaluate(p, mesh, np.array([angle], dtype=float))
    front, visible, incident, contributions, point_fields = state
    t = 0. if mesh.invariant else angle
    rot = np.array([[cos(t), sin(t)], [-sin(t), cos(t)]])
    xy = mesh.xy @ rot
    velocity = np.zeros(len(xy))
    for side in (-1, 1):
        radar = np.array([-p.offset + side * p.baseline / 2, -p.ground_distance])
        velocity += (0.5 * omega * (xy[:, 1] * radar[0] - xy[:, 0] * radar[1])
                     / np.hypot(np.linalg.norm(xy - radar, axis=1), p.height))
    points = centers @ np.array([[cos(angle), sin(angle)], [-sin(angle), cos(angle)]])
    return Snapshot(xy, mesh.normals @ rot, incident, contributions, velocity,
                    front, visible, points, point_fields)


def _evaluate(p, mesh, angles):
    n = len(mesh.xy)
    corners = mesh.corners if p.edge else mesh.corners[:0]
    centers = mesh.vertices[corners]
    if p.point_strength:
        centers = np.vstack((centers, [p.point_x, p.point_y]))
    state = (np.empty(n, bool), np.empty(n, bool), np.empty(n),
             np.empty(n, complex), np.empty(len(centers), complex))
    geometry = (mesh.vertices, mesh.xy, mesh.normals, mesh.lengths * mesh.reflectivity)
    params = (2 * pi / p.wavelength, float(p.offset), p.ground_distance, float(p.baseline),
              float(p.pointing), float(p.beamwidth), float(mesh.radius), float(p.edge),
              p.height, float(p.elevation))
    user = complex(p.point_strength * np.exp(1j * p.point_phase))
    result = _integrate(angles, params, geometry, state, centers, corners, user,
                        p.occlusion and not mesh.convex, mesh.invariant,
                        ("Front", "Uniform", "Both sides").index(p.weighting))
    return result, state, centers


@njit(cache=True)
def _mask(vertices, xy, normal, sx, sy, radius, occlusion, front, visible):
    """Reject back faces. Then test each front midpoint for true ray crossings.

    Rasterize perspective intervals into a 1-D index of candidate blockers.
    Bins accelerate lookup only, not the shadow test. A blocker must span
    the exact ray bearing and separate midpoint from source by its plane.
    This works for a non-convex, rough simple polygon as well as a smooth bar.
    """
    n = len(xy)
    for i in range(n):
        dx, dy = sx - xy[i, 0], sy - xy[i, 1]
        front[i] = normal[i, 0] * dx + normal[i, 1] * dy > 0.
        visible[i] = front[i]
    # The planar shadow index needs a source outside the projected disk.
    if not occlusion or sx*sx + sy*sy <= radius*radius:
        return
    d2 = sx * sx + sy * sy
    bins = min(n, 2048)
    # The angular half-width of the bounding disk is asin(radius / range).
    scale = (bins - 1) * 0.5 * sqrt(max(0., d2 - radius * radius)) / radius
    middle = (bins - 1) * 0.5
    u = np.empty(n + 1)
    for i in range(n):
        x, y = vertices[i, 0], vertices[i, 1]
        h = middle + scale * (x * sy - y * sx) / (d2 - x * sx - y * sy)
        # Keep endpoints on the two tangents inside the index despite
        # roundoff. Numba's optimized array accesses are not bounds checked.
        u[i] = max(0., min(float(bins - 1), h))
    u[n] = u[0]
    # Compressed adjacency list. Count candidate segments per angular bin.
    starts = np.zeros(bins + 1, np.int64)
    for i in range(n):
        if front[i]:
            for b in range(int(min(u[i], u[i+1])), int(max(u[i], u[i+1])) + 1):
                starts[b] += 1
    for b in range(1, bins + 1):
        starts[b] += starts[b - 1]
    candidates = np.empty(starts[bins], np.int64)
    for i in range(n):
        if front[i]:
            for b in range(int(min(u[i], u[i+1])), int(max(u[i], u[i+1])) + 1):
                starts[b] -= 1
                candidates[starts[b]] = i
    for i in range(n):
        if not front[i]:
            continue
        x, y = xy[i, 0], xy[i, 1]
        h = middle + scale * (x * sy - y * sx) / (d2 - x * sx - y * sy)
        b = max(0, min(bins - 1, int(h)))
        for idx in range(starts[b], starts[b+1]):
            j = candidates[idx]
            if i == j or h < min(u[j], u[j+1]) or h > max(u[j], u[j+1]):
                continue
            if ((x - xy[j, 0]) * normal[j, 0] + (y - xy[j, 1]) * normal[j, 1]) < -1e-12:
                visible[i] = False
                break


@njit(cache=True, nogil=True)
def _integrate(angles, params, geometry, state, centers, corners, user, occlusion, invariant, weighting):
    k, offset, distance, baseline, pointing, width, radius, edge, height, elevation = params
    # Every phase and amplitude uses the slant path to that particular facet.
    z2 = height * height
    vertices, xy, normal, weights = geometry
    front, visible, incident, fields, point_fields = state
    result = np.empty(len(angles), dtype=np.complex128)
    rx_front, rx_visible = np.empty_like(front), np.empty_like(visible)
    for step, angle in enumerate(angles):
        t = 0. if invariant else angle
        c, s = cos(t), sin(t)
        tx = (-offset - baseline / 2) * c - distance * s
        ty = (offset + baseline / 2) * s - distance * c
        rx, ry = tx + baseline * c, ty - baseline * s
        _mask(vertices, xy, normal, tx, ty, radius, occlusion, front, visible)
        if baseline:
            _mask(vertices, xy, normal, rx, ry, radius, occlusion, rx_front, rx_visible)
            for i in range(len(xy)):
                front[i] &= rx_front[i]
                visible[i] &= rx_visible[i]
        total = 0j
        for i in range(len(xy)):
            fields[i], incident[i] = 0j, 0.
            if not visible[i] and weighting == 0:
                continue
            dx, dy = xy[i, 0] - tx, xy[i, 1] - ty
            rt = sqrt(dx * dx + dy * dy + z2)
            at = antenna(dx, dy, pointing - t, width, height, elevation)
            incident[i] = at / rt
            incidence = -(dx * normal[i, 0] + dy * normal[i, 1]) / rt
            rr, ar = rt, at
            if baseline:
                dx, dy = xy[i, 0] - rx, xy[i, 1] - ry
                rr = sqrt(dx * dx + dy * dy + z2)
                ar = antenna(dx, dy, pointing - t, width, height, elevation)
                # Reciprocal geometric mean reduces to cos(i) in monostatic mode.
                incidence = sqrt(abs(incidence * -(dx * normal[i, 0] + dy * normal[i, 1]) / rr))
            if weighting:
                incidence = 1. if weighting == 1 else abs(incidence)
            fields[i] = weights[i] * incidence * at * ar * path(k, rt, rr)
            total += fields[i]

        for i in range(len(centers)):
            # Empirical edge scatterers get one half weight per visible
            # neighbouring facet. A user marker is considered raised above
            # the perimeter, with isotropic response and no self-shadow.
            strength = user
            if i < len(corners):
                j = corners[i]
                strength = edge * (0.5 * visible[j] + 0.5 * visible[j - 1])
            x = centers[i, 0] * cos(angle) - centers[i, 1] * sin(angle) + offset
            y = centers[i, 0] * sin(angle) + centers[i, 1] * cos(angle) + distance
            xt, xr = x + baseline / 2, x - baseline / 2
            rt, rr = sqrt(xt * xt + y * y + z2), sqrt(xr * xr + y * y + z2)
            at = antenna(xt, y, pointing, width, height, elevation)
            ar = antenna(xr, y, pointing, width, height, elevation)
            point_fields[i] = strength * at * ar * path(k, rt, rr)
            total += point_fields[i]
        result[step] = total
    return result
