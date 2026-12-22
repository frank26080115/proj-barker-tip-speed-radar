"""Windowed FFTs of ADC samples. No simulated velocity enters this module."""

from dataclasses import dataclass, replace

import numpy as np
from scipy import fft, signal

from config import DSP
from receiver import Waveform

WINDOW_NAMES = {
    "boxcar": "Rectangular", "hann": "Hann", "hamming": "Hamming",
    "blackman": "Blackman", "blackmanharris": "Blackman-Harris", "flattop": "Flat top",
    "kaiser": "Kaiser",
}
WINDOWS = tuple(WINDOW_NAMES)
MODES = ("Amplitude", "Power", "dB", "dBFS", "PSD", "Peak dB")


@dataclass
class Spectrum:
    hz: np.ndarray         # Display grid, two-sided for I/Q
    times: np.ndarray      # Actual time at the center of each record in seconds
    frames: np.ndarray     # Peak amplitude, shape (records, frequency bins)
    enbw: float            # Equivalent noise bandwidth, Hz
    rate: float            # Nominal samples per second
    spacing: float         # Unpadded bin spacing, Hz
    iq: bool

    @property
    def amplitude(self):
        return self.frames[0]

    def power(self):
        """Tone mean square, V². Divide by ENBW to obtain V²/Hz."""
        power = self.frames ** 2
        if not self.iq:
            # Interior real tones were doubled in amplitude and share
            # energy between +/- frequencies. DC and Nyquist do not.
            end = -1 if np.isclose(self.hz[-1], self.rate/2, rtol=1e-12) else None
            power[:, 1:end] *= 0.5
        return power


def window(config):
    shape = ("kaiser", config.kaiser_beta) if config.window == "kaiser" else config.window
    return signal.get_window(shape, config.size, fftbins=True)


