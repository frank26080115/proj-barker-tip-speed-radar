"""Shared headless/Qt runner. Keep scalar scores and decimated waterfall
rows, not entire mesh/FFT histories, for large studies.
"""
from dataclasses import dataclass, replace, asdict
from pathlib import Path
import json
import time

import numpy as np
from scipy.signal import find_peaks

from config import MPH
import bessel_analysis as ba
import edge_fit as ef
import estimators
import simulation
from bessel_cases import Plan, Case, cases, axes

METHODS = (*ef.METHODS, "Log crossing", *estimators.METHODS, "Highest peak")
WINDOW_METHODS = (*ef.METHODS, "Coherent", *METHODS[len(ef.METHODS):])
VELOCITY = np.linspace(0,500,1001)


@dataclass
class Record:
    case: Case
    info: dict
    readings: dict
    waterfall: np.ndarray
    predictions: dict


def _materialize(case):
    if case.snr is None:
        return case
    # Calibrate noise in input field units, single channel per quadrature.
    # Gain, filtering, saturation and quantization occur AFTER this SNR.
    c = case.config
    clean = simulation.simulate(replace(c,receiver=replace(c.receiver,practical=False,gain=1.)))
    rms = clean.wave.rms / (np.sqrt(2) if c.receiver.iq else 1.)
    sigma = np.hypot(c.receiver.noise,rms*10**(-case.snr/20))
    return replace(case,config=replace(c,receiver=replace(c.receiver,noise=float(sigma))),snr=None)


def family(case):
    p = case.config.physical
    if p.tooth == 0:
        return "Disk"
    if p.teeth == 1:
        return "Half"
    if p.teeth >= 3:
        return "Cross" if p.teeth == 4 else f"{p.teeth} arms"
    return "Narrow" if p.width < .02 else "Wide" if p.width > .03 else "Standard"


def _reading(a, hz, status, confidence, reason="", **values):
    speed = a.speed_mph(hz)
    truth = a.result.speed/MPH
    err = speed-truth
    if status == "VALID" and not np.isfinite(speed):
        status = "LOW_CONFIDENCE"
    valid = status == "VALID"
    return dict(hz=hz,speed_mph=speed,error_mph=err,abs_mph=abs(err),
                relative_error=err/truth if truth else np.nan,valid=valid,
                status=status,reason=reason,confidence=confidence,failure=int(not valid),
                false_valid=int(valid and abs(err)>3),**values)


def _thresholds(a,ref,ratios,settings=None):
    obs = a.observed
    if obs.status != "VALID" or not np.isfinite(ref):
        return np.full(len(ratios),np.nan)
    values, flags = ef.thresholds(obs.hz,obs.amplitude,obs.noise,settings or a.options.fit,ref,ratios)
    return a.speed_mph(np.where(flags=="VALID",values,np.nan))


