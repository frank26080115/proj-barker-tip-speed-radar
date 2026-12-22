# Can the spectral tail tell us tip speed?

**For the ideal blade, yes. For an unknown weapon with the simulated HB100, I would decline to make the pass/fail call.** On 101 tooth fractions at 250 MPH the blind Bessel estimator accepted 71, of which 29 landed within ±3 MPH. It accepted 32 that were more than 3 MPH high and 10 that were more than 3 MPH low. A maximum tracker would hang on to those high readings.

One encouraging result is that the same fit measured one particular bar at one receiver phase to within 0.69 MPH across eleven operating speeds. Changing only the mixer phase can break that result. That's a particularly easy thing to do by moving a handheld instrument.

All measurements below are simulations. The theory, numerical checks and engineering recommendations are separate. No hardware accuracy or safety certification follows from these numbers.

## Reproducing the investigation

From `tools/radar_sim` after setup, run

~~~bat
run.bat bessel-validate
run.bat bessel-sweep --preset report --output out/report
.\.venv\Scripts\python.exe bessel_checks.py
.\.venv\Scripts\python.exe edge_benchmark.py
.\.venv\Scripts\python.exe bessel_figures.py
~~~

The last command regenerates the physical figures with optional Matplotlib. The report suite ran 33 studies, 1,967 cells in total. Nine cells were impossible geometry combinations. They remain marked in the files and outside the performance statistics. The separate alignment study ran another 3,204 ideal cases. The [workbench guide](bessel-ui.md) and [sweep protocol](bessel-sweeps.md) cover controls, exports, replay, assumptions and seeds.

## What the math predicts

For radius R, wavelength λ and down angle α, let β = 4πR |cos α| / λ and let the shaft turn at fᵣ Hz. The largest far-field instantaneous Doppler magnitude is β fᵣ. A point has baseband phase β cos θ. Expanding its complex exponential gives Fourier amplitudes proportional to Jₙ(β). A uniform radial blade is the coherent sum of points from the hub to the tip. Changing integration variable to x = βr/R gives

$$B(n,\beta)=\int_0^\beta J_n(x)\,dx,\qquad C_n = A i^n B(n,\beta)e^{in\theta_0}.$$

A absorbs radial normalization and propagation phase. For N identical arms only n divisible by N survives, multiplied by N. Near the edge, the leading large-order approximation is the integral of Ai from z = (n−β)(2/β)^(1/3) to infinity. This integral equals ⅓ at z = 0. The dimensionless interior tends toward one, with ripple. A point, a disk and a specular perimeter need not have that interior level. The transition width in Hz scales as fᵣ(β/2)^(1/3), so the fractional width scales as β^(−2/3).

The [derivation and numerical checks](bessel-math.md) include the signed coefficients, alternative radial weights, direct angular FFT, quadrature through order 1,000, the real mixer formula and a coherent-fit experiment. The largest diagonal quadrature discrepancy was below 1.74 × 10⁻¹³. B(33,33) = 0.325070, 2.48% under ⅓. B(1000,1000) = 0.332509. At β = 33.088 the two-arm harmonics straddle the edge. Linear interpolation of their dimensionless magnitudes gives **0.34550**, above ⅓ even though the diagonal value is below it. Discrete line placement matters.

