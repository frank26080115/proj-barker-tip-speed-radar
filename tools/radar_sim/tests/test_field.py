"""Regression tests for the angular integral and mesh generation."""
from dataclasses import replace

import numpy as np
import pytest
from shapely.geometry import Polygon

from config import Physical
from geometry import build
from scattering import field, inspect
from validation_field import checks


def test_physics_report():
    results = list(checks())
    assert len(results) == 10
    for name, passed, detail in results:
        assert passed, (name, detail)


def test_elevated_point_paths():
    from propagation import point_field, antenna
    angle = np.pi/6
    p = Physical(elevation=angle, reflectivity=0., point_x=.075, point_strength=1.)
    theta = np.linspace(0., 2*np.pi, 100)
    ranges = np.sqrt(4 + .075**2 + 4*.075*np.cos(angle)*np.sin(theta))
    np.testing.assert_allclose(field(p, build(p), theta), point_field(p.wavelength, ranges), atol=1e-11)
    assert antenna(0., p.ground_distance, 0., .1, p.height, angle) == pytest.approx(1.)


def test_plan_view_tangent():
    from visualization import plan_view
    for full in (False, True):
        for x in (-.075, 0., .075):
            p = Physical(offset=-x)
            origin, radar, scale = plan_view(p, .075, 380, 320, full)
            np.testing.assert_allclose((radar-origin)/scale, [x, 2.])
            assert bool(radar[1] < 320) == full


@pytest.mark.parametrize("degrees", [0, 30, -45, 90])
def test_elevation_projection(degrees):
    from config import Config
    from simulation import simulate, radial_limit, tip_radial_speed
    p = Physical(elevation=np.deg2rad(degrees))
    r = simulate(Config(physical=p))
    times = np.linspace(0, 1/r.rotation, 20001)
    peak = abs(tip_radial_speed(r, times)).max()
    assert peak == pytest.approx(radial_limit(r), abs=1e-5)
    assert peak/r.speed == pytest.approx(np.cos(p.elevation), abs=.0004)
    assert r.tip_hz == pytest.approx(2*peak/p.wavelength, abs=.001)
    assert r.spacing == pytest.approx(2*r.speed/(np.pi*p.diameter))
    if degrees == 90:
        assert r.wave.rms < 1e-12


@pytest.mark.parametrize("teeth", [2, 4])
@pytest.mark.parametrize("normalized", [True, False])
def test_union(teeth, normalized):
    p = Physical(teeth=teeth, normalized=normalized)
    r, b = p.diameter / 2, p.width / 2
    a = np.sqrt(r*r - b*b)
    for t in (0., .001, .01, .05, .5, .85, .99, 1.):
        m = build(replace(p, tooth=t))
        polygon = Polygon(m.vertices)
        assert polygon.is_valid and polygon.exterior.is_ccw
        assert m.lengths.min() > 0
        assert m.lengths.max() <= p.mesh + 1.e-12
        assert np.all((m.normals * m.xy).sum(axis=1) > 0)
        assert np.max(np.linalg.norm(m.vertices, axis=1)) == pytest.approx(r)
        assert m.core == pytest.approx(r*(1-t) + (t*b if normalized else 0))
        # Verify every vertex belongs to the *outermost* primitive at its
        # bearing. This catches internal rectangle seams and very short
        # corner protrusions, including the core covering part of an end.
        x, y = np.abs(m.vertices).T
        distance = np.maximum(x - a, y - b)
        if teeth == 4:
            distance = np.minimum(distance, np.maximum(y - a, x - b))
        exterior = np.minimum(distance, np.hypot(x, y) - m.core)
        np.testing.assert_allclose(exterior, 0, atol=1e-13)
        if t == 0.:
            assert len(m.corners) == 0
        if t == 1. and teeth == 2:
            assert len(m.corners) == 4
            assert polygon.area == pytest.approx(4*a*b)


def test_rough_geometry():
    p = Physical(mesh=.002, roughness=.001, correlation=.001)
    m = build(p)
    assert m.warnings
    assert Polygon(m.vertices).is_valid
    assert m.lengths.max() <= p.correlation / 4 + 1e-12
    np.testing.assert_allclose(np.linalg.norm(m.normals, axis=1), 1.)
    assert m.radius == pytest.approx(np.linalg.norm(m.vertices, axis=1).max())


def _cross(a, b):
    return a[..., 0] * b[..., 1] - a[..., 1] * b[..., 0]


def _direct_mask(vertices, xy, normals, source):
    # Independent slow ray vs all segments. Check fractional distance to
    # the midpoint so we never count the destination segment as a blocker.
    rays = xy - source
    front = np.sum(normals * rays, axis=1) < 0.
    v = vertices - source
    segments = np.roll(vertices, -1, axis=0) - vertices
    with np.errstate(divide="ignore", invalid="ignore"):
        det = _cross(rays[:, None], segments)
        t = _cross(v, segments) / det
        f = _cross(v, rays[:, None]) / det
    blocked = ((t > 0.) & (t < 1. - 1e-10) & (f >= 0.) & (f <= 1.)).any(axis=1)
    return front, front & ~blocked


@pytest.mark.parametrize("roughness,baseline", [(0., 0.), (.0003, .05)])
def test_occlusion(roughness, baseline):
    p = Physical(roughness=roughness, baseline=baseline, teeth=4, offset=.04,
                 distance=.21, edge=.0005, beamwidth=1., point_strength=.0001)
    mesh = build(p)
    blocked = 0
    for theta in (.214, .9, 2.15):
        frame = inspect(p, mesh, theta, 30.)
        vertices = mesh.vertices @ np.array([[np.cos(theta), np.sin(theta)],
                                             [-np.sin(theta), np.cos(theta)]])
        tx = np.array([-p.offset - baseline / 2, -p.distance])
        rx = np.array([-p.offset + baseline / 2, -p.distance])
        ft, vt = _direct_mask(vertices, frame.xy, frame.normals, tx)
        fr, vr = _direct_mask(vertices, frame.xy, frame.normals, rx)
        np.testing.assert_array_equal(frame.front, ft & fr)
        np.testing.assert_array_equal(frame.visible, vt & vr)
        blocked += np.count_nonzero(frame.front & ~frame.visible)
        expected = frame.contributions.sum() + frame.point_fields.sum()
        assert field(p, mesh, np.array([theta]))[0] == pytest.approx(expected)
        simple = inspect(replace(p, occlusion=False), mesh, theta, 30.)
        np.testing.assert_array_equal(simple.front, simple.visible)
    assert blocked > 0


def test_antenna_and_point():
    # A point at the half-power angle sees sqrt(1/2) on each leg.
    p = Physical(reflectivity=0., point_strength=1., point_phase=.7, beamwidth=.8)
    mesh = build(p)
    on_axis = field(p, mesh, [1.])[0]
    hp = field(replace(p, pointing=.4), mesh, [1.])[0]
    assert hp / on_axis == pytest.approx(.5)
    # For a raised marker the smooth disk stays fixed while the marker moves.
    p = replace(p, tooth=0., point_x=.075)
    mesh = build(p)
    a, b = inspect(p, mesh, 0., 100.), inspect(p, mesh, np.pi / 2, 100.)
    np.testing.assert_allclose(a.points, [[.075, 0.]])
    np.testing.assert_allclose(b.points, [[0., .075]], atol=1e-14)
    assert abs(a.point_fields[0]) != pytest.approx(abs(b.point_fields[0]))
