"""Plot previously exported report CSVs. No simulator calls or sweep reruns.

Run with matplotlib installed. The optional arguments are the input report
directory and the output documentation directory, in that order.
"""
import argparse
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np


ROOT = Path(__file__).resolve().parent
INK = "#173247"
MUTED = "#4b6477"
GRID = "#dae4e9"
GOOD, LOW, HIGH, REJECT = "#007c6a", "#bb3f34", "#1463ac", "#758590"
METHODS = ("Crossing", "Bessel", "Embedded")
NAMES = {"Crossing": "One-third crossing", "Bessel": "Exact Bessel",
         "Embedded": "Embedded lookup", "Free Airy": "Free Airy"}


def rows(directory, name):
    with (directory / (name + ".csv")).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def measurements(directory, field, method):
    cases = {r["id"]: r for r in rows(directory, "cases")}
    fits = {r["id"]: r for r in rows(directory, "estimates") if r["method"] == method}
    if not cases or cases.keys() != fits.keys():
        raise ValueError(f"Incomplete {method} results in {directory}")
    points = []
    for key, case in cases.items():
        if not np.isclose(float(case["truth_mph"]), 250.):
            raise ValueError("The geometry and phase figures require a 250 MPH sweep")
        fit = fits[key]
        error = float(fit["error_mph"]) if fit["valid"] == "True" else np.nan
        points.append((float(case[field]), error))
    return np.asarray(sorted(points)).T


def decorate(ax):
    ax.set_axisbelow(True)
    ax.grid(axis="y", color=GRID, linewidth=.8)
    ax.spines[["top", "left", "right"]].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(length=0, pad=6, labelsize=9, colors=MUTED)


def error_plot(ax, x, errors, bottom, top, dots=13):
    """The rejection row is separate from the signed error scale."""
    decorate(ax)
    valid = np.isfinite(errors)
    ax.set_ylim(bottom, top)
    ax.axhspan(-3, 3, color="#ccebe3", zorder=1)
    ax.axhline(0., color="#4a8278", lw=.8)
    ax.plot(x, errors, color="#8ea5b1", lw=.85)
    for mask, color in ((errors < -3, LOW), (errors > 3, HIGH), (abs(errors) <= 3, GOOD)):
        ax.scatter(x[mask], errors[mask], color=color, s=dots, linewidths=0, zorder=3)
    # The lower strip has no magnitude. Invalid fits can still have a
    # numerical estimate, so always consult the exported validity flag.
    ax.axhspan(bottom, bottom+.105*(top-bottom), color="#f1f4f6", zorder=1)
    ax.scatter(x[~valid], np.full(np.count_nonzero(~valid), .052),
               transform=ax.get_xaxis_transform(), color=REJECT, marker="x",
               s=dots, lw=1.1, zorder=4)
    result = f"{valid.sum()} / {len(x)} accepted"
    if valid.any():
        result += f"     ·     MAE {np.mean(abs(errors[valid])):.1f} MPH"
    ax.set_title(result, loc="left", color=MUTED, size=10, pad=7)


def key(fig, y):
    items = [(GOOD, "Within ±3 MPH"), (HIGH, "Over by >3 MPH"),
             (LOW, "Under by >3 MPH"), (REJECT, "Rejected")]
    markers = [Line2D([], [], marker="x" if c == REJECT else "o",
                      color=c, lw=0, ms=6, label=label) for c, label in items]
    fig.legend(handles=markers, bbox_to_anchor=(.985, y), loc="center right",
               frameon=False, fontsize=10, labelcolor=INK, ncol=4,
               handlelength=1, columnspacing=1.2)


