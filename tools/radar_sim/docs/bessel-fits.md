# How much does the harmonic grid matter?

For an ideal uniform blade, a lot. At 250 MPH, with four identical blades,
linear interpolation between the two surviving harmonics around the
one-third crossing missed by as much as **7.22 MPH even with the exact
amplitude scale**. Estimating that scale from the middle of the spectrum
raised the worst error to **10.47 MPH**. A small Airy lookup table stayed
within 1.83 MPH in this four-blade experiment.

These numbers isolate harmonic alignment. The generator and the exact
inverse both assume uniform, coherent, radial scatterers. The test supplies
the correct harmonic lattice, with perfect gain, no clipping, no measurement
noise, no FFT leakage and no mixer nulls. The physical-geometry and ADC
experiments are needed to check how far those assumptions carry.

## Reproduce the experiment

Run `.\.venv\Scripts\python.exe edge_benchmark.py` in `tools/radar_sim`.
It regenerates the figure, prints a timing and error summary, and writes
`out/edge-alignment.csv` with the individual estimates and rejection statuses.

The sweep uses β from 20 to 60 inclusive in steps of 0.05 and N from 1 to 4.
It holds projected speed at 250 MPH and carrier at 10.525 GHz, varying the
radius and shaft frequency together. The measured orders are N, 2N, … up to
96. Magnitudes are |B(n, β)| with unit scale. No suppressed harmonic is
inserted as a zero between two measurements. Fractional alignment is
`frac(β/N)`. Zero puts the tip on a surviving line. One half puts it halfway
between lines, which for N = 2 is the missing odd order.

![Alignment of the true Doppler edge with the harmonic grid](bessel-alignment.svg)

Each cell gives **mean absolute / worst absolute error in MPH** among valid
estimates. Every column has 801 attempts. All methods accepted all cases
except Free Airy at N = 4 (799), and Empirical at N = 3 (800) and N = 4
(733). The exact fit's remaining error is numerical optimizer tolerance.

| Method | N = 1 | N = 2 | N = 3 | N = 4 |
| --- | ---: | ---: | ---: | ---: |
| Crossing, measured median | 0.34 / 1.76 | 0.58 / 3.33 | 1.44 / 6.78 | 2.51 / 10.47 |
| Crossing, known scale | 0.23 / 0.84 | 0.35 / 1.26 | 1.09 / 3.56 | 2.19 / 7.22 |
| Exact Bessel | <0.000004 | <0.000004 | <0.000004 | <0.000004 |
| Constrained Airy | 1.02 / 2.17 | 0.36 / 0.76 | 0.15 / 0.95 | 0.33 / 1.19 |
| Free Airy | 0.93 / 2.01 | 0.69 / 1.60 | 0.50 / 1.96 | 0.44 / 3.44 |
| Logistic | 8.39 / 13.48 | 5.56 / 7.89 | 2.26 / 7.80 | 2.12 / 8.47 |
| Embedded | 1.02 / 2.34 | 0.37 / 1.00 | 0.21 / 1.32 | 0.38 / 1.83 |

There is a repeatable ripple. Take the signed β error, remove its mean,
and measure twice the magnitude of its mean product with
`exp(2πi × alignment)` over complete periods. For the known-scale crossing
the first harmonic of the error grows from 0.014 to 0.058, 0.131 and 0.239
orders as N increases. Constrained Airy gives 0.004, 0.020, 0.006 and 0.004.
The exact model stays below 0.00000001 order by this measure. The changing
slope across a wider interval explains why a straight chord shifts the
crossing even on clean data. A correction indexed by *true* alignment would
leak the answer into the estimator. Changing scattering and unknown symmetry
also change the pattern. There is no such correction in the estimator.

## What goes into a fit

`edge_fit.py` accepts positive harmonic magnitudes, observed spacing, a
candidate symmetry N, a magnitude noise estimate and estimator settings.
The optional theoretical reference is used only for the explicitly selected
diagnostic crossing. For a proposed lattice the mechanical frequency is
`fr = spacing/N`, and the projected Doppler edge in Hz is `β × fr`.
Velocity and angle correction happen outside the fit.