def measure(case, ratios, *, result=None, capture=None):
    original_snr = case.snr
    case = _materialize(case)
    c,o = case.config,case.options
    p = c.physical
    r = result if result is not None else simulation.simulate(c)
    a = ba.analyze(r,o,detail=False,passage=capture)
    o = a.options
    case = replace(case,options=o)
    s, ob = a.spectrum, a.observed
    # Limit periodogram energy and the legacy estimators to this FFT.
    # This also avoids squaring every frame again on every passage.
    if o.passage:
        s = replace(s, frames=s.frames[o.frame:o.frame+1],times=s.times[o.frame:o.frame+1])
    frame = s.amplitude
    band = abs(s.hz)>0
    power = s.power()[0]
    lo = power[band & (abs(s.hz)<=a.edge_hz)].sum()
    hi = power[abs(s.hz)>a.edge_hz].sum()
    # Integrate the finite-record AC periodogram using the window ENBW.
    # Timeseries energy = mean square times duration. Never mix DC into
    # the out-of-band denominator of a nearly stationary reflector.
    dt = 1/s.spacing
    factor = dt*(s.hz[1]-s.hz[0])/s.enbw
    peak = np.max(ob.amplitude,initial=0.)
    useful = ob.amplitude > max(3*ob.noise,peak*.001,1e-13)
    width = a.fr*np.cbrt(a.beta/2)
    ideal = o.source.startswith("Analytical") or o.source in ("Closed form", "Sampled blade")
    blades = o.profile.count if ideal else p.teeth
    if ideal:
        symmetry = 1 if o.profile.kind == "Point" and o.profile.points else blades
    else:
        symmetry = round(r.spacing/a.fr) if a.fr else 1
    info = dict(x=case.x,y=case.y,label=case.label,source=o.source,oracle=o.oracle,
                **{"Diameter mm":p.diameter*1000,"Teeth":p.teeth,"Carrier GHz":p.carrier/1e9,
                   "Family":family(case),"Surface seed":p.seed},
                tooth_pct=p.tooth*100, width_mm=p.width*1000,radius_m=r.mesh.radius,fr_hz=a.fr,
                rpm=60*a.fr,truth_mph=r.speed/MPH,projected_mph=r.speed*a.projection/MPH,
                theoretical_edge_hz=a.edge_hz,beta=a.beta,alignment=(a.beta/symmetry)%1,
                blade_pass_hz=blades*a.fr,measured_spacing_hz=ob.spacing,inferred_N=ob.symmetry,
                useful=int(useful.sum()),max_observed_hz=np.max(ob.hz[useful],initial=np.nan if not useful.any() else 0.),
                width_hz=width,width_mph=a.speed_mph(width),width_fraction=width/a.edge_hz if a.edge_hz else np.nan,
                band_status=("ALIASING_RISK" if a.diagnostics["aliased"] else
                             "FILTER_LIMITED" if a.diagnostics["filter_limited"] else "IN_BAND"),
                width_bins=width/s.spacing,width_lines=width/ob.spacing if ob.spacing else np.nan,
                lobe_hz=ob.lobe_hz,stability=ob.stability,input_snr_db=original_snr,window=c.dsp.window,
                sample_rate_hz=s.rate,extraction=o.extraction,roughness_mm=p.roughness*1000,profile=o.profile.kind,
                energy_total=(lo+hi)*factor,energy_low=lo*factor,energy_high=hi*factor,
                beyond=hi/(hi+lo) if lo+hi>1e-28 else np.nan, warnings=" | ".join(r.mesh.warnings),
                **a.diagnostics)
    info.update({"ratio_"+k:v for k,v in a.ratios.items()})
    info.update({"ref_"+k:v for k,v in a.references.items()})
    info["ratio"] = a.ratios[o.fit.norm]
    info["deviation"] = info["ratio"]-1/3
    # The individual best threshold is intentionally a truth-based
    # diagnostic. It is never used to estimate this configuration.
    predictions = {k:_thresholds(a,v,ratios) for k,v in a.references.items()}
    own = predictions[o.fit.norm]
    info["best_ratio"] = ratios[np.nanargmin(abs(own-info["truth_mph"]))] if np.isfinite(own).any() else np.nan
    reference = a.references[o.fit.norm]
    delta = _thresholds(a,reference,np.clip([o.fit.ratio-.01,o.fit.ratio+.01],.01,.99))
    info["threshold_sensitivity_mph"] = np.ptp(delta)
    center = np.argmin(abs(ratios-o.fit.ratio))
    spread = np.array([v[center] for v in predictions.values()])
    info["norm_sensitivity_mph"] = np.ptp(spread[np.isfinite(spread)]) if np.isfinite(spread).any() else np.nan
    measured = {}
    for name,f in a.fits.items():
        measured[name] = _reading(a,f.hz,f.status,f.confidence,f.reason,beta_fit=f.beta,beta_error=f.beta-a.beta,
                                  rms=f.rms,ambiguity=len(f.alternatives),lines=len(f.indices),snr_db=f.snr_db,
                                  sigma_hz=f.uncertainty_hz,fit_width_hz=f.width_hz,
                                  fit_width_mph=a.speed_mph(f.width_hz),fit_fraction=f.width_ratio,
                                  evaluations=f.evaluations)
    log_speed = _thresholds(a,reference,[o.fit.ratio],replace(o.fit,interpolation="dB"))[0]
    measured["Log crossing"] = _reading(a,log_speed/a.speed_mph(1.),
                                "VALID" if np.isfinite(log_speed) else "NO_CROSSING",float(np.isfinite(log_speed)))
    # Use the same source's finite spectrum for all conventional estimators.
    baseline = estimators.estimate(s,c.detection,a.clipping)
    for name,est in baseline.items():
        measured[name] = _reading(a,np.nan if est.hz is None else est.hz,
                                  "VALID" if est.valid else est.status,float(est.valid))
    pos = s.hz>=0
    f,mag = s.hz[pos],frame[pos]
    levels = np.interp(VELOCITY,a.speed_mph(f),mag,left=np.nan,right=np.nan)
    # Retain the sign for local-maximum detection, then fold the peak
    # frequencies. Do not accidentally discard approaching I/Q returns.
    peaks = find_peaks(frame,height=max(1e-12, np.median(frame)*10**(c.detection.snr_db/20)))[0]
    peak_hz = abs(s.hz[peaks])
    peak_hz = peak_hz[(peak_hz>=c.detection.min_hz)&(peak_hz<=(c.detection.max_hz or s.rate/2))]
    info["nearest_peak_mph_diagnostic"] = a.speed_mph(peak_hz[np.argmin(abs(peak_hz-a.edge_hz))]) if len(peak_hz) else np.nan
    status = ("ADC_CLIPPING" if a.clipping>c.detection.max_clip else
              "VALID" if len(peak_hz) else "INSUFFICIENT_SIGNAL")
    measured["Highest peak"] = _reading(a,peak_hz.max() if len(peak_hz) else np.nan,status,float(status=="VALID"))
    if o.source in ("ADC","Analog IF") and o.oracle and not c.receiver.practical and ob.hz.size:
        # Raw FFT/DFT/LS comparison against the Fourier series of the
        # underlying periodic numerical field, evaluated after estimation.
        n = np.arange(1,len(ob.hz)+1)*ob.symmetry
        n = -n if c.clockwise else n
        ft = np.fft.fft(r.field,norm="forward")
        ref = ft[n%len(ft)]*np.exp(1j*c.receiver.phase)
        if not c.receiver.iq:
            ref = (ref+np.conj(ft[-n%len(ft)]*np.exp(1j*c.receiver.phase)))/2
        exact = abs(ref)*c.receiver.gain
        info["amplitude_nrmse"] = np.linalg.norm(ob.amplitude-exact)/max(1e-15,np.linalg.norm(exact))
    return Record(case,info,measured,levels.astype("float32"),predictions)


