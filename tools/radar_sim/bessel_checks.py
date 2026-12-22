"""Regenerate the numerical tables and figure in docs/bessel-math.md."""
import argparse
import csv
from pathlib import Path
from timeit import timeit

import numpy as np

import bessel_math as bm
from coherent import fit_coherent
from config import C, MPH, TAU
from edge_fit import FitSettings, fit_all


R = .075
SPEED = 250 * MPH
WAVELENGTH = C / bm.CARRIERS[0]
BETA = bm.beta_from(R, WAVELENGTH)
FR = SPEED / (TAU * R)


def _csv(path, rows):
    with path.open('w', encoding='utf-8', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def reference(out):
    print('m/s, wavelength mm, shaft Hz, RPM, Doppler Hz, beta, two-blade Hz')
    print(SPEED, 1000 * WAVELENGTH, FR, 60 * FR, BETA * FR, BETA, 2 * FR)
    print('Order, B, apparent mph')
    for n in range(28, 41, 2):
        print(n, bm.integrated(n, BETA), n * FR * WAVELENGTH / (2 * MPH))
    n = np.arange(-30, 31)
    print('Max coefficient errors across orders -30..30')
    for kind in ('Point', 'Uniform'):
        p = bm.Profile(kind, phase=.55, angle=-.87)
        c = bm.coefficients(n, BETA, R, p)
        print(kind, [float(max(abs(c-bm.fft_reference(n, BETA, R, p, m)))) for m in (64, 80, 128, 256)])
    print('Real folding max error by direct FFT at 73 different phases')
    for count in (1, 2):
        p = bm.Profile(count=count, angle=.36)
        c = bm.coefficients(n, BETA, R, p)
        rows = []
        for phase in np.linspace(0., TAU, 73):
            y = bm.real_mix(c, c[::-1], phase)
            k = bm.fft_reference(n, BETA, R, p, 512, phase)
            rows.append(dict(phase_deg=np.rad2deg(phase), distance_mm=-WAVELENGTH*1000*phase/(2*TAU),
                             even_30=abs(y[-1]), odd_29=abs(y[-2]), max_error=max(abs(y-k))))
        _csv(out / f'mixer-{count}.csv', rows)
        print(count, max(row['max_error'] for row in rows))


def asymptotics(out):
    t = bm.thirds()
    errors = []
    for n, b in zip(t['n'], t['b']):
        q = bm.reference_integral(n, float(n))
        errors.append(dict(n=n, B=b, quadrature=q, delta=b-q, signed=b-1/3, absolute=abs(b-1/3),
                           relative=3*abs(b-1/3)))
    print('Worst B(n,n) disagreement', max(errors, key=lambda row: abs(row['delta'])))
    for n in (1, 2, 5, 10, 20, 33, 50, 100, 200, 500, 1000):
        print(n, t['b'][n-1], t['relative'][n-1])
    _csv(out / 'thirds.csv', errors)
    comparisons = []
    print('GHz, beta, width, fractional width, max |error| at |z|<=1, <=4, interior')
    for fc in bm.CARRIERS:
        beta = bm.beta_from(R, C/fc)
        a = bm.airy_comparison(beta)
        w = np.cbrt(beta/2)
        inside = np.arange(1, int(beta/2)+1)
        interior = abs(bm.airy_edge((inside-beta)/w) - bm.integrated(inside, beta))
        print(fc/1e9, beta, w, w/beta, max(abs(a['signed'][abs(a['z']) <= 1])),
              max(abs(a['signed'])), interior.max())
        comparisons.extend(dict(carrier_Hz=fc, beta=beta, **{k: v[i] for k, v in a.items()})
                           for i in range(len(a['n'])))
    _csv(out / 'airy.csv', comparisons)
    return t


def benchmark():
    # Vary beta on cold runs. Supply identical order sets to all methods.
    n = np.arange(24, 40, 2)
    trials = np.linspace(30, 35, 128)[:, None]
    z = (n - trials) * np.cbrt(2/trials)
    bm.airy_edge(0.)

    def cold():
        bm._integrals.cache_clear()
        bm.integrated(n, trials)

    print('Mean ms for 128 x 8, cold/warm integral and warm Airy')
    print(1000*timeit(cold, number=12)/12,
          1000*timeit(lambda: bm.integrated(n, trials), number=50)/50,
          1000*timeit(lambda: bm.airy_edge(z), number=50)/50)


def phase_trials(out):
    """Same noisy phasors, same lattice hypothesis and same eight-line band."""
    rows = []
    symmetry = 2
    n = np.arange(symmetry, 81, symmetry)
    noise = .02 * symmetry / BETA
    print('Test, receiver, method, accepted / 64, median |error| mph, high >3, low >3')
    for kind in ('Uniform', 'Linear', 'Blade + tip', 'Random'):
        for iq in (True, False):
            rng = np.random.default_rng(5678)
            errors = {'Bessel': [], 'Coherent': []}
            for i in range(64):
                p = bm.Profile(kind, symmetry, phase=rng.uniform(0, TAU),
                               angle=rng.uniform(0, TAU), seed=i)
                y = bm.coefficients(n, BETA, R, p)
                if not iq:
                    y = bm.real_mix(y, bm.coefficients(-n, BETA, R, p))
                y += noise * (rng.normal(size=n.size)+1j*rng.normal(size=n.size)) / np.sqrt(2)
                settings = FitSettings(loss='OLS', observation='Amplitude' if iq else 'Real mixer')
                fits = fit_all(n*FR, abs(y), symmetry*FR, symmetry, noise, settings)
                fits['Coherent'] = fit_coherent(y, symmetry*FR, symmetry, noise=noise, iq=iq)
                for method in errors:
                    fit = fits[method]
                    err = (fit.hz*WAVELENGTH/2 - SPEED)/MPH
                    if fit.status == 'VALID':
                        errors[method].append(err)
                    rows.append(dict(profile=kind, iq=iq, draw=i, angle=p.angle, phase=p.phase,
                                     method=method, status=fit.status, error_mph=err, rms=fit.rms))
            for method, err in errors.items():
                e = np.array(err)
                print(kind, 'IQ' if iq else 'IF', method, len(e), np.median(abs(e)) if len(e) else '-',
                      sum(e > 3), sum(e < -3))
    _csv(out / 'phase-fit.csv', rows)


def plot(t):
    # Optional documentation dependency. The simulator uses pyqtgraph.
    import matplotlib
    matplotlib.use('Agg')
    from matplotlib import pyplot as plt

    fig, axes = plt.subplots(2, 3, figsize=(14, 7.6), layout='constrained')
    fig.suptitle('The one-third limit and the shape of the spectral edge', fontsize=17, weight='bold')
    n = t['n']
    for ax, (key, label) in zip(axes.flat, [('b', 'Integrated amplitude  B(n,n)'),
                                           ('signed', 'Signed error  B(n,n) − ⅓'),
                                           ('absolute', 'Absolute error  |B(n,n) − ⅓|'),
                                           ('relative', 'Relative error  (%)')]):
        ax.plot(n, t[key] * (100 if key == 'relative' else 1), color='#16647b', lw=2)
        ax.set_xscale('log')
        if key == 'b':
            ax.axhline(1/3, ls='--', color='#ce5310', label='⅓')
            ax.legend(loc='lower right')
        if key in ('absolute', 'relative'):
            ax.set_yscale('log')
        ax.set(xlabel='Harmonic order  n = β', ylabel=label)
    ax = axes[1, 1]
    a = bm.airy_comparison(BETA)
    z = np.linspace(-4, 4, 401)
    ax.plot(z, bm.airy_edge(z), color='#16647b', lw=2, label='Integrated Airy')
    ax.scatter(a['z'], a['b'], s=22, color='#ce5310', label='Exact, 10.525 GHz')
    ax.axhline(1/3, ls='--', color='#7a899b')
    ax.legend()
    ax.set(xlabel='Scaled offset  z', ylabel='Amplitude, 150 mm diameter')
    ax = axes[1, 2]
    for fc, color in zip(bm.CARRIERS, ('#ce5310', '#a83e6d', '#765897', '#16647b', '#478528')):
        a = bm.airy_comparison(bm.beta_from(R, C/fc))
        ax.plot(a['z'], a['signed'], color=color, marker='.', label=f'{fc/1e9:g} GHz')
    ax.legend(fontsize=8, loc='lower right')
    ax.set(xlabel='Scaled offset  z', ylabel='Integrated Airy − exact B')
    for ax in axes.flat:
        ax.grid(True, alpha=.28)
        ax.spines[['right', 'top']].set_visible(False)
        ax.tick_params(labelsize=9)
    dest = Path(__file__).resolve().parent / 'docs'
    dest.mkdir(exist_ok=True)
    fig.savefig(dest / 'bessel-math.png', dpi=150)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plot', action='store_true', help='regenerate the documentation PNG using matplotlib')
    args = parser.parse_args()
    folder = Path(__file__).resolve().parent / 'out' / 'bessel-math'
    folder.mkdir(exist_ok=True, parents=True)
    reference(folder)
    table = asymptotics(folder)
    benchmark()
    phase_trials(folder)
    if args.plot:
        plot(table)
