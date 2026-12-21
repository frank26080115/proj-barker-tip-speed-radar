"""Repeatable physics checks shared between the GUI and pytest."""
from dataclasses import replace

import numpy as np
from scipy.special import jv

from config import Physical
from geometry import build
from propagation import point_field
from scattering import field

TAU = 2 * np.pi


def _angles(n):
    return np.arange(n, dtype=float) * (TAU / n)


def _relative(x, y):
    return np.linalg.norm(x - y) / np.linalg.norm(y)


def _moving_point(wavelength):
    # Keep the phase increment below pi and the point outside zero range.
    rate = 40_000.
    time = np.arange(4096) / rate
    errors = []
    for v in (-100., -5., 1., 20., 120.):
        signal = point_field(wavelength, 20 + v * time)
        phase_rate = np.diff(np.unwrap(np.angle(signal))).mean() * rate
        # Receding motion has *negative* signed frequency under -2kR.
        errors.append(abs(-phase_rate / TAU - 2 * v / wavelength))
    return max(errors)


def _disk():
    residuals = []
    angles = _angles(256)
    for step in (.002, .001, .0005):
        p = Physical(tooth=0., mesh=step)
        mesh = build(p)
        # Deliberately rotate a polygon as a control for mesh-induced Doppler.
        polygon = field(p, replace(mesh, invariant=False), angles)
        residuals.append(polygon.std() / abs(polygon.mean()))
    disk = field(p, mesh, angles)
    return disk.std() / abs(disk.mean()), residuals


def _point_harmonics():
    # Start on -Y, so range = D - r*cos(theta) to first order in r/D.
    # Set surface reflectivity to zero leaving only the raised marker.
    r, d, omega = .075, 10_000., 1000.
    p = Physical(tooth=0., distance=d, reflectivity=0.,
                 point_strength=1., point_y=-r)
    angles = _angles(2048)
    wave = field(p, build(p), angles) * d**2 * np.exp(2j * TAU * d / p.wavelength)
    beta = 2 * TAU * r / p.wavelength
    phase_error = np.max(abs(wave - np.exp(1j * beta * np.cos(angles))))
    v = -np.gradient(np.unwrap(np.angle(wave)), TAU / len(wave), edge_order=2)
    v *= omega * p.wavelength / (2 * TAU)
    velocity_error = np.max(abs(v - omega * r * np.sin(angles)))
    coeff = np.fft.fft(wave) / len(wave)
    bessel_error = np.max(abs(abs(coeff[:80]) - abs(jv(np.arange(80), beta))))
    opposite = field(replace(p, point_y=r), build(p), angles)
    pair = wave + opposite * d**2 * np.exp(2j * TAU * d / p.wavelength)
    odd = np.linalg.norm(np.fft.fft(pair)[1::2]) / np.linalg.norm(np.fft.fft(pair))
    symmetry = _relative(pair, np.roll(pair, len(angles) // 2))
    return phase_error, velocity_error, bessel_error, odd, symmetry


def _plate():
    # Isolate an open strip. Its normal is -Y, with no end or back faces.
    # Reuse the production incidence, summation and propagation code.
    length, n = .15, 750
    p = Physical(tooth=1., distance=50_000., occlusion=False)
    x = ((np.arange(n) + .5) / n - .5) * length
    mesh = replace(build(p), xy=np.column_stack((x, np.zeros(n))),
                   normals=np.tile([0., -1.], (n, 1)),
                   lengths=np.full(n, length / n), reflectivity=np.ones(n, complex))
    theta = np.deg2rad(np.linspace(0., 60., 1201))
    amplitude = abs(field(p, mesh, theta))
    amplitude /= amplitude[0]
    theory = np.cos(theta) * np.sinc(2 * length * np.sin(theta) / p.wavelength)
    first = np.flatnonzero(np.diff(amplitude) > 0)[0]
    expected = np.arcsin(p.wavelength / (2 * length))
    return np.max(abs(amplitude - abs(theory))), np.rad2deg(theta[first]), np.rad2deg(expected)


def _refinement():
    coarse, fine = [], []
    for tooth in (.5, 1.):
        waves = []
        for step in (.002, .001, .0005, .00025):
            p = Physical(tooth=tooth, mesh=step)
            waves.append(field(p, build(p), _angles(512)))
        for errors, a, b in ((coarse, waves[0], waves[1]), (fine, waves[2], waves[3])):
            errors.append((_relative(a, b), _relative(abs(np.fft.fft(a)), abs(np.fft.fft(b)))))
    return np.array(coarse), np.array(fine)


def checks():
    p = Physical(reflectivity=0., point_strength=1.)
    signal = field(p, build(p), _angles(128))
    ac = signal.std()
    yield "Stationary point", bool(ac < 1e-13 and abs(signal.mean()) > 0), f"AC RMS {ac:.2e}"

    error = _moving_point(p.wavelength)
    yield "Radial Doppler", bool(error < 1e-6), f"Worst of 5 speeds: {error:.2e} Hz"

    ratio, polygon = _disk()
    yield ("Smooth disk", bool(ratio < 1e-12 and polygon[-1] < polygon[0] / 5),
           f"AC/DC {ratio:.2e}. Rotating mesh control 2 -> 0.5 mm: {polygon[0]:.2e} -> {polygon[-1]:.2e}")

    phase, velocity, bessel, odd, symmetry = _point_harmonics()
    yield ("Rotating point", bool(phase < 2e-4 and velocity < .002 and bessel < 5e-5),
           f"Max field error {phase:.2e}, velocity error {velocity:.2e} m/s, Bessel error {bessel:.2e}")
    yield ("Opposing points", bool(odd < 1e-8 and symmetry < 1e-8),
           f"Odd amplitude ratio {odd:.2e}, half-turn residual {symmetry:.2e}")

    p = Physical(tooth=1.)
    wave = field(p, build(p), _angles(512))
    mismatch = _relative(wave, np.roll(wave, len(wave) // 2))
    yield "Bar symmetry", bool(mismatch < 1e-10), f"Half-turn residual {mismatch:.2e}"

    error, first, expected = _plate()
    yield ("Flat strip", bool(error < .0002 and abs(first - expected) < .03),
           f"First null {first:.2f} deg vs {expected:.3f} deg predicted, max amplitude error {error:.2e}")

    coarse, fine = _refinement()
    yield ("Mesh refinement", bool(np.all(fine < coarse) and np.max(fine) < .01),
           f"Worst relative error, 2->1 vs 0.5->0.25 mm. Field {coarse[:,0].max():.2%} -> "
           f"{fine[:,0].max():.2%}, spectrum {coarse[:,1].max():.2%} -> {fine[:,1].max():.2%}")

    amplitude = abs(point_field(p.wavelength, [2., 4.]))
    ratio = amplitude[0] / amplitude[1]
    yield ("Range loss", bool(abs(ratio - 4) < 1e-12),
           f"2 m / 4 m field ratio {ratio:.4g}, power ratio {ratio**2:.4g}")

    p = Physical(roughness=.0001, diffuse=.15)
    a, b, c = build(p), build(p), build(replace(p, seed=p.seed + 1))
    same = np.array_equal(a.vertices, b.vertices) and np.array_equal(
        field(p, a, _angles(128)), field(p, b, _angles(128)))
    distinct = not np.array_equal(a.vertices, c.vertices)
    yield ("Roughness seed", same and distinct,
           f"Repeated mesh and field equal: {same}. Different seed changes mesh: {distinct}")
