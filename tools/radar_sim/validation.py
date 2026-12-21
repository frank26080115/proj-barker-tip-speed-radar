"""Same numerical report for command-line, pytest and GUI use."""
from dataclasses import replace
from statistics import median
from time import perf_counter
import platform
import numpy as np

from config import Config, Physical, MPH
from simulation import lookup, simulate, interpolator
import scattering


def angular_check():
    p = Physical()
    theta = np.arange(10000) * (250 * MPH / .075 / 40000)
    mesh, _, _ = lookup(p, 1024)
    direct = scattering.field(p, mesh, theta)
    errors = []
    for size in (1024, 4096, 16384):
        _, angles, field = lookup(p, size)
        row = []
        for method in ("linear", "cubic"):
            sample = interpolator(angles, field, method)
            row.append(np.linalg.norm(sample(theta) - direct) / np.linalg.norm(direct))
        errors.append(row)
    e = np.array(errors)
    ok = bool(np.all(e[-1] < .003) and np.all(e[-1] < e[0]))
    return "Angular lookup vs direct", ok, (
        "Relative complex RMS error (linear / cubic) over 10,000 ADC samples: " +
        ", ".join(f"{n}: {a:.3%} / {b:.3%}" for n, (a,b) in zip((1024,4096,16384), errors)))


def checks():
    import validation_signal
    import validation_field
    physics = list(validation_field.checks())
    signal = list(validation_signal.checks())
    yield from physics[:8]
    yield angular_check()
    yield signal[0]
    yield from physics[8:]
    yield signal[1]


def report():
    results = list(checks())
    passed = sum(int(test[1]) for test in results)
    text = [f"{passed} / {len(results)} checks passed", ""]
    for i, (name, ok, detail) in enumerate(results, 1):
        text.extend([f"{i:02d}   {'PASS' if ok else 'FAIL'}   {name}", str(detail), ""])
    return passed == len(results) == 13, "\n".join(text)


def benchmark():
    """Wall clock. Rebuild the field each time except in the reuse case."""
    from sweeps import sweep
    print(platform.platform(), platform.processor(), platform.python_version())
    c = Config()
    lookup.cache_clear()
    print(f"First run (JIT or disk cache): {simulate(c).elapsed*1000:.1f} ms")
    for n in (1024, 4096, 16384):
        times = []
        for i in range(7):
            lookup.cache_clear()
            times.append(simulate(replace(c, angular=n)).elapsed)
        print(f"{n} angles median, fresh table: {median(times)*1000:.2f} ms")
    simulate(c)
    cached = [simulate(replace(c, speed=v * MPH)).elapsed for v in range(230, 260)]
    print(f"Speed changes, cached table median: {median(cached)*1000:.2f} ms")
    start = perf_counter()
    grid = sweep(c)
    print(f"101 rows: {perf_counter()-start:.3f} s")
    for row in grid.rows[::25]:
        print(row)
