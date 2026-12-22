"""Connect the existing physical simulator to the spectral edge experiments.

The forward comparison has access to the simulated target. Inverse estimation
runs on observed coefficients, separately from that comparison. See infer().
"""
from dataclasses import asdict, dataclass, replace
from pathlib import Path
import csv
import json
import platform
import subprocess

import numpy as np
import scipy
from scipy import signal

from config import Config, Physical, Receiver, DSP, Detection, MPH, C, TAU
import bessel_math as bm
import dsp
import edge_fit as ef
from observations import Observation, observe, EXTRACTIONS
from receiver import acquire
from simulation import Result, interpolator

SOURCES = ("ADC", "Analog IF", "Real mixer", "Complex field", "Analytical",
           "Analytical real", "Analytical ADC", "Closed form", "Sampled blade")


@dataclass(frozen=True)
class Options:
    source: str = "ADC"
    oracle: bool = False
    symmetry: int = 0
    extraction: str = EXTRACTIONS[0]
    angle_deg: float = 0.
    profile: bm.Profile = bm.Profile()
    fit: ef.FitSettings = ef.FitSettings()
    frame: int = 0
    passage: dsp.PassageSettings | None = None


@dataclass
class Analysis:
    result: Result
    options: Options
    beta: float
    fr: float
    projection: float
    edge_hz: float
    orders: np.ndarray
    series: dict
    spectra: dict
    observed: Observation
    fits: dict
    references: dict
    ratios: dict
    diagnostics: dict
    alternatives: list
    spectrum: dsp.Spectrum
    clipping: float

    def speed_mph(self, hz):
        return correct_speed(hz, self.result.config.physical.carrier, self.options.angle_deg)


def correct_speed(hz, carrier, angle_deg):
    projection = abs(np.cos(np.radians(angle_deg)))
    return hz * (C/(2*carrier*MPH*projection) if projection > 1e-6 else np.nan)


