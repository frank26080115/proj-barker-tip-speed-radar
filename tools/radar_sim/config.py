"""Immutable settings shared by the headless engine and the instrument.
SI throughout (m, s, Hz, V, rad), except explicit ppm, dB and RPM fields.
"""
from dataclasses import dataclass
from math import sin, cos

C = 299_792_458.0
MPH = 0.44704  # m/s per mph
TAU = 6.283185307179586


@dataclass(frozen=True)
class Physical:
    """Everything affecting the angular scattering table, and only that."""
    diameter: float = .15
    width: float = .025
    tooth: float = .5
    normalized: bool = True
    teeth: int = 2
    mesh: float = .001
    roughness: float = 0.
    correlation: float = .005
    seed: int = 42
    diffuse: float = 0.
    edge: float = 0.
    point_x: float = 0.
    point_y: float = 0.
    point_strength: float = 0.
    point_phase: float = 0.
    reflectivity: float = 1.
    occlusion: bool = True
    distance: float = 2.
    offset: float = 0.
    pointing: float = 0.
    beamwidth: float = 0.
    carrier: float = 10.525e9
    carrier_ppm: float = 0.
    baseline: float = 0.
    elevation: float = 0.  # radians down from horizontal
    weighting: str = "Front"  # Perimeter ablation, also Uniform and Both sides

    @property
    def ground_distance(self):
        return self.distance * cos(self.elevation)

    @property
    def height(self):
        return self.distance * sin(self.elevation)

    @property
    def wavelength(self):
        return C / (self.carrier * (1 + self.carrier_ppm * 1e-6))


@dataclass(frozen=True)
class Receiver:
    iq: bool = False
    phase: float = 0.
    practical: bool = False
    rate: float = 40_000.
    clock_ppm: float = 0.
    bits: int = 12
    full_scale: float = 1.
    bias: float = .5
    gain: float = 20.
    leakage: float = 0.
    noise: float = 0.
    highpass: float = 50.
    lowpass: float = 14_000.
    order: int = 4
    mains: float = 0.
    interference: float = 0.
    interference_hz: float = 1_000.
    oversample: int = 4
    seed: int = 42


@dataclass(frozen=True)
class DSP:
    size: int = 2048
    window: str = "hann"
    overlap: float = .5
    pad: int = 1
    remove_dc: bool = True
    kaiser_beta: float = 8.6


@dataclass(frozen=True)
class Detection:
    min_hz: float = 100.
    max_hz: float = 0.  # 0 follows the ADC Nyquist limit
    snr_db: float = 15.
    fixed_db: float = -65.
    min_bins: int = 2
    width_hz: float = 0.
    consecutive: int = 1
    max_clip: float = .001
    percentile: float = .99
    # Independent tachometer inputs. Never infer these from target settings.
    assumed_diameter: float = .15
    repeats: int = 2


@dataclass(frozen=True)
class Config:
    physical: Physical = Physical()
    receiver: Receiver = Receiver()
    dsp: DSP = DSP()
    detection: Detection = Detection()
    speed: float = 250 * MPH
    rpm: float | None = None  # overrides speed when set
    initial: float = 0.
    clockwise: bool = False
    duration: float = .25
    angular: int = 4096
    interpolation: str = "cubic"
    acceleration: float = 0.  # signed angular acceleration in rad/s²
