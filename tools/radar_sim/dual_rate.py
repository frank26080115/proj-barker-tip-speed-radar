"""Sequential slow comb measurement and fast Doppler burst, without Qt.

The slow signal alone supplies a passage frequency. No actual diameter or
rotational speed is passed to the measurement functions below.
"""
from dataclasses import dataclass, replace
from math import ceil, pi

import numpy as np

import crossings
import harmonics
import receiver
import simulation
from config import C, Config, Receiver

SLOW_RATE = 30_000
SLOW_SIZE = 4096
FAST_RATE = 500_000
METHODS = ("Interval", "Normalized slope", "Sine fit", "Hilbert")


def slow_config(config):
    """One firmware-sized FFT by default. Allow extra frames for confirmation."""
    dsp = replace(config.dsp, size=SLOW_SIZE)
    hop = max(1, round(SLOW_SIZE * (1-dsp.overlap)))
    count = SLOW_SIZE + hop*(config.detection.consecutive-1)
    return replace(config, receiver=replace(config.receiver, rate=SLOW_RATE),
                   dsp=dsp, duration=count/SLOW_RATE)


@dataclass
class Burst:
    receiver: Receiver
    wave: receiver.Waveform
    spacing: float
    start_time: float  # actual seconds from first slow sample to first fast one


def acquire_fast(slow, gap=0.):
    """Synthesize a later capture directly from the same angular field LUT."""
    r = slow.config.receiver
    if r.rate != SLOW_RATE or slow.config.dsp.size != SLOW_SIZE:
        raise ValueError("Waiting for the 30 kS/s harmonic capture.")
    if gap < 0:
        raise ValueError("Switch delay cannot be negative.")
    comb = slow.estimates[harmonics.METHOD]
    spacing = comb.filtered_hz
    if not comb.valid or not spacing:
        raise ValueError("No RPM lock · " + comb.status + ". Fast capture skipped.")
    # Two center periods plus filter context. Keep RAM requirements visible,
    # especially on low-RPM targets. No upsampling of the first ADC record.
    count = max(8192, ceil(6*FAST_RATE/spacing))
    if count > 131072:
        raise ValueError("Fast burst would exceed 131,072 samples at this spacing.")
    # The receiver noise control denotes RMS in the nominal Nyquist band.
    # Keep the white-noise density fixed and use an independent realization.
    fast = replace(r, rate=FAST_RATE, seed=r.seed+1, noise=r.noise*np.sqrt(FAST_RATE/r.rate))
    start_time = len(slow.wave.samples)/(r.rate*(1+r.clock_ppm*1e-6)) + gap
    lut = simulation.interpolator(slow.angles, slow.field, slow.config.interpolation)

    def field(t):
        return lut(slow.config.initial + slow.omega*(start_time+t))

    wave = receiver.acquire(fast, count/FAST_RATE, field)
    return Burst(fast, wave, spacing, start_time)


def frequencies(d, fit_min=80, floor=5):
    """Same confidence gates and excerpt maxima as the Crossings view."""
    local = d.local
    fit = np.where(local.fit_quality >= fit_min/100, local.fit_hz, np.nan)
    phase = crossings.gated_phase(local.hilbert_hz, local.envelope, floor)
    return d.hz, local.slope_hz, fit, abs(phase)


@dataclass(frozen=True)
class Reading:
    rpm: float
    speed: float | None
    diameter: float | None
    status: str


def measure(spacing, repeats, carrier, doppler_hz, rate, clipping, max_clip):
    """Use measured line spacing and a separate Doppler trace, in SI units."""
    if spacing <= 0 or repeats < 1 or carrier <= 0:
        raise ValueError("Invalid spacing, pass count or carrier.")
    rpm = 60*spacing/repeats
    if clipping > max_clip:
        return Reading(rpm, None, None, "Fast ADC clipped")
    usable = doppler_hz[np.isfinite(doppler_hz) & (doppler_hz > 0)]
    if not len(usable):
        return Reading(rpm, None, None, "No usable Doppler estimate")
    peak = float(usable.max())
    if peak >= rate/2:
        return Reading(rpm, None, None, "Peak at or above Nyquist")
    speed = peak*C/(2*carrier)
    return Reading(rpm, speed, speed*60/(pi*rpm), "Experimental")


def readings(slow, burst, d, fit_min=80, floor=5):
    det = slow.config.detection
    return {name: measure(burst.spacing, det.repeats, slow.config.physical.carrier,
                          hz, burst.wave.rate, burst.wave.clipping, det.max_clip)
            for name, hz in zip(METHODS, frequencies(d, fit_min, floor))}


def simulate(config=Config(), gap=0.):
    """Headless two-stage measurement. Invalid comb lock raises ValueError."""
    slow = simulation.simulate(slow_config(config))
    burst = acquire_fast(slow, gap)
    d = crossings.analyze(burst.wave, burst.spacing, fit_length=113)
    return slow, burst, d, readings(slow, burst, d)
