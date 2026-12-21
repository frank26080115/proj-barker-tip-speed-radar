"""Repeatable headless tooth sweep and data export. All rows use one voltage reference."""
from dataclasses import asdict, dataclass, replace
from pathlib import Path
import csv
import json

import numpy as np
import harmonics

from config import Config, MPH
from simulation import simulate


@dataclass
class Sweep:
    config: Config
    method: str
    mph: np.ndarray
    db: np.ndarray
    rows: list[dict]

    def save(self, path):
        """CSV includes one spectral column per bin. NPZ uses no pickled arrays."""
        path = Path(path)
        keys = list(self.rows[0])
        if path.suffix.lower() == ".csv":
            with path.open("w", encoding="utf-8", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(keys + [f"dbV_at_{x:.10g}_mph" for x in self.mph])
                for row, db in zip(self.rows, self.db):
                    writer.writerow(list(row.values()) + db.tolist())
        else:
            np.savez_compressed(path, mph=self.mph, dbV=self.db,
                                config=json.dumps(asdict(self.config)), method=self.method,
                                **{k: np.array([row[k] for row in self.rows]) for k in keys})


def sweep(config=Config(), step=1, method="Cluster edge", progress=None, cancelled=None):
    if step <= 0 or 100 % step:
        raise ValueError("Choose a positive sweep increment dividing 100 percent.")
    rows, spectra = [], []
    for percent in range(0, 101, step):
        if cancelled and cancelled():
            return None
        c = replace(config, physical=replace(config.physical, tooth=percent / 100))
        result = simulate(c)
        est = result.estimates[method]
        strongest = result.estimates["Strongest bin"].hz
        edge = result.estimates["Cluster edge"].hz
        speed = np.nan if est.hz is None else result.measured_speed(method) / MPH
        comb = result.estimates[harmonics.METHOD]
        truth = result.speed / MPH
        rows.append(dict(tooth_pct=percent, peak_V=np.abs(result.wave.samples).max(),
                         ac_rms_V=result.wave.rms, dominant_Hz=np.nan if strongest is None else strongest,
                         edge_Hz=np.nan if edge is None else edge, estimated_mph=speed,
                         true_mph=truth, error_mph=speed - truth, valid=est.valid, status=est.status,
                         spacing_Hz=np.nan if comb.hz is None else comb.hz,
                         comb_rpm=np.nan if comb.hz is None else comb.hz*60/c.detection.repeats,
                         comb_status=comb.status))
        spectra.append(20 * np.log10(np.maximum(result.spectrum.amplitude, 1e-15)))
        if progress:
            progress(percent)
    return Sweep(config, method, result.speed_at(result.spectrum.hz) / MPH,
                 np.stack(spectra), rows)