The initial edge is the last line supported by at least two more of the
previous four lines. The cutoff is the larger of four times the noise and
one quarter of the third-highest magnitude, with a roundoff guard. This
allows alternating nulls and ignores remote, isolated spurs. It can miss a
weak tip riding on a strong hub. The search is global **within this detected
band**. Finding a sharp minimum there says nothing about an unseen, faster
component elsewhere. A strong return reaching the final line is flagged as
an aliasing risk. The input may also have been truncated by the receiver.

### One-third crossing

The median, mean, percentile and trimmed mean use a configurable fraction
of the detected edge frequency, initially 25–75%. The default percentile
is 80%. Trimming removes 10% from each end, rounded down. The upper-envelope
reference takes upper quartiles in up to eight contiguous sub-bands and
extrapolates a median pairwise slope to the detected edge. Other options use
the global maximum, the median of up to four immediately preceding lines,
the median within the manual Hz region, or the fitted Bessel scale. A missing
reference stays unavailable. The theoretical reference needs a compatible
analytical experiment.

The threshold always multiplies **linear magnitude**. One third means
one ninth of the reference power, or −9.5424 dB. Even power interpolation
squares the chosen amplitude threshold. A crossing needs a descending
bracket and preceding support. The nearest supported crossing to the initial
edge wins. A threshold at or below three times the floor is flagged.

Interpolation can use amplitude, power, dB, shape-preserving cubic (PCHIP),
a four-point straight-line regression, or decreasing isotonic regression
with linear interpolation. A regression outside the measured bracket is
rejected. The local smoothing choices are median, mean, robust local lines,
decreasing isotonic, Savitzky–Golay or none. Only the neighbourhood of the
detected edge is smoothed, preserving naturally oscillatory lower orders.
The threshold sweep reuses that search and neighbourhood for every ratio.

### Model comparison

All fits take the same 4–12 adjacent observations, eight by default. The
unknown scale absorbs gain and any common multiplicity factor. The model
families are as follows.

* **Bessel** uses `A |∫₀^β Jₙ(x) dx|` for the permitted orders. It searches
  the observed fitting band at quarter-order intervals and refines the best
  interval with bounded scalar minimization. The integral routine is checked
  independently against quadrature.
* **Airy** uses `A |F((n−β)/w)|`, where F is the integral of Ai from its
  argument to infinity. The local turning-point approximation has
  `w = (β/2)^(1/3)` mechanical orders. The predicted width in Hz is
  `w × fr`. Only the fitted region is drawn.
* **Free Airy** fits w between 0.12 and one fitting span in observed line
  spacings. **Empirical** does the same with a decreasing logistic
  `A / (1 + exp((n−β)/w − log(r/(1−r))))`, so β occurs at fraction r,
  initially one third. Both profile width at each coarse location before
  joint refinement. Their magnitude fits in Hz can use the observed line
  spacing without knowing N. A real-mixer parity model still needs N.
  Watch the reported correlation between width and position. Both can
  move together while changing a short observed slope very little.
* **Embedded** searches the constrained Airy shape in 1/32-line steps
  using 2,049 unsigned 16-bit values over −12 ≤ z ≤ 12, scaled by 32,768.
  The endpoints saturate and intermediate values are linearly interpolated.
  For each shape h, the scale is `max(0, sum(y h) / sum(h²))`. This version
  always uses ordinary magnitude least squares.

For desktop fits the observation can be direct magnitude, approximate RMS
floor `sqrt((A h)² + σ²)`, power `A² h² + σ²`, or real mixer. The floor is
supplied by extraction. The RMS approximation is a heuristic for magnitude
data. In the ideal coherent uniform-blade mixer the even orders carry
`|A cos φ|` and the odd ones `|A sin φ|`. These scales are solved
separately. The phase is folded into the first quadrant, and unavailable
when only one parity survives. A single observed parity identifies only its
effective scale. General complex scatterers can violate this parity model.

Normalize observations by the measured peak in the fitted region. The
ordinary, weighted and relative squared errors use weights 1, 1/d and 1/d²
where d is the larger of the absolute target, 0.05 and three times normalized
noise. For Huber, soft-L1 and Cauchy use a transition scale of the larger
of 0.06 and 1.5 times normalized noise. Robust fits use iterative reweighting.
No samples are silently discarded. The rejection count for these fits is
zero. Cost is averaged in the chosen objective and residual RMS is always
reported in the original magnitude units.

## Reading the diagnostics