def statistics(truth, speeds, limit=250.):
    """All pass/fail rates use ALL trials as denominator. Rejections stand alone."""
    truth,speeds = np.asarray(truth),np.asarray(speeds)
    good = np.isfinite(speeds)
    passed = speeds<=limit
    safe = truth<=limit+1e-10
    errors = (speeds-truth)[good]
    ab = abs(errors)
    def stat(fn):
        return float(fn(ab)) if len(ab) else np.nan
    return dict(attempted=len(truth),accepted=int(good.sum()),coverage=good.mean(),invalid=(~good).mean(),
                bias_mph=errors.mean() if len(ab) else np.nan,mae=stat(np.mean),median=stat(np.median),
                rmse=stat(lambda z:np.sqrt(np.mean(z*z))),p90=stat(lambda z:np.percentile(z,90)),
                p95=stat(lambda z:np.percentile(z,95)),p99=stat(lambda z:np.percentile(z,99)),maximum=stat(np.max),
                worst_under=min(0.,errors.min()) if len(ab) else np.nan,
                worst_over=max(0.,errors.max()) if len(ab) else np.nan,
                above3=stat(lambda z:(z>3).mean()),above5=stat(lambda z:(z>5).mean()),
                above10=stat(lambda z:(z>10).mean()),false_valid=(good & (abs(speeds-truth)>3)).mean(),
                dangerous=(good & (speeds<truth-3)).mean(),correct_pass=(good & passed & safe).mean(),
                correct_fail=(good & ~passed & ~safe).mean(),false_pass=(good & passed & ~safe).mean(),
                false_fail=(good & ~passed & safe).mean(),indeterminate=(~good).mean())