def _angular_reference(r, o, beta):
    """Use the same reference in angular FFTs and sampled observations."""
    radius, prof = r.mesh.radius, o.profile
    if o.source == "Closed form":
        return bm.waveform(r.angles, beta, radius, prof)
    if o.source != "Sampled blade":
        return None
    # Independent midpoint Riemann sum on a uniform radial blade. Decrease
    # physical mesh spacing to increase the number of radial samples.
    size = int(np.ceil(radius/r.config.physical.mesh))
    values = np.zeros_like(r.angles, complex)
    block_size = min(64, max(1, 262144 // len(r.angles)))
    for i in range(prof.count):
        q = beta*np.cos(r.angles+prof.angle+i*TAU/prof.count)
        for block in range(0, size, block_size):
            u = (np.arange(block, min(size, block+block_size))+.5)/size
            values += np.exp(1j*q[:,None]*u).sum(axis=1)/size
    factor = {"Total":1., "Dimensionless":beta, "Per meter":radius}[prof.normalization]
    return values * (np.exp(1j*prof.phase) * factor)


def _coefficients(r, o, orders, beta, detail, reference):
    """Compare angular tables and analytical coefficients with a common t=0."""
    config, radius = r.config, r.mesh.radius
    prof = o.profile
    n = -orders if r.omega < 0 else orders
    phase = np.exp(1j*n*config.initial)
    ans = {}
    if o.passage is None and (detail or o.source in ("Complex field", "Real mixer")):
        field = np.fft.fft(r.field, norm="forward")[n % len(r.field)] * phase
        ans["Complex field"] = field
        ans["Real mixer"] = bm.real_mix(field, field[::-1], config.receiver.phase)
    if detail or o.source.startswith("Analytical") or o.source in ("Closed form", "Sampled blade"):
        weighted = bm.coefficients(n, beta, radius, prof)*phase
        ans["Weighted"] = weighted
        ans["Analytical real"] = bm.real_mix(weighted, weighted[::-1], config.receiver.phase)
    if reference is not None:
        ans[o.source] = np.fft.fft(reference, norm="forward")[n % len(reference)]*phase
    if detail:
        ans["Point"] = bm.coefficients(n, beta, radius, replace(prof, kind="Point", points=()))*phase
        ans["Uniform"] = bm.coefficients(n, beta, radius, replace(prof, kind="Uniform", points=()))*phase
        airy = np.full(len(n), np.nan+0j)
        if beta > 1e-8:
            z = (abs(n)-beta)*np.cbrt(2/beta)
            mask = abs(z) <= 4
            scale = {"Total":1/beta, "Dimensionless":1., "Per meter":radius/beta}[prof.normalization]
            airy[mask] = (bm.airy_edge(z[mask])*scale*prof.count*(n[mask] % prof.count == 0)
                          * (1j)**(abs(n[mask])%4)*phase[mask]*np.exp(1j*(prof.phase+n[mask]*prof.angle)))
        ans["Airy"] = airy
    return ans


def _stages(r, o, beta, detail, reference):
    c, wave = r.config, r.wave
    spectra = {"ADC":r.spectrum}
    chosen = wave
    if detail or o.source == "Analog IF":
        analog = replace(wave, samples=wave.analog, clipping=0.)
        spectra["Analog IF"] = dsp.analyze(analog, c.dsp)
        if o.source == "Analog IF":
            chosen = analog
    if detail or o.source.startswith("Analytical") or o.source in ("Closed form", "Sampled blade"):
        # Interpolate the periodic table instead of re-integrating a weighted
        # blade at every oversampled filter warmup instant.
        field = reference if reference is not None else bm.waveform(r.angles, beta, r.mesh.radius, o.profile)
        interp = interpolator(r.angles, field, c.interpolation)
        def at(t):
            return interp(c.initial + r.omega*t + .5*c.acceleration*t*t)
        if detail or o.source == "Analytical ADC":
            ideal_adc = acquire(c.receiver, c.duration, at)
            spectra["Analytical ADC"] = dsp.analyze(ideal_adc, c.dsp)
            if o.source == "Analytical ADC":
                chosen = ideal_adc
        if o.source in ("Analytical", "Analytical real", "Closed form", "Sampled blade"):
            y = at(wave.time)
            if o.source == "Analytical real":
                y = (y*np.exp(1j*c.receiver.phase)).real
            chosen = replace(wave, samples=y, clipping=0.)
    if o.source in ("Complex field", "Real mixer"):
        y = wave.field
        if o.source == "Real mixer":
            y = (y*np.exp(1j*c.receiver.phase)).real
        chosen = replace(wave, samples=y, clipping=0.)
    if o.source not in spectra:
        spectra[o.source] = dsp.analyze(chosen, c.dsp)
    return chosen, spectra


def infer(obs, settings, auto, theoretical=None, *, detail=True, iq=True, response=None):
    """Blind side. A line comb may admit many shaft frequencies.

    Compare all admissible N on the same measurements. A small residual
    difference doesn't identify the blade count. An ambiguous N invalidates
    the constrained fits if it also changes their edge materially.
    """
    if obs.status != "VALID":
        return {name: ef.Fit(obs.status, obs.status) for name in ef.METHODS}, []
    fit_args = (obs.hz, obs.amplitude, obs.spacing)
    groups = range(1,7) if auto else [obs.symmetry]
    trials = {}
    for n in groups:
        fits = ef.fit_all(*fit_args, n, obs.noise, settings, theoretical)
        trials[n] = fits
    def score(n):
        fit = trials[n]["Bessel"]
        return (fit.status != "VALID", fit.rms if np.isfinite(fit.rms) else np.inf)
    best = min(trials, key=score)
    fits = trials[best]
    obs.symmetry = best
    obs.turns = obs.spacing/obs.bin_hz/best
    alt = []
    for n, trial in trials.items():
        fit = trial["Bessel"]
        alt.append(dict(symmetry=n, fr=obs.spacing/n, spacing=obs.spacing, hz=fit.hz,
                        beta=fit.beta, rms=fit.rms, confidence=fit.confidence, status=fit.status))
    if detail:
        from coherent import fit_coherent
        fits["Coherent"] = fit_coherent(obs.coeff, obs.spacing, best, iq=iq, response=response,
                                         noise=obs.noise, span=settings.span)
    if auto:
        for name in ("Bessel", "Airy", "Embedded"):
            f = fits[name]
            for n in trials:
                other = trials[n][name]
                if (other.status == f.status == "VALID" and other.rms <= 1.1*f.rms + 1e-8
                        and abs(other.hz-f.hz) > .01*f.hz):
                    f.status, f.reason = "HARMONIC_AMBIGUITY", "Comparable residuals predict different edges"
                    f.confidence = 0.
                    break
        # Coherent fitting inherited the symmetry selected by the magnitude
        # search. It hasn't independently resolved competing shaft rates.
        if (detail and fits["Bessel"].status == "HARMONIC_AMBIGUITY"
                and fits["Coherent"].status == "VALID"):
            f = fits["Coherent"]
            f.status, f.reason, f.confidence = "HARMONIC_AMBIGUITY", fits["Bessel"].reason, 0.
    return fits, alt


def analyze(result, options=Options(), *, detail=True, passage=None):
    r, o = result, options
    c, p, rec = r.config, r.config.physical, r.config.receiver
    if o.source not in SOURCES or o.symmetry not in range(7):
        raise ValueError("Invalid analysis source or symmetry")
    if o.source == "Sampled blade":
        # The midpoint convergence reference always integrates a uniform
        # blade. Save the effective source settings in reproducible exports.
        o = replace(o, profile=replace(o.profile, kind="Uniform", points=()))
    projection = abs(np.cos(p.elevation))
    beta = bm.beta_from(r.mesh.radius, p.wavelength, p.elevation)
    fr, edge = r.rotation, beta*r.rotation
    cutoff = min((c.angular-1)//2, max(96, int(1.5*beta+40), min(2048,int(r.nyquist/max(1., fr)))))
    orders = np.arange(-cutoff,cutoff+1)
    reference = _angular_reference(r, o, beta)
    series = _coefficients(r, o, orders, beta, detail, reference)
    settings = c.dsp
    if o.passage is not None:
        if o.source != "ADC" or o.oracle or o.extraction not in ("FFT bin", "Peak interpolation"):
            raise ValueError("Window FFTs ×2 requires FFT bins or peak interpolation on the measured grid.")
        if passage is None:
            passage = dsp.passage_capture(r, o.passage)
        if passage.settings != o.passage:
            raise ValueError("Window FFT settings changed")
        settings = replace(settings, size=passage.size, pad=o.passage.pad)
        wave, spectra = r.wave, {"ADC":passage.spectrum}
    else:
        wave, spectra = _stages(r, o, beta, detail, reference)
    s = spectra[o.source]
    if o.source.startswith("Analytical") or o.source in ("Closed form","Sampled blade"):
        symmetry = 1 if o.profile.kind == "Point" and o.profile.points else o.profile.count
    else:
        symmetry = round(r.spacing/fr) if fr else 1
    obs = observe(wave, s, settings, c.detection, o.frame, o.extraction, o.symmetry,
                  (fr, symmetry) if o.oracle else None, passage=passage)
    theoretical = None
    exact = o.oracle and o.source not in ("ADC","Analog IF","Analytical ADC") and fr > 0
    if exact:
        # Angular Fourier orders are independent of the speed trajectory.
        # For an accelerating target the Hz labels freeze the rate at t=0.
        key = "Weighted" if o.source == "Analytical" else o.source
        keep = (orders > 0) & (orders % symmetry == 0)
        obs.hz, obs.coeff = orders[keep]*fr, series[key][keep]
        obs.status = "VALID" if np.max(obs.amplitude, initial=0.) > 1e-13 else "UNOBSERVABLE_TARGET"
        obs.noise = 0.
        if key in ("Weighted","Closed form","Sampled blade") and o.profile.kind == "Uniform" and beta:
            theoretical = symmetry*{"Total":1/beta, "Dimensionless":1., "Per meter":r.mesh.radius/beta}[o.profile.normalization]
    response = None
    coherent = detail or o.passage is not None
    if coherent and rec.practical and o.source in ("ADC", "Analog IF", "Analytical ADC"):
        fs = rec.rate*rec.oversample
        response = np.ones_like(obs.hz, complex)
        for kind, cutoff_hz in (("highpass", rec.highpass), ("lowpass", rec.lowpass)):
            if cutoff_hz:
                sos = signal.butter(rec.order, cutoff_hz, kind, fs=fs, output="sos")
                response *= signal.sosfreqz(sos, obs.hz, fs=fs)[1]
    fits, alternatives = infer(obs, o.fit, not (o.oracle or o.symmetry), theoretical,
                               detail=coherent, iq=s.iq, response=response)
    if o.passage and "Coherent" not in fits:
        fits["Coherent"] = ef.Fit(obs.status,obs.status)
    refs = ef.references(obs.hz, obs.amplitude, o.fit, theoretical, fits)
    # Ground truth begins here. Never feed this interpolation, band edge,
    # actual alias flag or a speed-error metric back into an inverse fit.
    endpoint = np.interp(edge, obs.hz, obs.amplitude, left=np.nan, right=np.nan) if obs.hz.size else np.nan
    ratios = {k: endpoint/value if value > 1e-13 else np.nan for k,value in refs.items()}
    estimates = [f.hz for f in fits.values() if f.status == "VALID"]
    diag = dict(endpoint=endpoint, resolution=obs.bin_hz, phase=np.degrees(rec.phase),
                turns=fr/s.spacing, spacing_error=obs.spacing-symmetry*fr,
                clip=wave.clipping, noise=obs.noise, aliased=edge >= r.nyquist,
                status=obs.status, exact=exact, frozen_at_t0=bool(exact and c.acceleration),
                spacing_sigma_hz=obs.spacing_sigma,
                agreement_range_hz=np.ptp(estimates) if len(estimates)>1 else np.nan,
                nominal_transition_hz=fr*np.cbrt(beta/2), actual_path_limit_hz=r.tip_hz,
                filter_limited=bool(rec.practical and rec.lowpass and edge >= rec.lowpass),
                angular_warning=beta >= c.angular/16)
    if passage is not None:
        diag.update(window_number=o.frame+1, start_sample=int(passage.starts[o.frame]),
                    size_samples=passage.size, grid_hz=s.rate/(settings.size*settings.pad),
                    spacing_source="manual" if o.passage.manual else "measured")
    return Analysis(r, o, beta, fr, projection, edge, orders, series, spectra, obs, fits,
                    refs, ratios, diag, alternatives, s, wave.clipping)


def metadata():
    try:
        commit = subprocess.check_output(["git","rev-parse","HEAD"], cwd=Path(__file__).parent,
                                         stderr=subprocess.DEVNULL, text=True).strip()
    except (OSError, subprocess.SubprocessError):
        commit = None
    return dict(git=commit, python=platform.python_version(), numpy=np.__version__, scipy=scipy.__version__)


def configuration(config, options):
    return dict(config=asdict(config), options=asdict(options))


def restore(data):
    c, o = dict(data["config"]), dict(data["options"])
    if o.get("passage") is not None:
        o["passage"] = dsp.PassageSettings(**o["passage"])
    for k, cls in (("physical", Physical), ("receiver", Receiver), ("dsp", DSP), ("detection", Detection)):
        c[k] = cls(**c[k])
    profile = dict(o["profile"])
    for k in ("points", "regions"):
        profile[k] = tuple(map(tuple,profile[k]))
    fit = dict(o["fit"])
    for k in ("manual", "band"):
        fit[k] = tuple(fit[k])
    o.update(profile=bm.Profile(**profile), fit=ef.FitSettings(**fit))
    return Config(**c), Options(**o)


def write_csv(path, rows):
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)


def export_analysis(a, directory):
    root = Path(directory)
    root.mkdir(parents=True, exist_ok=True)
    data = configuration(a.result.config,a.options)
    data.update(metadata())
    (root/"config.json").write_text(json.dumps(data, indent=2), encoding="utf-8")
    series = {"order":a.orders, "frequency_Hz":a.orders*a.fr}
    for name, values in a.series.items():
        series[name+"_real"], series[name+"_imag"] = values.real, values.imag
    obs = a.observed
    measured = dict(hz=obs.hz, real=obs.coeff.real, imag=obs.coeff.imag, magnitude=obs.amplitude)
    rows, costs = [], []
    for name, f in a.fits.items():
        row = {k:v for k,v in vars(f).items() if np.isscalar(v)}
        rows.append(dict(method=name, speed_mph=a.speed_mph(f.hz),
                         projected_mph=a.result.speed_at(f.hz)/MPH, indices=f.indices.tolist(),
                         alternative_minima=f.alternatives, **row))
        costs.extend(dict(method=name,beta=b,cost=v) for b,v in zip(f.cost_beta,f.cost_values))
        if len(f.predicted) == len(obs.hz):
            measured[name] = f.predicted
    for name, columns in (("coefficients",series),("observed",measured)):
        np.savetxt(root/(name+".csv"), np.column_stack(list(columns.values())),
                   delimiter=",",header=",".join(columns),comments="")
    for name,s in a.spectra.items():
        np.savetxt(root/(name+".csv"), np.column_stack([s.hz,s.frames[a.options.frame]]),
                   delimiter=",", header="frequency_Hz,peak_amplitude",comments="")
    write_csv(root/"fits.csv",rows)
    write_csv(root/"cost.csv",costs)
    write_csv(root/"diagnostics.csv",[a.diagnostics])
    write_csv(root/"lattice.csv",obs.candidates)
    write_csv(root/"symmetry.csv",a.alternatives)
    write_csv(root/"normalization.csv",[dict(method=k,reference=v,ratio=a.ratios[k]) for k,v in a.references.items()])
