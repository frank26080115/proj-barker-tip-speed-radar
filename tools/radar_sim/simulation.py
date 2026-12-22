"""Headless rigid rotation, periodic field interpolation and instrument diagnostics."""
from dataclasses import dataclass, replace
from functools import lru_cache
from time import perf_counter
import math

import numpy as np
from scipy.interpolate import CubicSpline
from scipy.optimize import minimize_scalar

from config import C, MPH, TAU, Config, Physical
import geometry
import scattering
import receiver
import dsp
import estimators
import harmonics


@dataclass(frozen=True)
class Result:
    config: Config
    mesh: geometry.Mesh
    angles: np.ndarray
    field: np.ndarray
    omega: float
    wave: receiver.Waveform
    spectrum: dsp.Spectrum
    estimates: dict
    elapsed: float

    def measured_speed(self, method, filtered=False):
        est = self.estimates[method]
        if method == harmonics.METHOD:
            return est.speed(self.config.detection, filtered)
        hz = est.filtered_hz if filtered else est.hz
        return self.speed_at(hz) if hz is not None else None

    @property
    def speed(self):
        return abs(self.omega) * self.mesh.radius

    @property
    def rotation(self):
        return abs(self.omega) / TAU

    @property
    def spacing(self):
        p = self.config.physical
        symmetric = not (p.roughness or p.diffuse or
                         (p.point_strength and (p.point_x or p.point_y)))
        return self.rotation * (p.teeth if symmetric else 1)

    @property
    def nyquist(self):
        return self.wave.rate / 2

    @property
    def tip_hz(self):
        return 2 * radial_limit(self) / self.config.physical.wavelength

    def speed_at(self, hz):
        # The instrument knows its nominal frequency, not the injected error.
        return hz * C / (2 * self.config.physical.carrier)

    def time_at_angle(self, angle):
        """First matching pose in the recorded time interval, if reached."""
        if not self.omega:
            return 0. if abs(math.remainder(angle - self.config.initial, TAU)) < 1e-9 else None
        delta = (angle - self.config.initial) * np.sign(self.omega) % TAU
        t = delta / abs(self.omega)
        return t if t <= self.wave.time[-1] else None


def axis_scale(p, units):
    """Convert nominal Doppler Hz into horizontal-axis coordinates."""
    mps = C / (2 * p.carrier)
    return {"Hz": 1., "kHz": .001, "mph": mps / MPH, "km/h": mps * 3.6, "m/s": mps}[units]


def tip_radial_speed(result, times):
    """Signed path rate of one actual outermost point, for overlays only.

    Resolve ties deterministically toward +X, then +Y. This is a material
    point even on a homogeneous disk whose coherent field is stationary.
    """
    p, mesh = result.config.physical, result.mesh
    vertices = mesh.vertices
    if p.point_strength:
        vertices = np.vstack((vertices, [p.point_x, p.point_y]))
    tips = vertices[np.linalg.norm(vertices, axis=1) >= mesh.radius - 1e-12]
    leading = tips[tips[:, 0] >= tips[:, 0].max() - 1e-12]
    a, b = leading[leading[:, 1].argmax()]
    theta = result.config.initial + result.omega * times + .5*result.config.acceleration*times**2
    x = a*np.cos(theta) - b*np.sin(theta)
    y = a*np.sin(theta) + b*np.cos(theta)
    dy = y + p.ground_distance
    def leg(dx):
        return (result.omega + result.config.acceleration*times) * (x*dy - y*dx) / np.hypot(np.hypot(dx, dy), p.height)
    return (leg(x+p.offset+p.baseline/2) + leg(x+p.offset-p.baseline/2)) / 2


def radial_limit(result):
    """Kinematic ceiling over a full revolution, independent of visibility.

    A ray tangent to the outermost trajectory attains full speed in the
    level monostatic case. At elevation or with separated phase centers
    maximize the actual mean path rate, including finite range.
    """
    p = result.config.physical
    if not (p.baseline or p.elevation) or not result.omega:
        return result.speed

    def projection(angle):
        x, y = np.cos(angle), np.sin(angle)
        dy = result.mesh.radius * y + p.ground_distance
        def leg(offset):
            dx = result.mesh.radius * x + offset
            return (x * p.ground_distance - y * offset) / np.hypot(np.hypot(dx, dy), p.height)
        return np.abs(leg(p.offset - p.baseline / 2) + leg(p.offset + p.baseline / 2)) / 2

    step = TAU / 720
    idx = np.argmax(projection(np.arange(720) * step))
    best = minimize_scalar(lambda a: -projection(a), method="bounded",
                           bounds=((idx - 1) * step, (idx + 1) * step))
    return -best.fun * result.speed


