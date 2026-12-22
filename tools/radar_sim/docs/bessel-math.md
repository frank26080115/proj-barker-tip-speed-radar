# Where the one-third crossing comes from

**A uniform radial blade gets close. A reflector at the tip can fool both the magnitude and phase fits.** At 250 MPH, using the exact mechanical spacing and the ideal interior level, the two-blade crossing gave 250.64 MPH. Giving the tip a point return as strong as the whole blade moved the median absolute error of the coherent fit to 19.31 MPH on real IF. All 63 accepted readings in that set of 64 trials were more than 3 MPH high.

These are synthetic measurements of idealized far-field targets. The phase trials use a known harmonic lattice to isolate the effect of scattering. No data in this note came from a physical HB100.

## Reproduce the checks

From the simulator directory with the project virtual environment active, run

~~~text
python -m pytest -q tests/test_bessel_math.py tests/test_coherent.py
python bessel_checks.py
python bessel_checks.py --plot
~~~

The second command prints the numerical checks and saves the full tables in `out/bessel-math/`. The last command also regenerates the figure with Matplotlib, an optional documentation dependency. The solver and its independent references live in [bessel_math.py](../bessel_math.py). The exploratory estimator lives in [coherent.py](../coherent.py).

## Frequency, phase and physical speed

Write $f_r=v_{\rm tip}/(2\pi R)$ for rotations per second, $\lambda=c/f_c$, $p=|\cos\alpha|$ and $\beta=4\pi Rp/\lambda$. Elevation $\alpha$ is zero when the radar looks along the rotor plane. A point at the tip produces a complex field proportional to $\exp(i\beta\cos\theta)$ with $\theta=2\pi f_rt+\theta_0$. Differentiating phase and dividing by $2\pi$ gives $-\beta f_r\sin\theta$ in Hz. Its largest magnitude is

$$f_{\max}=\beta f_r=\frac{2v_{\rm tip}p}{\lambda}.$$

A Fourier coefficient at order $n$ sits at $n f_r$ and has apparent signed velocity $n f_r\lambda/2$. These lines need no moving material at that apparent velocity. For instance, the ideal point in the example below has $|C_{35}|=0.06992$ even though $\beta=33.08815$. The last detectable line depends on gain, noise, receiver bandwidth and sampling.

### Points and symmetry