The math follows the [Jacobi–Anger expansion](https://dlmf.nist.gov/10.12), [large-order transition expansion](https://dlmf.nist.gov/10.19) and [Airy integral identities](https://dlmf.nist.gov/9.10). Useful radar background includes [near-field rotating targets](https://doi.org/10.23919/EuCAP.2017.7928495), [multi-rotor parameter estimation](https://www.mdpi.com/2072-4292/16/8/1409) and [rotary drone HERM lines](https://pmc.ncbi.nlm.nih.gov/articles/PMC7590031/). The one-third estimator is this project's hypothesis.

## Reference at 250 MPH

The full bar is 150 × 25 mm at 100% tooth, two ends, horizontal, centered at 2 m, isotropic illumination and a monostatic 10.525 GHz carrier. The outer corner is 75 mm from the shaft. Speed is 111.76 m/s, fᵣ = 237.162 Hz, 14,229.7 RPM, spacing 474.324 Hz, λ = 28.484 mm, edge 7,847.26 Hz and β = 33.08815. The requested approximate values agree to rounding. The [seven exact harmonic values](bessel-math.md) put orders 32 and 34 at **241.78 and 256.89 MPH**. A velocity can fall between two lines with no measured coefficient at that velocity.

All cells below are MPH. The first six rows supply the correct lattice and exact positive coefficients for the new fits. The physical rows take those coefficients from the complex angular table and its real projection. Linear and log crossings both use a median interior and a ⅓ linear-amplitude threshold. A star marks a rejected candidate, and a dash means no estimate.

| Source | Linear | Log | Bessel | Airy | Logistic | Embedded |
|---|---:|---:|---:|---:|---:|---:|
| Point | 274.82 | 274.39 | 266.07 | 264.92 | 259.37 | 264.92 |
| Two points | 276.55 | 275.11 | 270.86 | 270.16 | 263.56 | 270.11 |
| Uniform blade | 250.48 | 250.29 | 250.00 | 248.84 | 241.08 | 248.86 |
| Two uniform blades | 250.42 | 248.84 | 250.00 | 249.72 | 244.97 | 249.81 |
| Geometric bar, complex | 248.87 | 247.67 | 246.57 | 246.21 | 240.87 | 246.03 |
| Geometric bar, real | 248.08 | 247.23 | 242.50* | 242.21* | 217.34* | 244.14* |
| Practical ADC, gain 20, blind | — | — | — | — | — | — |
| Practical ADC, gain 5, blind | 248.00 | 247.16 | 249.43 | 247.03 | 217.15* | 246.97 |

The simulator's arbitrary voltage scale makes gain 20 clip about 2% of the reference samples, beyond the 0.1% rejection setting. I retained that failure, then ran a separately labeled gain-5 control. These gains are field-to-voltage scale factors, independent of the PCB's actual gain. The receiver uses a 50 Hz high pass, 14 kHz low pass, fourth-order stages, 12 bits, 1 V full scale and 0.5 V bias. The practical comparison uses 4,096 samples at 30 kS/s. The first six rows use 2,048 at 40 kS/s for the following finite Hann FFT comparison. The nearest detected peak uses the true edge and can only serve as a diagnostic.

| Source | Nearest peak | Highest peak | Fixed | Cluster | 99% power |
|---|---:|---:|---:|---:|---:|
| Point | 249.52 | 339.74 | 317.34 | 340.36 | 264.45 |
| Two points | 256.98 | 347.83 | 317.96 | 348.45 | 257.60 |
| Uniform blade | 249.52 | 339.74 | 286.85 | 340.36 | 241.43 |
| Two uniform blades | 256.98 | 347.83 | 287.47 | 348.45 | 242.05 |
| Geometric bar, complex | 256.98 | 438.05 | 227.11 | 408.18 | 241.43 |
| Geometric bar, real | 256.98 | 438.05 | 242.05 | 408.18 | 241.43 |
| Gain 20 ADC | 249.20 | 476.01* | 472.27* | 476.24* | 241.74* |

Tiny amounts of power can be far above the physical edge. The finite complex-bar spectrum put roughly 0.3% of AC power above the edge, and the real bar roughly 0.5%. The 99th percentile can therefore stop short even as a high-frequency detector goes far past the tip. Fixed amplitude thresholds also depend on the absolute field units.

## What changed when a blade became a weapon?

The ablation holds the lattice known and increases model complexity. Early stages assume identical blades. Diffuse and rough material break that symmetry, allowing orders at the shaft rate. An asterisk again denotes rejection.

| Stage | Edge / median | Linear MPH | Bessel MPH |
|---|---:|---:|---:|
| 1. Integrated Bessel | .341 | 250.42 | 250.00 |
| 2. Sinc waveform | .341 | 250.42 | 250.00 |
| 3. Radial midpoint sum | .341 | 250.41 | 249.99 |
| 4. Finite perimeter, isotropic elements | .256 | 241.83 | 240.09 |
| 5. Absolute normal weighting | .405 | 255.14 | 258.92* |
| 6. Front faces and visibility | .318 | 248.87 | 246.57 |
| 7. Add diffuse RMS 0.1 | .054 | 245.41 | 272.00* |
| 8. Add 0.1 mm roughness | .060 | 245.31 | 271.92* |
| 9. Real mixer | .048 | 244.82 | 271.92* |
| 10. Filtered analog, about 32 turns | .048 | 244.83 | 271.92* |
| 11. Analog, finite Hann FFT | .048 | 244.81 | 271.92* |
| 12. Noise and ADC | .039 | clipped | clipped |

Stage 4 also introduces finite-range paths, end faces and spreading. This comparison cannot assign the whole change to width. Stage 6 uses the simulator's usual coherent front-face model. The full bar is convex, so rear-face rejection accounts for the visibility change there. There is no independent physical BRDF measurement. The analog trace is sampled before quantization, so stage 10 already has finite sampling. Sharp visibility transitions can create artificial tails. Use **Tails** for mesh, angular and sample-rate refinement before interpreting a particular weak line.

## Geometry and coverage

![Speed errors over 101 tooth settings from ideal angular fields through simulated ADC](bessel-physical.png)

Each row below includes the unobservable smooth disk. The first two runs use exact geometric harmonics. The default ideal receiver uses a finite 40 kS/s capture. The practical ADC runs use the 30 kS/s comparison capture. All are at 250 MPH. MAE means mean absolute error over accepted readings.

| Source | Accepted Bessel / 101 | MAE MPH | Worst low / high MPH | Accepted crossing / 101 | Crossing MAE MPH |
|---|---:|---:|---:|---:|---:|
| Complex, known | 92 | 6.29 | −7.05 / +76.58 | 100 | 12.99 |
| Real, known | 43 | 31.41 | −161.48 / +70.30 | 100 | 19.87 |
| Default ideal receiver, blind | 79 | 11.76 | −154.51 / +70.18 | 100 | 19.88 |
| ADC gain 20, blind | 71 | 12.93 | −154.51 / +69.01 | 90 | 21.81 |
| ADC gain 5, blind | 79 | 10.91 | −154.52 / +41.44 | 99 | 19.26 |

The blind fit can sometimes beat the known-lattice fit by selecting a physically wrong N that happens to mimic the observed edge width. This is a warning about model mismatch. At gain 20, 38% tooth was the first accepted Bessel result within ±3 MPH. Several larger fractions missed. The run from 75% through 90% was good at this one phase. There is no demonstrated minimum reliable fraction.

| Blind 30 kS/s, gain 20 | Accepted / 101 | MAE MPH | Fraction of accepted errors above 3 MPH |
|---|---:|---:|---:|
| Linear crossing | 90 | 21.81 | 81% |
| Bessel | 71 | 12.93 | 59% |
| Constrained Airy | 69 | 13.54 | 70% |
| Free Airy | 41 | 32.08 | 93% |
| Logistic | 37 | 33.60 | 95% |
| Embedded | 66 | 13.58 | 70% |
| Strongest bin | 51 | 160.20 | 100% |
| Fixed edge | 90 | 118.44 | 100% |
| Cluster edge | 90 | 222.02 | 100% |
| 99% power | 90 | 10.19 | 100% |

The smooth, unmarked disk gave no reading. With 0.1 mm roughness the crossing read 261.61, with a 1 mm equivalent-length marker 278.67, with diffuse RMS 0.1 it read 165.70. The Bessel fit rejected all three. At 1% tooth the crossing read 327.82 and Bessel accepted 319.01. These controls distinguish seeing modulation from seeing the true tip.

## Does tuning one threshold fix it?

For the gain-20 geometry run, 100 forward median-reference ratios were defined, including clipped records. Their mean was .561, median .459, standard deviation .332 and central 90% interval .270–1.312. Changing the denominator to the maximum gave median .239. A ratio above one can occur when the interior contains deep cancellations.

The exploratory median-reference optimum was .32 for the default receiver, .56 for exact complex geometry, .41 for the gain-20 practical capture and .57 on the width grid. On the gain-20 geometry sweep, tuning to .41 reduced MAE from 21.81 to 21.09 MPH. The best local-reference ratio was .38 with 17.87 MPH MAE. These reuse the fitted cases and are diagnostic only.

For an independent check, I held out one entire group at a time and chose the median-reference ratio using only the other groups. Candidate ratios needed at least 90% of the best available coverage on the calibration set. The gain-5 family grid used 0.001 resolution and nine tooth fractions per family. Smooth disks are grouped separately as unobservable.

| Family held out | Calibrated ratio | Accepted / modulated | Held-out MAE MPH |
|---|---:|---:|---:|
| Four arms | .353 | 8/8 | 30.81 |
| Half weapon | .381 | 8/8 | 17.31 |
| Narrow | .443 | 8/8 | 24.34 |
| Wide | .430 | 7/8 | 20.99 |

On the separate gain-20 grids, holding out a diameter gave MAE from 8.45 to 73.29 MPH. Holding out a tooth count gave 17.01–50.51 MPH. Holding out one roughness seed gave 20.45–49.49 MPH. The 25 mm diameter with 25 mm width is impossible in this geometry and was left blank at all nine fractions. The width grid covered 5–50 mm. With 33 of 72 Bessel readings accepted there, MAE was 17.95 MPH. A broadly useful threshold did not emerge.

Individual best ratios give another way to see what matters. These use the answer to pick a threshold for each case and have no predictive standing. For the seven window functions the median of the individual optima ranged from .31 to .32 on the same bar. For the ideal radial models it ranged from .04 for decreasing scatter to .34 for uniform, .64 for linear and .99 at the search boundary for a strong tip. In the gain-5 noise trials the median was .40 at 0 dB and .32–.34 from 5 through 60 dB among cases with a crossing. The profile had a much bigger effect than the window in these tests.

## Phase, range and the limit decision

A real receiver measures ½(eⁱᵠ Cₙ + e⁻ⁱᵠ C*₋ₙ). A range change of λ/2 gives a full round-trip phase cycle. With the full bar at gain 20, the 73 phase positions included 37 clipping failures. Bessel accepted 18/73 at 7.64 MPH MAE. Moving through 14.24 mm instead gave 17/73 at 7.77 MPH MAE. The phase sweep includes both endpoints, so those rows are correlated.

At gain 5 all 73 had usable combs. Blind Bessel accepted 51 with 4.21 MPH MAE, while crossing accepted 73 with 8.80 MPH MAE. At 0°, 45° and 90° the same 474.324 Hz spacing produced N = 1, 2 and 3, and readings of 249.43, 245.98 and 240.86 MPH. True N was 2 throughout. With known N the Bessel MAE was 8.29 MPH on 54 accepted readings. At gain 5, I/Q made this bar nearly insensitive to phase. Crossing accepted 73/73 with 1.21 MPH MAE and Bessel accepted 73/73 with 3.46 MPH MAE. The default gain-20 I/Q comparison clipped throughout.

![Mixer phase and tradeoff between coverage, error and false passes](bessel-coverage.png)

I used **pass ≤250 MPH, fail >250 MPH**. There were 132 attempts, eleven speeds from 235 to 265 MPH including 249, 250, 251 and 252, at twelve phases from 0° to 165°. Every attempt is in one column. Gain 20, full bar, practical receiver.

| Method | Correct pass | Correct fail | False pass | False fail | Indeterminate |
|---|---:|---:|---:|---:|---:|
| Linear crossing | 27 | 17 | 13 | 9 | 66 |
| Bessel | 18 | 6 | 9 | 0 | 99 |
| Embedded | 18 | 6 | 9 | 0 | 99 |
| Fixed edge | 2 | 30 | 0 | 34 | 66 |

Raising the Bessel confidence cutoff until 11 of 132 survive leaves three false passes and raises MAE from 8.21 to 9.15 MPH. The confidence reflects template agreement. In the separate gain-5, zero-phase run all eleven Bessel readings were within 0.69 MPH. That optimistic result depends on the chosen phase.

## Noise and acquisition duration

The seeded gain-5 run used ten trials at each input SNR. Start angle, real mixer phase and noise realization varied. Whole-signal SNR compares AC RMS before filtering against input-referred noise RMS in the nominal Nyquist band. The fitted edge SNR compares local magnitude against the spectral floor. A large return near DC can help the former without helping the tip.

| Nominal dB | −10 | −5 | 0 | 5 | 10 | 15 | 20 | 30 | 40 | 60 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Bessel accepted / 10 | 0 | 0 | 8 | 8 | 8 | 7 | 4 | 8 | 10 | 7 |
| MAE MPH | — | — | 6.09 | 5.97 | 10.32 | 4.70 | 3.55 | 2.44 | 4.68 | 3.23 |

These small, independently randomized groups cannot establish a monotone noise curve. Gain 20 clipped 68/100. At gain 5 Bessel accepted 60/100, including a 47.74 MPH underestimate. With all fifteen disturbances enabled, including extra gain to provoke saturation, 71/100 clipped and only four Bessel estimates survived. This is a stress test with arbitrary disturbance distributions.

On a full, noiseless real bar with the lattice supplied and a 5.25-turn capture, harmonic magnitude errors relative to the periodic field were 9.65% for nearest bins, 2.43% for interpolated peaks, 0.00129% for direct DFT and 0.00140% for joint least squares. The error is the Euclidean norm of the magnitude error divided by the norm of the reference vector. Accurate extraction still left the known-N Bessel fit rejected across all four methods at the integer-turn settings through 20 turns. The crossing was usable at one turn. Half a turn gave no accepted crossing.

In the blind window comparison at 40 kS/s, 256 samples (6.4 ms) gave five of seven usable windows for crossing, Bessel, Airy and Embedded. At 512 (12.8 ms) all seven produced readings, with respective MAEs 1.92, 1.42, 3.08 and 3.21 MPH. At 1,024 (25.6 ms) these were 1.70, 0.68, 2.41 and 2.55 MPH. Free Airy and logistic had no useful common minimum in this test. This is one favorable geometry and phase. More samples narrow leakage and improve frequency interpolation. They add no new independent rotation orders.

## Carrier comparison

All rows use 250 MPH and a 150 mm rotor. The width is the local Airy scale, not a 10–90% fall time. The measured width comes from the free-width fit on the complex geometric full bar. The last two columns are blind Bessel estimates on separately sampled real ADCs with bandwidth increased with the carrier. A star means rejected.

| GHz | Edge Hz | Width Hz | Predicted MPH | Fitted MPH | Width / speed | Full bar MPH | 20% tooth MPH |
|---|---:|---:|---:|---:|---:|---:|---:|
| 10.525 | 7,847 | 604 | 19.25 | 21.08 | 7.70% | clipped | 276.50 |
| 24.125 | 17,987 | 797 | 11.07 | 12.32 | 4.43% | clipped | 252.64 |
| 60 | 44,735 | 1,080 | 6.03 | 6.27 | 2.41% | 252.55 | 251.81 |
| 77 | 57,410 | 1,173 | 5.11 | 5.67 | 2.04% | 243.82* | 253.81 |
| 122 | 90,961 | 1,368 | 3.76 | 3.42 | 1.50% | 239.39 | 239.59 |

The ideal two-blade constrained Airy estimates were 249.71, 249.68, 249.89, 249.92 and 249.96 MPH. The exact geometric full-bar Bessel estimates were 246.57, 251.07, 251.34, 250.77 and 251.00 MPH. The trend toward narrower relative width is real in the models. The practical improvement varies with the target and phase.

At a fixed 30 kS/s and 14 kHz low pass, every carrier above 10.525 GHz here exceeds both the filter corner and Nyquist. At 60 GHz the 20% weapon still produced a plausible-looking, accepted 45.46 MPH reading. The simulator flags the bandwidth violation separately. A field unit cannot discover the true out-of-band edge by looking at that aliased reading alone.

## Answers and engineering decision

1. **Ideal crossing** — Yes, asymptotically for a coherent uniformly weighted radial blade.
2. **HB100 scale** — The diagonal at 33 is 2.48% low. The two-line interpolation at the reference β is 0.34550. Theoretical normalization gives 250.64 MPH.
3. **Finite width** — The 25 mm perimeter changed the edge ratio to .256 in the isotropic stage. Front weighting brought it closer on this particular bar.
4. **Disk and teeth** — No universal crossing survived. The uniform disk was invisible.
5. **Directional scattering** — Cancellations changed both the edge and the interior. Adding diffuse scattering pushed the ablation ratio down to .054.
6. **Real mixer** — Sometimes. Moving a few millimeters can change the answer materially.
7. **Best threshold** — Often different from ⅓, even on synthetic data.
8. **Unseen shapes** — The grouped validation errors rule out trusting the optimized ratios here.
9. **Exact fit versus crossing** — Exact wins on ideal blades and mean error in the blind geometry grid. Real known-N and some phase sweeps favor the crossing.
10. **Airy and cost** — The constrained fit is close in many cases. The desktop constrained optimizer was slower than exact in the [benchmark](bessel-fits.md). The 4,098-byte embedded table was faster, with worst error 2.34 MPH in the ideal alignment sweep.
11. **Unknown RPM** — The observed comb can give an edge without RPM input. Mechanical RPM remains ambiguous.
12. **Unknown teeth** — Several N can explain the comb. A good local fit can choose the wrong one.
13. **Higher carrier** — It improves fractional width in the ideal model. We have no consistent improvement across real-channel targets.
14. **Minimum tooth fraction** — None established. The first in-tolerance case at 38% failed to generalize.
15. **When to abstain** — Reject absent modulation, clipping, unresolved or unstable lines, conflicting minima, low edge SNR, large residuals and a bandwidth that cannot cover the required test speed. Also abstain near a decision boundary without calibrated uncertainty. The implemented flags still let serious errors through.
16. **±3 MPH** — Achievable at high coverage on ideal blades and selected scenes. No tested blind method demonstrated it across unknown geometries with useful coverage.
17. **Dominant error** — The first large error appeared at the change of scattering model. Real projection added phase-dependent cancellation. At some settings clipping dominates. Numerical integration was negligible by comparison.
18. **What else to measure** — For a referee decision I would want independent evidence. Measure shaft speed optically and measure swept diameter, then compare πD × RPM/60 against the radar estimate. Test I/Q against real IF using the same rotor and independent timing reference.

The [embedded study](bessel-fits.md) gives per-method fit sizes, lookup memory, arithmetic assumptions, alignment errors and CPU timings. The embedded candidate uses eight lines and 225 trial positions by default. It fits in a small table. Model mismatch is a much bigger problem than table space. No firmware or hardware timing was changed or measured.

The next experiment should record paired real IF and independent tachometer readings across target families, finishes, range and phase. Keep all captures including rejections, split by physical rotor and test session, and measure the distribution of the maximum over a fixed number of attempts. A reliable high-side error bound on that maximum remains an unverified hypothesis.
