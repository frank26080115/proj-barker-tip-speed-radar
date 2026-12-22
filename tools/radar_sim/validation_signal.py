"""Receiver/DSP checks shared by the desktop validation report and pytest."""

from dataclasses import fields
from inspect import signature

import numpy as np

from config import Detection, DSP, Receiver
import dsp
import estimators
import receiver


def checks():
    # Bin-centered tone far from DC/Nyquist. A real peak of 0.25 V on a
    # 1 V p-p ADC is -6.0206 dBFS. Check the PSD integral independently.
    r = Receiver(gain=1)
    peak = 0.25
    tone = 5000.0
    wave = receiver.acquire(r, 0.25, lambda t: peak * np.exp(2j * np.pi * tone * t))
    errors = []
    for window in dsp.WINDOWS:
        s = dsp.analyze(wave, DSP(window=window))
        k = np.argmax(s.amplitude)
        dbfs = dsp.values(s, "dBFS", r.full_scale)[0, k]
        power = dsp.values(s, "PSD", r.full_scale)[0].sum() * s.spacing
        expected, energy = peak, peak**2/2
        if window == "kaiser":
            # Unlike the finite cosine series windows, Kaiser has a small
            # nonzero image at 2*f even for a bin-centered real sinusoid.
            # Check against a direct sum and independent NumPy weights.
            n = DSP().size
            w = np.kaiser(n+1, DSP().kaiser_beta)[:-1]
            y = w*wave.samples[:n]
            expected = 2*abs(np.dot(y,np.exp(-2j*np.pi*tone*wave.time[:n])))/w.sum()
            energy = np.dot(y,y)/np.dot(w,w)
        errors.append([abs(s.hz[k] - tone), abs(s.amplitude[k] - expected),
                       abs(wave.rms - peak / np.sqrt(2)), abs(dbfs - 20 * np.log10(expected/.5)),
                       abs(power - energy)])
    maxima = np.max(errors, axis=0)
    detail = (f"{len(errors)} windows, max errors: {maxima[0]:.2g} Hz, "
              f"{maxima[1]:.2g} V peak, {maxima[2]:.2g} V RMS, "
              f"{maxima[3]:.2g} dBFS, {maxima[4]:.2g} V^2 integrated PSD")
    yield "FFT normalization", bool(np.all(maxima < 1e-9)), detail

    # The estimator must work on a bare numerical spectrum, even when no
    # physical model exists. Check its entire public argument surface.
    clean = dsp.Spectrum(s.hz, s.times, s.frames, s.enbw, s.rate, s.spacing, s.iq)
    measured = estimators.estimate(clean, Detection(), 0.)
    names = tuple(signature(estimators.estimate).parameters)
    schema = tuple(field.name for field in fields(dsp.Spectrum))
    permitted = (names == ("spectrum", "detection", "clipping") and
                 schema == ("hz", "times", "frames", "enbw", "rate", "spacing", "iq"))
    ok = permitted and measured["Strongest bin"].hz == tone
    yield "Ground-truth independence", ok, (
        f"Inputs: {', '.join(names)}. Measured {measured['Strongest bin'].hz} Hz "
        "from a synthetic tone without any target or geometry."
    )