def _optimum(truth,matrix):
    # Avoid a spurious optimum with one lucky survivor. Require >=90%
    # of the maximum observed coverage, then minimize conditional MAE.
    valid = np.isfinite(matrix)
    counts = valid.sum(axis=0)
    cost = np.nansum(abs(matrix-truth[:,None]),axis=0)/np.maximum(counts,1)
    cost[(counts<.9*counts.max()) | (counts==0)] = np.inf
    return int(cost.argmin()) if np.isfinite(cost).any() else None


class Study:
    def __init__(self,plan):
        self.plan = plan
        self.records = []
        self.ratios = np.unique(np.r_[np.arange(1,100)/100,1/3])
        if plan.fine:
            self.ratios = np.unique(np.r_[np.arange(10,991)/1000,1/3])
        self.summary, self.thresholds, self.optima, self.distribution, self.coverage = [],[],[],[],[]
        self.grouped = []
        self.partial = True
        self.elapsed = 0.

    def finish(self,stop=lambda:False):
        records = self.records
        if not records:
            return
        truth = np.array([r.info["truth_mph"] for r in records])
        limit = self.plan.limit
        for name in WINDOW_METHODS if self.plan.preset=="passages" else METHODS:
            valid = [r.readings[name] for r in records]
            speeds = np.asarray([f["speed_mph"] if f["valid"] else np.nan for f in valid])
            self.summary.append(dict(method=name,**statistics(truth,speeds,limit)))
            if axes(self.plan)[1]:
                # In a Monte Carlo design the repeat axis is a realization,
                # not an independent population. Group by the swept SNR.
                axis = "x" if self.plan.preset=="noise" else "y"
                groups = np.array([r.info[axis] for r in records])
                for label in np.unique(groups):
                    mask = groups==label
                    self.grouped.append(dict(method=name,axis=axis,value=label,
                                        **statistics(truth[mask],speeds[mask],limit)))
            for cut in np.linspace(0,1,21):
                accepted = [f["confidence"]>=cut for f in valid]
                self.coverage.append(dict(method=name,cut=cut,**statistics(truth,np.where(accepted,speeds,np.nan),limit)))
        for key in ef.NORMS:
            if stop():
                self.partial = True
                return
            forward = np.asarray([r.info["ratio_"+key] for r in records])
            v = forward[np.isfinite(forward)]
            if len(v):
                self.distribution.append(dict(norm=key,n=len(v),mean=v.mean(),median=np.median(v),std=v.std(),
                    iqr=np.ptp(np.percentile(v,[25,75])),p05=np.percentile(v,5),p95=np.percentile(v,95)))
            matrix = np.stack([r.predictions[key] for r in records])
            if not np.isfinite(matrix).any():
                continue
            for i,ratio in enumerate(self.ratios):
                if i%32==0 and stop():
                    self.partial = True
                    return
                self.thresholds.append(dict(norm=key,ratio=ratio,**statistics(truth,matrix[:,i],limit)))
            for group in dict.fromkeys(("All","Family","Carrier GHz",self.plan.holdout)):
                labels = np.asarray([str(r.info[group]) if group!="All" else "*" for r in records])
                for label in np.unique(labels):
                    mask = labels==label
                    best = _optimum(truth[mask],matrix[mask])
                    if best is not None:
                        self.optima.append(dict(norm=key,group=group,label=label,set="Exploratory",
                            ratio=self.ratios[best],**statistics(truth[mask],matrix[mask,best],limit)))
                    if group==self.plan.holdout and not mask.all():
                        calibrated = _optimum(truth[~mask],matrix[~mask])
                        if calibrated is not None:
                            self.optima.append(dict(norm=key,group=group,label=label,set="Held out",
                                ratio=self.ratios[calibrated],**statistics(truth[mask],matrix[mask,calibrated],limit)))

    def save(self,directory):
        root = Path(directory)
        root.mkdir(parents=True,exist_ok=True)
        data = dict(plan=asdict(self.plan),axes=axes(self.plan),partial=self.partial,elapsed_s=self.elapsed,
                    **ba.metadata(),cases=[dict(**ba.configuration(r.case.config,r.case.options),
                    x=r.case.x,y=r.case.y,label=r.case.label) for r in self.records])
        (root/"study.json").write_text(json.dumps(data,indent=2,default=lambda v:v.item()),encoding="utf-8")
        for key in ("summary","thresholds","optima","distribution","coverage","grouped"):
            ba.write_csv(root/(key+".csv"),getattr(self,key))
        if not self.records:
            return
        ba.write_csv(root/"cases.csv",[dict(id=i,**r.info) for i,r in enumerate(self.records)])
        ba.write_csv(root/"estimates.csv",[dict(id=i,method=k,**v) for i,r in enumerate(self.records)
                                           for k,v in r.readings.items()])
        np.savetxt(root/"waterfall.csv",np.stack([r.waterfall for r in self.records]),delimiter=",",
                   header=",".join(f"{v:g}_mph" for v in VELOCITY),comments="",fmt="%.7g")
        # Long-format grid in cases/estimates preserves missing geometries.
        # Also export one rectangular numeric matrix per principal metric.
        if axes(self.plan)[1]:
            for key in ("ratio","beyond","error_mph","confidence","failure"):
                xs,ys,m = self.matrix(key,"Bessel")
                ba.write_csv(root/("grid_"+key+".csv"),[{"y":y,**dict(zip(map(str,xs),row))} for y,row in zip(ys,m)])

    def matrix(self,key,method):
        xs = list(dict.fromkeys(r.case.x for r in self.records))
        ys = list(dict.fromkeys(r.case.y for r in self.records))
        ix,iy = {x:i for i,x in enumerate(xs)},{y:i for i,y in enumerate(ys)}
        m = np.full((len(ys),len(xs)),np.nan)
        for r in self.records:
            if not r.readings:
                continue
            f = r.readings[method]
            if key in r.info:
                v = r.info[key]
            elif f["valid"] or key in ("failure","false_valid"):
                v = f.get(key,np.nan)
            else:
                v = np.nan
            m[iy[r.case.y],ix[r.case.x]] = v
        return xs,ys,m


