"""Reproduce the ideal alignment figure, CSV and desktop timing table.

Run from tools/radar_sim with the simulator's Python environment. No GUI
or external plotting packages are needed.
"""
import csv
from pathlib import Path
from statistics import median
from time import perf_counter_ns

import numpy as np

import edge_fit as ef
from bessel_math import integrated
from config import C, MPH


ROOT = Path(__file__).resolve().parent
TIP_MPH = 250.
EDGE_HZ = 2*TIP_MPH*MPH*10.525e9/C
SETTINGS = ef.FitSettings()
ORACLE = "Known scale"
NAMES = (*ef.METHODS, ORACLE)


def observations(beta, symmetry):
    n = np.arange(symmetry, 97, symmetry)
    fr = EDGE_HZ/beta
    return n, fr, abs(integrated(n, beta))


def alignment(path):
    # Integer ticks avoid 0.9999999999 alignments at the surviving orders.
    rows = []
    for symmetry in range(1, 5):
        for tick in range(400, 1201):
            beta = tick/20.
            fraction = (tick % (20*symmetry))/(20*symmetry)
            n, fr, a = observations(beta, symmetry)
            f = fr*n
            fits = ef.fit_all(f, a, fr*symmetry, symmetry, 0., SETTINGS)
            crossing, status = ef.thresholds(f, a, 0., SETTINGS, 1., [1/3])
            fits[ORACLE] = ef.Fit(status[0], beta=crossing[0]/fr)
            for name, result in fits.items():
                error = result.beta-beta
                rows.append((symmetry, beta, fraction, name, result.beta, error,
                             TIP_MPH*error/beta, result.status))
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(("symmetry", "beta", "alignment", "method", "estimated_beta",
                         "error_beta", "error_mph", "status"))
        writer.writerows(rows)
    return rows


def describe(rows):
    # First Fourier component of signed beta error vs fractional alignment.
    # Complete intervals only, so four values of N receive equal weighting.
    print(" N   method      valid   mean abs MPH   worst abs MPH   1/repeat beta amplitude")
    for symmetry in range(1, 5):
        for name in NAMES:
            data = [(b, f, e, mph) for n, b, f, m, _, e, mph, status in rows
                    if m == name and n == symmetry and status == "VALID"]
            if not data:
                print(symmetry, name, "no valid estimates")
                continue
            beta, fraction, error, mph = np.array(data).T
            full = (beta >= np.ceil(20/symmetry)*symmetry) & (beta < 60)
            a = 2*abs(np.mean((error[full]-error[full].mean())*
                              np.exp(2j*np.pi*fraction[full])))
            print(f"{symmetry:2} {name:12} {len(data):4} {abs(mph).mean():14.5g} "
                  f"{abs(mph).max():15.5g} {a:19.5g}")


def figure(rows, path):
    """Six panels, distinct scales so sub-order residuals remain legible."""
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1060" height="980" '
           'viewBox="0 0 1060 980">',
           '<rect width="1060" height="980" fill="#fff"/>',
           '<g font-family="Arial, sans-serif" fill="#263546" font-size="14">']
    colors = ["#087e8b", "#d35916", "#4765b4", "#8e3680"]

    def text(x, y, label, size=14, anchor="start", color="#263546"):
        svg.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" '
                   f'font-size="{size}" fill="{color}">{label}</text>')

    text(20, 32, "Uniform blades · β from 20 to 60 · 250 MPH", 23)
    for i, color in enumerate(colors):
        text(665+94*i, 32, f"● N = {i+1}", 16, color=color)
    specs = [
        ("Crossing", "Median crossing · estimated β", False, True),
        ("Crossing", "Median crossing · error in β", False, False),
        ("Crossing", "Median crossing · error in β", True, False),
        (ORACLE, "Known-scale crossing · error in β", True, False),
        ("Airy", "Constrained Airy · error in β", True, False),
        ("Bessel", "Exact Bessel · error in β", True, False),
    ]
    for panel, (method, title, by_fraction, estimated) in enumerate(specs):
        values = np.array([(n, frac if by_fraction else b, e if estimated else err)
                           for n, b, frac, m, e, err, _, status in rows
                           if m == method and status == "VALID"])
        x0, y0 = 90+525*(panel % 2), 98+305*(panel//2)
        text(x0, y0-13, title, 18)
        w, h = 420, 202
        xmin, xmax = (0., 1.) if by_fraction else (20., 60.)
        limit = float(np.max(abs(values[:, 2])))
        ymin, ymax = (19., 61.) if estimated else (-limit*1.03, limit*1.03)
        for t in np.linspace(0, 1, 5):
            x, y = x0+t*w, y0+h*(1-t)
            svg.append(f'<path d="M{x:g} {y0}v{h}M{x0} {y:g}h{w}" '
                       'stroke="#dbe2ea" fill="none"/>')
            text(x, y0+h+20, f"{xmin+(xmax-xmin)*t:g}", anchor="middle")
            text(x0-8, y+4, f"{ymin+(ymax-ymin)*t:.2g}", anchor="end")
        text(x0+w/2, y0+h+42, "Fractional part of β/N" if by_fraction else "True β",
             anchor="middle")
        for n, color in enumerate(colors, 1):
            samples = values[values[:, 0] == n]
            x = x0+w*(samples[:, 1]-xmin)/(xmax-xmin)
            y = y0+h*(ymax-samples[:, 2])/(ymax-ymin)
            # Keep individual observations visible in the folded plots.
            if by_fraction:
                commands = "".join(f"M{i:.1f} {j:.1f}h.1" for i, j in zip(x, y))
            else:
                commands = "M"+" ".join(f"{i:.1f},{j:.1f}" for i, j in zip(x, y))
            width = 3 if by_fraction else 1.5
            svg.append(f'<path d="{commands}" stroke="{color}" fill="none" '
                       f'stroke-opacity=".61" stroke-width="{width}" stroke-linecap="round"/>')
    svg.append("</g></svg>")
    path.write_text("\n".join(svg), encoding="utf-8")


def timing():
    """Warm, same input repeated. Include diagnostic work, exclude observation generation."""
    n, fr, y = observations(33.09, 2)
    f = fr*n
    fits = ef.fit_all(f, y, fr*2, 2, 0., SETTINGS)
    idx = fits["Bessel"].indices

    def run(name):
        if name == "All":
            return ef.fit_all(f, y, fr*2, 2, 0., SETTINGS)
        if name == "Crossing":
            ref = ef.references(f, y, SETTINGS, None, fits)["Median"]
            return ef._crossings(f, y, 0., SETTINGS, ref, np.array([1/3]), ef.Fit("VALID"))
        return ef._fit(name, f, y, n, fr, idx, 0., SETTINGS)

    print("Warm desktop median, 101 passes, microseconds and evaluated candidate shapes")
    for name in (*ef.METHODS, "All"):
        run(name)
        ticks = []
        for _ in range(101):
            t = perf_counter_ns()
            run(name)
            ticks.append((perf_counter_ns()-t)/1000)
        print(f"{name:12} {median(ticks):8.1f} us  {fits[name].evaluations if name in fits else '-'}")


if __name__ == "__main__":
    (ROOT/"out").mkdir(exist_ok=True)
    (ROOT/"docs").mkdir(exist_ok=True)
    timing()
    rows = alignment(ROOT/"out"/"edge-alignment.csv")
    describe(rows)
    figure(rows, ROOT/"docs"/"bessel-alignment.svg")