def recommended_angles(radius, wavelength):
    # Bound the worst round-trip phase step to pi/8. This criterion alone
    # cannot resolve a sharp shadow boundary. Check convergence separately.
    minimum = 16 * (4 * np.pi * radius / wavelength)
    return max(1024, 2 ** math.ceil(math.log2(max(1, minimum))))


@lru_cache(maxsize=5)
def lookup(p: Physical, angular: int):
    """Only field-changing settings and angular resolution key the cache."""
    if angular < 16 or p.wavelength <= 0:
        raise ValueError("Choose a positive wavelength and at least 16 angles.")
    mesh = geometry.build(p)
    angles = np.arange(angular) * (TAU / angular)
    field = scattering.field(p, mesh, angles)
    angles.setflags(write=False)
    field.setflags(write=False)
    return mesh, angles, field


def interpolator(angles, field, method):
    """Periodic interpolation in the complex plane, never on wrapped phase."""
    a, y = np.append(angles, TAU), np.append(field, field[0])
    if method == "linear":
        return lambda theta: np.interp(np.remainder(theta, TAU), a, y)
    if method == "cubic":
        return CubicSpline(a, y, bc_type="periodic", extrapolate="periodic")
    raise ValueError("Unknown interpolation method")


def simulate(config=Config()):
    """One complete measurement. Safe to call without a QApplication."""
    start = perf_counter()
    p, r, d = config.physical, config.receiver, config.dsp
    if config.speed < 0 or (config.rpm is not None and config.rpm < 0):
        raise ValueError("Select rotation direction separately from speed.")
    mesh, angles, field = lookup(p, config.angular)
    omega = (config.speed / mesh.radius if config.rpm is None else config.rpm * TAU / 60)
    if config.clockwise:
        omega = -omega
    at = interpolator(angles, field, config.interpolation)
    wave = receiver.acquire(r, config.duration, lambda t: at(
        config.initial + omega * t + .5 * config.acceleration * t**2))
    spectrum = dsp.analyze(wave, d)
    # Keep target geometry, speed, carrier errors and simulated field out of
    # the estimator. Evaluation against truth takes place after estimation.
    estimates = estimators.estimate(spectrum, config.detection, wave.clipping)
    estimates[harmonics.METHOD] = harmonics.measure(spectrum, config.detection, wave.clipping)
    return Result(config, mesh, angles, field, omega, wave, spectrum, estimates,
                  perf_counter() - start)


def preview(config):
    # Keep the physical mesh and random realization unchanged while dragging.
    return replace(config, angular=min(config.angular, 1024))


def diagnostics(result):
    """Format the instrument's scalar diagnostics off the GUI thread."""
    c, p = result.config, result.config.physical
    df = result.wave.rate / c.dsp.size
    spacing = result.spacing
    radial = radial_limit(result)
    harmonics = max(0, math.ceil(result.tip_hz / spacing) - 1) if spacing else 0
    entries = [
        ("Wavelength", f"{1000*p.wavelength:.4f} mm"),
        ("Elevation", f"{math.degrees(p.elevation):.1f}°"),
        ("Height above rotor", f"{p.height:.3f} m"),
        ("Doppler per mph", f"{2*MPH/p.wavelength:.4f} Hz"),
        ("Doppler per km/h", f"{2/3.6/p.wavelength:.4f} Hz"),
        ("Tip Doppler limit", f"{result.tip_hz:,.2f} Hz"),
        ("Max radial (path)", f"{radial/MPH:.2f} mph"),
        ("Nominal Nyquist", f"{result.nyquist:,.2f} Hz"),
        ("Unaliased radial", f"{result.speed_at(result.nyquist)/MPH:.2f} mph"),
        ("FFT bin spacing", f"{df:.3f} Hz  /  {result.speed_at(df)/MPH:.3f} mph"),
        ("Window ENBW", f"{result.spectrum.enbw:.3f} Hz"),
        ("FFT duration", f"{1000/df:.3f} ms"),
        ("Turns / FFT", f"{result.rotation/df:.3f}"),
        ("Rotation", f"{result.rotation:.3f} Hz  /  {result.rotation*60:,.1f} rpm"),
        ("Tooth passage", f"{p.teeth*result.rotation:.3f} Hz"),
        ("Harmonic spacing", f"{spacing:.3f} Hz  /  {result.speed_at(spacing)/MPH:.2f} mph"),
        ("Orders below tip", str(harmonics)),
        ("LUT / phase guideline", f"{c.angular}  /  {recommended_angles(result.mesh.radius, p.wavelength)}"),
        ("ADC peak", f"{np.max(np.abs(result.wave.samples)):.5g} V"),
        ("ADC RMS incl. DC", f"{np.sqrt(np.mean(np.abs(result.wave.samples)**2)):.5g} V"),
        ("ADC AC RMS", f"{result.wave.rms:.5g} V"),
        ("Clipped", f"{100*result.wave.clipping:.4f} %"),
    ]
    return entries