def analyze(wave: Waveform, config: DSP, *, starts=None, coefficients=None) -> Spectrum:
    """Keep only complete frames. Zero padding never changes the observation."""
    n = config.size
    if n < 2 or config.pad < 1 or not 0 <= config.overlap < 1:
        raise ValueError("Use a positive FFT size, positive padding factor and overlap below 100%")
    if len(wave.samples) < n:
        raise ValueError(f"Increase duration to at least {1000*n/wave.rate:.3f} ms for this FFT")
    length = n * config.pad
    hop = max(1, round(n * (1 - config.overlap)))
    records = np.lib.stride_tricks.sliding_window_view(wave.samples, n)
    if starts is None:
        starts = np.arange(0, len(records), hop)
    iq = np.iscomplexobj(wave.samples)
    bins = length if iq else length // 2 + 1
    if len(starts) * bins > 10_000_000:
        raise ValueError("Spectrogram exceeds 10 million bins. Reduce overlap, padding or duration.")

    win = window(config)
    gain = win.sum()
    enbw = wave.rate * np.dot(win, win) / gain**2
    if iq:
        hz = fft.fftshift(fft.fftfreq(length, 1 / wave.rate))
    else:
        hz = fft.rfftfreq(length, 1 / wave.rate)
    frames = np.empty((len(starts), bins))
    block = max(1, 262144 // length)
    for start in range(0, len(starts), block):
        x = records[starts[start:start + block]]
        if config.remove_dc:
            # Leave a truly constant record exactly zero, even at high gain.
            x = x - x[:, :1]
            x -= x.mean(axis=1, keepdims=True)
        if iq:
            transform = fft.fftshift(fft.fft(x * win, n=length), axes=-1)
        else:
            transform = fft.rfft(x * win, n=length)
        # Keep phase only for the passage FFTs used by coherent fitting.
        # Store Fourier coefficients before real-tone peak doubling.
        if coefficients is not None:
            coefficients[start:start+block] = transform / gain
        if not iq:
            transform[:, 1:(-1 if length % 2 == 0 else None)] *= 2
        frames[start:start + block] = np.abs(transform) / gain
    times = (wave.time[starts] + wave.time[starts + n - 1]) / 2
    return Spectrum(hz, times, frames, float(enbw), wave.rate, wave.rate / n, iq)


def decibels(values, *, power=False):
    """Keep the same -300 dB numerical floor for amplitude and power."""
    if power:
        return 10 * np.log10(np.maximum(values, 1e-30))
    return 20 * np.log10(np.maximum(values, 1e-15))


def values(spectrum: Spectrum, mode: str, full_scale: float) -> np.ndarray:
    """Return all frames in the requested display units. Nothing is clipped at 0 dB."""
    if mode == "Amplitude":
        return spectrum.frames
    if mode == "Power":
        return spectrum.power()
    if mode == "PSD":
        return spectrum.power() / spectrum.enbw
    if mode == "dB":
        reference = 1.0
    elif mode == "dBFS":
        # A centered, full-scale sinusoid spans both ADC rails.
        if full_scale <= 0:
            raise ValueError("dBFS needs a positive full-scale voltage")
        reference = full_scale / 2
    elif mode == "Peak dB":
        reference = np.maximum(spectrum.frames.max(axis=1, keepdims=True), 1e-15)
    else:
        raise ValueError(f"Unknown display units {mode}")
    return decibels(spectrum.frames / reference)


def display_frame(spectrum, quantity, full_scale, log):
    """Scale the first FFT for display, including separately frozen captures."""
    if quantity == "Full scale":
        if full_scale <= 0:
            raise ValueError("Full scale needs a positive ADC span")
        y = spectrum.amplitude / (full_scale/2)
    elif quantity == "Peak relative":
        y = spectrum.amplitude / max(spectrum.amplitude.max(), 1e-15)
    else:
        first = replace(spectrum, frames=spectrum.frames[:1], times=spectrum.times[:1])
        y = values(first, quantity, full_scale)[0]
    return decibels(y, power=quantity in ("Power", "PSD")) if log else y


@dataclass(frozen=True)
class PassageSettings:
    periods: float = 2.
    pad: int = 8
    subtract: bool = True
    manual: float = 0.  # Hz, zero follows the measured comb


@dataclass
class PassageWindows:
    spacing: float
    size: int
    starts: np.ndarray
    samples: np.ndarray
    spectrum: Spectrum
    db: np.ndarray
    coefficients: np.ndarray | None = None
    settings: PassageSettings | None = None


def passage_windows(wave, config, spacing, periods=1., subtract=True, *, retain=False):
    """Analyze complete windows at one-third-window intervals across the ADC record."""
    if not spacing or not 0 < spacing < wave.rate / 2:
        raise ValueError("No usable spacing. Set a manual frequency or increase the capture FFT size.")
    exact = wave.rate * periods / spacing
    n = round(exact)
    if n < 8:
        raise ValueError("Fewer than 8 samples per window. Increase periods or ADC rate.")
    if n > len(wave.samples):
        raise ValueError("Increase capture duration to fit the selected window.")
    # Round each absolute position separately. A fixed integer hop would
    # walk away from the same blade phase after many turns.
    starts = np.rint(np.arange(len(wave.samples) * 3 / exact) * (exact / 3)).astype(int)
    starts = starts[starts + n <= len(wave.samples)]
    if len(starts) < 3:
        raise ValueError("Increase capture duration to fit three overlapping windows.")
    samples = wave.samples
    if subtract:
        # A shorter window alone cannot remove a line. Fit the measured
        # repetition tone ONCE over the full buffer, with a DC nuisance term.
        # Keep the offset for the ordinary per-window DC option. Complex
        # coefficients allow independent positive and negative I/Q lines.
        phase = np.arange(len(samples)) * (2*np.pi * spacing / wave.rate)
        cosine, sine = np.cos(phase), np.sin(phase)
        basis = np.column_stack((cosine, sine, np.ones(len(samples))))
        a, b, _ = np.linalg.lstsq(basis, samples, rcond=None)[0]
        samples = samples - a*cosine - b*sine
    length = n * config.pad
    bins = length if np.iscomplexobj(samples) else length//2 + 1
    if len(starts)*bins > 10_000_000:
        raise ValueError("Spectrogram exceeds 10 million bins. Reduce padding or duration.")
    coeff = np.empty((len(starts), bins), complex) if retain else None
    spectrum = analyze(replace(wave, samples=samples), replace(config, size=n),
                       starts=starts, coefficients=coeff)
    db = values(spectrum, "dB", 1.)
    return PassageWindows(spacing, n, starts, samples, spectrum, db, coeff)


def passage_capture(result, settings, *, retain=True):
    """Shared source for Window FFTs, its Bessel view and exported replay."""
    import harmonics
    estimate = result.estimates[harmonics.METHOD]
    spacing = settings.manual or (estimate.hz if estimate.valid else None)
    if not spacing:
        raise ValueError(f"{estimate.status}. Enter a manual spacing in Hz, or try a longer capture FFT.")
    config = replace(result.config.dsp, pad=settings.pad)
    data = passage_windows(result.wave, config, spacing, settings.periods, settings.subtract, retain=retain)
    data.settings = settings
    return data