The cost plot profiles out scale and, where fitted, width. Alternative local
minima at least half a line from the optimum are reported. A competitor
within 8% plus the normalized noise allowance triggers ambiguity. Search
boundaries, poorly constrained fits, a weak edge, or local RMS over 18% of
peak can also prevent a valid result. These cutoffs are experimental.

* Fit uncertainty comes from a linearized magnitude Jacobian, with the
  larger of measured noise and degrees-of-freedom-adjusted RMS. Embedded
  uncertainty has a half-grid-step lower bound. This is conditional on the
  assumed lattice and model. It excludes systematic bias and shaft-frequency
  uncertainty, which must be checked separately.
* The crossing propagates noise through the bracket slope and includes the
  discrepancy from linear interpolation. With noiseless data and linear
  interpolation this proxy can be zero while the actual error is several
  MPH, as the figure shows. The separate perturbations vary threshold ratio
  by ±0.03 and translate the normalization band by ±5% of detected edge Hz.
  Unavailable perturbations remain blank.
* Region sensitivity refits without the first and last harmonic on the
  search grid including the optimum, where at least six lines were present.
  Lag-one residual autocorrelation flags systematic shape errors. Near-zero
  residuals leave this statistic undefined.
* Confidence ranks results using local SNR, uncertainty in line spacings
  and relative RMS. It is uncalibrated. Review estimator disagreement,
  lattice alternatives, clipping and window stability before interpreting
  a numerical estimate. A convincing fit to a slower component can still
  underestimate tip speed. The simulation cannot establish inspection
  accuracy on real weapons.

## ESP32 feasibility

These are **warm desktop Python timings**, medians of 101 repetitions at
β = 33.09, N = 2, with default settings. They include desktop diagnostic
work and exclude acquisition, FFT, line extraction, automatic symmetry
selection, cold JIT compilation and plotting. Crossing includes calculating
all ten references with a previously available fitted scale. The evaluation
count covers primary candidate shapes before sensitivity and covariance
diagnostics. The RAM column estimates a streaming implementation retaining
only the best few costs and a small scratch buffer. The desktop implementation
stores complete curves and uses more memory.

| Magnitude method | Lines | Scalar parameters | Evaluations | Desktop µs | Table in flash | Extra working RAM |
| --- | --- | --- | ---: | ---: | ---: | ---: |
| Linear crossing | 2 plus interior and support | 0 | 1 bracket | 331 | 0 | 0.1–0.5 KiB |
| Bessel | 8 | 2 | 66 | 314 | 0 with recurrence | 1–4 KiB near β ≈ 33 |
| Airy | 8 | 2 | 66 | 386 | 4,098 B possible | 0.5–1 KiB |
| Free Airy | 8 | 3 | 2,248 | 1,659 | 4,098 B possible with range checks | 1–3 KiB |
| Logistic | 8 | 3 | 2,248 | 1,326 | 0 with exp | 1–3 KiB |
| Embedded | 8 | 2 | 225 | 166 | **4,098 B** | 0.25–0.5 KiB |

Each two-parameter model includes scale. Fitting both real-mixer parities
adds one parameter. The embedded search needs 97 to 353 candidate shapes
for 4 to 12 lines, or 225 × 8 = 1,800 shape samples at the default. A
streaming implementation needs a few dot products per candidate, an ordered
line buffer and the best and competing minima. The measured embedded errors
above include **table quantization and position-grid spacing**. Python still
uses floating-point arithmetic for interpolation, width and accumulation.

None of these magnitude methods needs complex FFT output or I/Q hardware.
The separate coherent experiment does need complex coefficients. A real
time series retains their phases in a complex FFT. A true complex return
additionally needs quadrature hardware. Picking, resolving and correcting
the harmonic amplitudes is a separate cost from all these fits.

For an initial port, float32 is a reasonable candidate for crossing, Airy
and logistic arithmetic. The linear crossing and embedded path could also
use scaled integers, 64-bit dot-product accumulators and a tabulated or
integer cube root. The unconstrained fits and exact oscillatory integral
are more sensitive to cancellation and conditioning. Keep the desktop
float64 reference and validate any reduced-precision implementation on the
same rejection cases. The exact-fit RAM estimate assumes a short order
recurrence instead of the cached desktop FFT and grows with β. No ESP32
cycle counts, memory traces or hardware accuracy are implied here.
