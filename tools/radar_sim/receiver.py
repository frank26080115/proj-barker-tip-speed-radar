"""Project a periodic complex field onto the mixer, then simulate the ADC.

Voltages here are an arbitrary linear calibration. Gain is V per unit of
field; noise and interference are input referred, before the gain stage.
"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from scipy import signal
from scipy.io import wavfile

from config import Receiver


@dataclass
class Waveform:
    time: np.ndarray       # Actual sample times in seconds
    field: np.ndarray      # Unmodified complex return at those times
    samples: np.ndarray    # Mixer or quantized ADC output in volts
    clipping: float        # Fraction of sampled instants outside either rail
    rms: float             # AC RMS in V, including both quadratures if present
    rate: float            # Nominal sample rate used by the instrument
    analog: np.ndarray | None = None  # Filtered before clipping and quantization


def acquire(r: Receiver, duration: float, field_at_time: Callable) -> Waveform:
    """Sample a complex field callback, which must also support negative times.

    Duration specifies the *nominal* record length. The clock perturbation
    affects the actual sample times, not the instrument's frequency scale.
    """
    rate = r.rate * (1 + r.clock_ppm * 1e-6)
    n = round(duration * r.rate)
    if n <= 0 or rate <= 0 or not 1 <= r.bits <= 16 or r.full_scale <= 0:
        raise ValueError("Check ADC rate, duration, resolution and full scale")
    time = np.arange(n) / rate
    if not r.practical:
        field = field_at_time(time)
        samples = r.gain * _mix(field, r)
        clipping = 0.0
    else:
        field, analog = _front_end(r, n, rate, field_at_time)
        channels = _channels(analog)
        clipped = (channels < 0) | (channels > r.full_scale)
        clipping = float(np.mean(np.any(clipped, axis=1)))
        volts = _codes(channels, r) * (r.full_scale / (2**r.bits - 1))
        samples = volts[:, 0] + 1j * volts[:, 1] if r.iq else volts[:, 0]
    # Reduce cancellation error for large biases and very small AC returns.
    rms = float(np.std(samples - samples[0]))
    return Waveform(time, field, samples, clipping, rms, r.rate, analog if r.practical else samples)


def _mix(field, r):
    rotated = field * np.exp(1j * r.phase)
    return rotated if r.iq else rotated.real


def _front_end(r, n, rate, field_at_time):
    os = r.oversample
    if os < 1 or r.order < 1 or min(r.highpass, r.lowpass) < 0:
        raise ValueError("Invalid oversampling or filter setting")
    internal_rate = rate * os
    bias = r.bias * (1 + 1j if r.iq else 1)
    filters = []
    for kind, cutoff in (("highpass", r.highpass), ("lowpass", r.lowpass)):
        if cutoff:
            if os == 1 and kind == "lowpass":
                raise ValueError("Use at least 2x oversampling for pre-ADC low-pass filtering")
            if cutoff >= internal_rate / 2:
                raise ValueError("Filter cutoff exceeds internal Nyquist frequency. Increase oversampling.")
            filters.append(signal.butter(r.order, cutoff, kind, fs=internal_rate, output="sos"))

    # Allow the slowest pole to settle for twelve time constants on the
    # actual periodic signal. Carry state between blocks to bound memory.
    sos = np.vstack(filters) if filters else None
    warmup = 0
    if sos is not None:
        poles = signal.sos2zpk(sos)[1]
        radius = max(abs(poles))
        if radius >= 1:
            raise ValueError("Unstable filter. Move cutoff away from zero or internal Nyquist.")
        if radius:
            warmup = int(np.ceil(-12 / np.log(radius)))
    rng = np.random.default_rng(r.seed)
    field = np.empty(n, dtype=complex)
    samples = np.empty(n, dtype=complex if r.iq else float)
    state = None
    for start in range(-warmup, n * os, 131072):
        stop = min(start + 131072, n * os)
        t = np.arange(start, stop) / internal_rate
        e = field_at_time(t)
        x = _mix(e, r) + r.leakage
        if r.noise:
            # Hold input noise density fixed as oversampling changes. The
            # knob specifies RMS in a nominal 0..Fs/2 band per channel.
            noise = rng.standard_normal(t.size)
            if r.iq:
                noise = noise + 1j * rng.standard_normal(t.size)
            x += r.noise * np.sqrt(os) * noise
        if r.mains:
            x += r.mains * np.sin(2 * np.pi * 60 * t)
        if r.interference:
            x += r.interference * np.sin(2 * np.pi * r.interference_hz * t)
        if sos is not None:
            if state is None:
                # Subtract a fixed pedestal for conditioning. A high-pass
                # rejects this exactly. A low-pass alone passes it unchanged.
                pedestal = x[0]
                state = np.zeros((len(sos), 2), dtype=x.dtype)
            x, state = signal.sosfilt(sos, x - pedestal, zi=state)
            if not r.highpass:
                x += pedestal
        if stop > 0:
            first = max(0, (start + os - 1) // os)
            out = slice(first, (stop + os - 1) // os)
            pick = slice(first * os - start, None, os)
            field[out] = e[pick]
            samples[out] = x[pick] * r.gain + bias
    # Memoryless gain, bias and saturation commute with selecting the ADC
    # instants. Only filtering and noise generation need the denser grid.
    return field, samples


def _channels(x):
    return np.column_stack((x.real, x.imag)) if np.iscomplexobj(x) else x[:, None]


def _codes(volts, r):
    scale = (2**r.bits - 1) / r.full_scale
    return np.rint(np.clip(volts, 0, r.full_scale) * scale).astype("<u2")


def export(wave: Waveform, r: Receiver, path):
    """Export SI volts except for raw ADC codes. I/Q files use I then Q.

    For ideal mode raw files only, add the configured bias to the bipolar
    waveform and run it through the selected ADC. WAV uses float32 volts.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    channels = _channels(wave.samples)
    if suffix == ".csv":
        header = "time_s,i_V,q_V" if r.iq else "time_s,if_V"
        np.savetxt(path, np.column_stack((wave.time, channels)), delimiter=",", header=header, comments="")
    elif suffix == ".npy":
        np.save(path, wave.samples)
    elif suffix == ".wav":
        wavfile.write(path, round(wave.rate), channels.astype(np.float32))
    elif suffix in (".bin", ".raw", ".u16"):
        volts = channels if r.practical else channels + r.bias
        _codes(volts, r).tofile(path)
    else:
        raise ValueError("Choose .csv, .npy, .wav or .bin")