Substituting $t=i\exp(i\theta)$ into the [Jacobi–Anger generating function](https://dlmf.nist.gov/10.12.E1) gives the Fourier coefficient of a point with amplitude $A$, constant phase $\phi$ and initial angle $\theta_0$,

$$C_n=Ae^{i\phi}i^n J_n(\beta)e^{in\theta_0}.$$

Use $J_{-n}=(-1)^n J_n$ to keep both signs. A point at fractional radius $u$ uses $u\beta$. The coefficient of a collection of points is the complex sum. For $N$ identical, evenly spaced copies the multiplier is $\sum_{k=0}^{N-1}\exp(2\pi i nk/N)$. It equals $N$ at multiples of $N$ and zero elsewhere. Two points therefore cancel every odd line. A 4,096-angle FFT in the reference geometry gave a largest odd magnitude of $1.63\times10^{-16}$ or less at orders 1–39. The two-blade result was below $1.64\times10^{-17}$.

Breaking symmetry by changing one amplitude, radius, position or phase can restore the suppressed lines. Even for a symmetric rotor, measuring the $N f_r$ comb alone leaves the mechanical rate ambiguous if $N$ is unknown. The function `series` exposes signed orders, $J_n$, $B$, complex coefficients, amplitude, power, dB relative to one field unit, Hz and apparent m/s. `Profile.points` accepts one row per point with amplitude, radius fraction, angular perturbation and phase offset in radians.

### A thin radial blade

Let $u=r/R$, $q=\beta\cos\theta$ and $k=\beta/R$. Integrating the point field with constant radial weight gives the unit-total waveform

$$s(\theta)=\int_0^1 e^{iqu}\,du=e^{iq/2}\frac{\sin(q/2)}{q/2}.$$

The code uses `np.sinc(q/(2*pi))`, including the limit at zero. Integrating the Fourier coefficients instead gives

$$B(n,\beta)=\int_0^\beta J_n(x)\,dx,\qquad
 C_n=i^n\int_0^1 J_n(\beta u)\,du=i^n\frac{B(n,\beta)}{\beta}.$$

The selected normalization applies **per blade** before coherent addition. The phase and angle factors above still apply.

| Setting | Uniform radial coefficient | General radial integral multiplier |
|---|---|---|
| Total | $i^n B/\beta$ | Reciprocal of integrated absolute scattering strength |
| Per meter | $i^n B/k$ | $R$ in metres |
| Dimensionless | $i^n B$ | $\beta$ |

At $\beta=0$ a stationary field has only DC. Its unit-total uniform value is one, the per-metre value is $R$ and dimensionless $B$ vanishes. An isolated point uses its specified amplitude directly. No display peak enters these calculations.

Nonuniform profiles replace the uniform integrand by $w(u)J_n(\beta u)$. Smooth weights use Gauss–Jacobi quadrature with $\lceil\beta/2\rceil+32$ nodes. Constant regions use differences of $B$ at interval endpoints and shifted sinc functions for the time reference. The options are

| Profile | Relative scattering |
|---|---|
| Linear, Quadratic, Decreasing, Power | $u$, $u^2$, $1-u$, $u^p$ respectively |
| Hub, Tip | $0.1+(1-u)^8$ and $u^8$ |
| Outer | Unit weight from the selected inner fraction to one |
| Piecewise | Add the contributions of each specified lower fraction, upper fraction and strength |
| Blade + tip | Unit radial density plus a point at $u=1$ with the selected relative amplitude |
| Random | 64 equal radial cells with independent complex Gaussian coefficients, fixed to the rotor by seed |

Random cells share one realization across identical blades. Total normalization sums absolute contributions before coherent cancellation. For overlapping piecewise regions the denominator counts each region separately. Every model here sums fields before squaring. Summing powers would discard the cross terms.

## Validation and convergence

The fast path uses the [Bessel derivative recurrence](https://dlmf.nist.gov/10.6.E1), $2J'_m=J_{m-1}-J_{m+1}$. Telescoping the odd offsets gives

$$B(n,\beta)=2\sum_{j=0}^{\infty}J_{n+1+2j}(\beta),\qquad n\geq0.$$

The implementation recovers all required $J_m$ by Fourier transformation of an oversampled point field and removes $i^m$. It sums backwards separately for each parity. For $\beta<1$ it calls SciPy's `jv` directly to preserve tiny coefficients. The retained order extends to $\lceil\beta+14\sqrt[3]{\beta}+24\rceil$. Coefficients beyond the retained tail return zero. Near machine precision only absolute errors are meaningful. Results here validate the tested range through $\beta=1000$.

For an independent check, `reference_integral` uses adaptive `scipy.integrate.quad` directly on `scipy.special.jv` in intervals no longer than 32. The maximum absolute discrepancy over **all 1,000 diagonal integrals** was $1.74\times10^{-13}$ at $n=820$. The regression tolerance of $10^{-12}$ allows floating-point variation and oscillatory cancellation. Separate tests include negative orders, noninteger $\beta$, the oscillatory interior and the decaying tail.

The next table compares exact coefficients against a direct one-turn FFT of the point and unit-total sinc waveforms at $\beta=33.08815$, phase 0.55 and initial angle −0.87 radians. Entries are maximum complex absolute differences over orders −30 through 30.

| Samples per turn | Point | Uniform blade |
|---:|---:|---:|
| 64 | 0.10355 | 0.006504 |
| 80 | 9.50e−7 | 2.41e−8 |
| 128 | 1.72e−15 | 4.67e−16 |
| 256 | 1.67e−15 | 4.75e−16 |

At 64 angles the omitted sidebands wrap into the retained lines. The convergence test resolves that numerical aliasing. The physical point sidebands above $\beta$ remain at higher angular resolution.

## Why one third appears

For fixed nonnegative integer $n$, [DLMF 10.22.43](https://dlmf.nist.gov/10.22.E43) with $\mu=0$ gives $\int_0^\infty J_n(x)\,dx=1$. This is the ideal dimensionless interior **reference**. Individual interior harmonics oscillate around it. A display peak, a local median and that theoretical level can differ appreciably.

Near $x=n+a n^{1/3}$ the leading term of [DLMF 10.19.8](https://dlmf.nist.gov/10.19.E8) is $J_n(x)\sim(2/n)^{1/3}\operatorname{Ai}(-2^{1/3}a)$. Substitution into the integral changes the sign of the differential. The local edge approximation is therefore

$$B(n,\beta)\simeq\int_z^\infty\operatorname{Ai}(t)\,dt,\qquad
 z=\frac{n-\beta}{(\beta/2)^{1/3}}.$$

Replacing $n$ by $\beta$ in the width is a leading-order approximation near the transition. Increasing order through the edge decreases the amplitude since the derivative at zero is $-\operatorname{Ai}(0)$. At $n=\beta$ the integral is [one third](https://dlmf.nist.gov/9.10.E11). In power this is one ninth, or −9.5424 dB relative to the reference. The crossing estimator is a hypothesis for this project derived from the coherent uniform model.

| $n=\beta$ | Exact $B(n,n)$ | Shortfall relative to ⅓ |
|---:|---:|---:|
| 1 | 0.23480231 | 29.559% |
| 2 | 0.27232068 | 18.304% |
| 5 | 0.30200182 | 9.399% |
| 10 | 0.31429690 | 5.711% |
| 20 | 0.32164431 | 3.507% |
| 33 | 0.32507005 | 2.479% |
| 50 | 0.32711980 | 1.864% |
| 100 | 0.32945607 | 1.163% |
| 200 | 0.33090554 | 0.728% |
| 500 | 0.33202156 | 0.394% |
| 1,000 | 0.33250869 | 0.247% |

![Convergence, signed and absolute errors, and local Airy approximation at five carrier frequencies](bessel-math.png)

For a 150 mm diameter at zero elevation the width $w=(\beta/2)^{1/3}$ grows in harmonic orders while $w/\beta$ shrinks as $\beta^{-2/3}$. The last three columns give the maximum absolute difference between the integrated Airy approximation and $B$ over actual integer orders. The interior check covers $1\le n\le\beta/2$.

| GHz | $\beta$ | $w$ | $w/\beta$ | Within $w$ | Within $4w$ | Interior |
|---:|---:|---:|---:|---:|---:|---:|
| 10.525 | 33.088 | 2.548 | 7.701% | 0.00826 | 0.03143 | 0.16483 |
| 24.125 | 75.843 | 3.360 | 4.430% | 0.00466 | 0.01783 | 0.14936 |
| 60 | 188.626 | 4.552 | 2.413% | 0.00251 | 0.00940 | 0.11477 |
| 77 | 242.070 | 4.947 | 2.043% | 0.00214 | 0.00793 | 0.10255 |
| 122 | 383.540 | 5.767 | 1.504% | 0.00156 | 0.00572 | 0.08468 |

The approximation is useful locally. Even at 122 GHz applying it across the interior misses visible ripple. The desktop routine integrates a cubic spline of Ai backwards from 24 on a grid spaced by 0.002. A separate adaptive Ai quadrature checks sign and scale. For a 128-by-8 batch of trial modulation indices and orders on this machine, the exact integral averaged 5.50 ms with a cold coefficient cache, 0.48 ms warm, and the warm Airy spline took 0.033 ms. These timings exclude fitting and acquisition. They say nothing about ESP32 execution time.

## The 150 mm HB100 case

Using $c=299792458$ m/s and 10.525 GHz gives $\lambda=28.483844$ mm. At 250 MPH, $v=111.76$ m/s, $R=75$ mm, $f_r=237.162086$ Hz, 14,229.73 RPM, $f_{\max}=7847.25545$ Hz, $\beta=33.088153$ and the two-blade spacing is 474.324172 Hz. The geometry reference uses a 25 mm wide bar and 100% tooth fraction. The analytical calculation below gives each thin radial blade uniform scattering regardless of width.

| Order | Dimensionless $B$ per blade | Apparent MPH |
|---:|---:|---:|
| 28 | 1.25698024 | 211.56 |
| 30 | 0.91714270 | 226.67 |
| 32 | 0.50097288 | 241.78 |
| 34 | 0.21521770 | 256.89 |
| 36 | 0.07537716 | 272.00 |
| 38 | 0.02209648 | 287.11 |
| 40 | 0.00553036 | 302.22 |

All requested approximate values agree to their displayed precision. Notice three distinct comparisons. $B(33,33)=0.32507$, while $B(33,33.088153)=0.33751$. The two-blade cancellation removes order 33 entirely. Linear interpolation of orders 32 and 34 at the true edge gives 0.34550. Conversely, intersecting their line with ⅓ gives **250.6434 MPH**. Fractional harmonic alignment matters even with a perfect receiver.

## Real IF and the phase fit

For $y=\Re\{\exp(i\phi)s\}$, the coefficient is $Y_n=(e^{i\phi}C_n+e^{-i\phi}\overline{C_{-n}})/2$. For a uniform blade with zero scattering phase this multiplies the radial integral and rotation factor by $\cos(\phi+n\pi/2)$. Even orders follow cosine and odd orders follow sine up to sign. Two identical blades already suppress the odd family, so a quadrature null can suppress the entire AC return.

The direct 512-sample real FFT and coefficient folding differed by at most $4.62\times10^{-16}$ over orders −30 to 30 and 73 phases from 0° to 360°. A common path shift gives $\Delta\phi=-4\pi\Delta d/\lambda$. The `mixer-1.csv` and `mixer-2.csv` files include the corresponding displacement over one 14.242 mm cycle. This equivalence holds when the phase changes uniformly across scatterers with illumination and amplitude fixed.

The coherent estimator profiles out the unknown gain and searches over $\beta$ and initial rotation angle. A time shift enters as a phase ramp $e^{in\theta_0}$. For IQ the gain is complex. Real IF instead has two real gains on disjoint even and odd orders. For an even number of symmetric blades the propagation phase cannot be separated from amplitude, so the returned phase is undefined. A calibrated analog transfer can multiply the template at each harmonic before the residual is formed.

I used the same eight-line fit region, known two-blade lattice and ordinary least squares for both fits. Each row has 64 independent draws with uniform random starting angle and scattering phase, plus circular complex Gaussian noise at 2% RMS of the nominal uniform two-blade interior level. The noise is injected in coefficient space. Random profiles also change their 64 cell weights on each draw. The receiver label IF means positive-frequency coefficients of a real waveform. The script restarts RNG seed 5678 per row for paired comparisons.

| Profile | Receiver | Magnitude accepted | Median absolute MPH | High / low | Coherent accepted | Median absolute MPH | High / low |
|---|---|---:|---:|---:|---:|---:|---:|
| Uniform | IQ | 64 | 0.30 | 0 / 0 | 64 | 0.30 | 0 / 0 |
| Uniform | IF | 58 | 0.42 | 0 / 0 | 58 | 0.41 | 0 / 0 |
| Linear | IQ | 64 | 2.21 | 0 / 0 | 64 | 2.20 | 0 / 0 |
| Linear | IF | 61 | 2.16 | 2 / 0 | 61 | 2.13 | 2 / 0 |
| Blade + tip | IQ | 64 | 19.34 | 64 / 0 | 64 | 19.34 | 64 / 0 |
| Blade + tip | IF | 63 | 19.33 | 63 / 0 | 63 | 19.31 | 63 / 0 |
| Random | IQ | 51 | 14.02 | 28 / 19 | 33 | 13.83 | 15 / 15 |
| Random | IF | 27 | 10.39 | 14 / 11 | 18 | 9.89 | 11 / 6 |

High and low count accepted errors greater than +3 MPH and below −3 MPH respectively. Medians exclude rejected attempts. Phase information rejected more random-scattering cases, with considerable error among the survivors. It did little to distinguish a strong tip from the uniform template. A maximum tracker would retain these large false highs. Useful next checks are physical captures of the same rotor with and without a known reflector, and controlled changes in range while holding speed fixed.