def run(c,o,plan,progress=lambda i,n,t:None,stop=lambda:False,*,capture=None,result=None):
    study = Study(plan)
    start = time.monotonic()
    if plan.preset=="passages":
        if capture is None or result is None or capture.settings!=o.passage:
            raise ValueError("Select a Window FFTs ×2 capture first")
        work = [Case(c,replace(o,frame=i),i+1) for i in range(len(capture.starts))]
    else:
        work = list(cases(c,o,plan))
    for i,case in enumerate(work):
        if stop():
            break
        try:
            record = measure(case,study.ratios,result=result,capture=capture)
        except ValueError as exc:
            # Keep impossible cells explicit, outside statistical denominators.
            record = Record(case,dict(x=case.x,y=case.y,status="INFEASIBLE",reason=str(exc)),{},
                            np.full(len(VELOCITY),np.nan),{})
        study.records.append(record)
        progress(i+1,len(work),time.monotonic()-start)
    study.partial = len(study.records)<len(work)
    all_records = study.records
    study.records = [r for r in all_records if r.readings]
    for i,r in enumerate(study.records):
        if i and plan.preset=="ablation":
            for name,f in r.readings.items():
                f["delta_mph"] = f["error_mph"]-study.records[i-1].readings[name]["error_mph"]
    study.finish(stop)
    study.records = all_records
    study.elapsed = time.monotonic()-start
    return study