def physical(source, target):
    fig, axes = plt.subplots(3, 3, figsize=(14, 9.6), sharex=True)
    fig.subplots_adjust(left=.139, right=.976, bottom=.109, top=.798, hspace=.41, wspace=.125)
    fig.text(.023, .95, "How tooth geometry changes the measured speed",
             fontsize=22, weight="bold", color=INK)
    fig.text(.024, .908, "True speed 250 MPH    /    150 mm rotor    /    Two teeth",
             fontsize=11, color=MUTED)
    key(fig, .914)
    labels = [("Complex_field", "Complex field", "Known lattice"),
              ("Real_mixer", "Real mixer", "Known lattice"),
              ("geometry_adc", "30 kS/s ADC", "Blind lattice")]
    for r, (directory, source_name, lattice) in enumerate(labels):
        ax = axes[r, 0]
        y = (ax.get_position().y0 + ax.get_position().y1)/2
        fig.text(.019, y+.008, source_name, color=INK, fontsize=11, weight="bold")
        fig.text(.019, y-.016, lattice, color=MUTED, fontsize=10)
        for c, method in enumerate(METHODS):
            ax = axes[r, c]
            x, error = measurements(source/directory, "tooth_pct", method)
            error_plot(ax, x, error, -205, 95)
            if not r:
                fig.text(ax.get_position().x0, .855, NAMES[method], color=INK,
                         fontsize=14, weight="bold")
            ax.set(xlim=(-1, 101), xticks=np.arange(0, 101, 20),
                   yticks=[-150, -100, -50, 0, 50])
            ax.tick_params(labelleft=c == 0)
            if r == 2:
                ax.set_xlabel("Tooth fraction (%)", color=INK, labelpad=7)
    fig.text(.024, .037, "Vertical scale shows signed error in MPH. The grey strip marks rejections. "
             "Mean absolute error (MAE) uses accepted readings only.", fontsize=10, color=MUTED)
    fig.savefig(target/"bessel-physical.png", dpi=150)
    plt.close(fig)


def coverage(source, target):
    fig = plt.figure(figsize=(14, 8.6))
    top = fig.add_gridspec(1, 3, left=.071, right=.976, top=.775, bottom=.575, wspace=.12)
    bottom = fig.add_gridspec(1, 2, left=.071, right=.976, top=.376, bottom=.112, wspace=.18)
    fig.text(.025, .946, "Receiver phase and the risk of a false pass",
             fontsize=22, weight="bold", color=INK)
    fig.text(.026, .896, "250 MPH bar    /    30 kS/s real ADC    /    Blind lattice",
             color=MUTED, fontsize=11)
    key(fig, .902)
    for i, method in enumerate(METHODS):
        ax = fig.add_subplot(top[i])
        x, errors = measurements(source/"phase", "phase", method)
        error_plot(ax, x, errors, -64, 35, dots=18)
        fig.text(ax.get_position().x0, .84, NAMES[method], color=INK, weight="bold", fontsize=14)
        ax.set(xlim=(-3, 363), xticks=np.arange(0, 361, 60), yticks=[-50, -25, 0, 25])
        ax.set_xlabel("Mixer phase (degrees)", labelpad=6, color=INK)
        ax.tick_params(labelleft=i == 0)
        if not i:
            ax.set_ylabel("Error (MPH)", color=INK)
    fig.text(.026, .44, "132 attempts around the 250 MPH limit",
             color=INK, weight="bold", fontsize=15)
    observations = rows(source/"phase_safety", "coverage")
    styles = [("Crossing", "#1463ac", "D"), ("Bessel", "#007c6a", "o"),
              ("Free Airy", "#a75219", "^")]
    for i, metric in enumerate(("mae", "false_pass")):
        ax = fig.add_subplot(bottom[i])
        decorate(ax)
        for method, color, marker in styles:
            data = {}
            for row in observations:
                if row["method"] == method and int(row["accepted"]):
                    if int(row["attempted"]) != 132:
                        raise ValueError("Expected the 11-speed × 12-phase grid")
                    data[float(row["coverage"])*100] = float(row[metric])*(100 if i else 1)
            x, y = np.asarray(sorted(data.items())).T
            ax.plot(x, y, marker=marker, color=color, label=NAMES[method],
                    linewidth=1.7, markersize=7, markeredgecolor="white")
        ax.set(xlim=(0, 55), ylim=(0, 12 if i else 30))
        ax.set_xlabel("Accepted attempts (%)", color=INK, labelpad=6)
        ax.set_ylabel("False passes (% of attempts)" if i else "Accepted MAE (MPH)",
                      color=INK, labelpad=7)
        if not i:
            fig.legend(*ax.get_legend_handles_labels(), loc="center right",
                       bbox_to_anchor=(.985, .448), ncol=3, frameon=False,
                       labelcolor=INK, fontsize=11)
    fig.text(.026, .031, "Each point is a distinct nonempty set of accepted readings after a confidence cutoff. "
             "A false pass reports ≤250 MPH when the true speed exceeds 250 MPH.",
             fontsize=10, color=MUTED)
    fig.savefig(target/"bessel-coverage.png", dpi=150)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?", default=ROOT/"out"/"report")
    parser.add_argument("target", type=Path, nargs="?", default=ROOT/"docs")
    args = parser.parse_args()
    args.target.mkdir(exist_ok=True, parents=True)
    physical(args.source, args.target)
    coverage(args.source, args.target)


if __name__ == "__main__":
    main()
