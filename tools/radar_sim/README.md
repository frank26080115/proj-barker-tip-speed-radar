# Barker CW Doppler simulator

How much of the spectrum comes from the tip? Hold the tip at 250 mph, freeze a spectrum, and slide **TOOTH FRACTION** down to zero. The ideal homogeneous disk keeps turning but its AC return disappears. Move toward the rectangular bar and watch the rotational harmonics reappear. The detector never sees the true speed.

## Run on Windows 11

1. Install 64-bit Python 3.11 or newer. Tested with CPython 3.13.7.
2. Double-click **setup.bat** once. It creates a local `.venv`, installs the dependencies and runs 13 numerical checks. Installation needs access to the packages. For offline installation, point pip at a compatible wheel directory using `PIP_NO_INDEX=1` and `PIP_FIND_LINKS`.
3. Double-click **run.bat**. The GUI runs locally with no server, browser, network access or CUDA requirement. Numba may take a few seconds to compile the first time.

### Bessel Analysis

Open **Bessel Analysis → One-Third Rule Sweep** and click **Run sweep** for the full 0–100% tooth experiment. Select **Comparison → Signed error · mph** to compare estimates, or **Waterfall** to see how the harmonics change. Click a case to inspect the edge and fit. **Oracle** supplies the simulated rotation and symmetry. Leave it off for a blind measurement.

The [research report](docs/bessel-report.md) compares the mathematical prediction with the simulated bar, receiver and ADC. See the [interactive guide](docs/bessel-ui.md), [headless experiments and exports](docs/bessel-sweeps.md), [mathematical checks](docs/bessel-math.md) and [fit and embedded benchmarks](docs/bessel-fits.md).

### First investigation

Click the circular arrow beside a setting to restore its startup value. Hover over the arrow to see the default. Sliders paired with number fields share the field’s reset. Resetting **Start sample** centers the excerpt again, and resetting **Window** in Chirp fit restores automatic selection of the best accepted fit. Existing limits still apply, including the minimum capture duration for the selected FFT.

Drag horizontally inside a number field to change its value. Hold **Shift** for fine adjustments or **Ctrl** for coarse ones. A click selects the number for typing. Numeric dropdowns step through legal options as you drag. Choose **Weapon → 1 · Half weapon** to retain only the +X tooth and the full circular hub. The shaft stays at the origin. The hub shrinks to zero in both core modes because the uncovered rear semicircle never disappears early. At 100% the flat end is on the shaft. The model assumes prescribed rotation and ignores balance and vibration.

### Aim at the tip

In **Radar & propagation**, **Radar X** moves the antenna horizontally in millimeters. Positive moves it to the right. In the Python model, `Physical.offset` still measures the target displacement in meters, so Radar X = −1000 × offset.

**Left tip** and **Right tip** set the horizontal pointing angle tangent to the swept circle. **Shaft** aims through the center. These buttons set the angle once. Click again after changing position or geometry. The buttons leave elevation and beamwidth alone. At 2 m and zero elevation with a centered radar and a 150 mm rotor, the right tangent is −2.149°. Alternatively set Radar X to +75 mm and Pointing to 0°.

For a narrow-beam experiment, try **HPBW** of 0.5° and **Window FFTs ×2 → Linear**. That's a hypothetical antenna. Zero HPBW gives equal gain in every direction. The dashed line shows the projected aim, and the shading shows the product of the TX and RX antenna field gains in the rotor plane, before spreading and reflections.

### Measurement elevation

**Radar & propagation → Elevation** tilts the radar above the horizontal rotor at fixed slant range. Zero is level, positive looks down, and negative looks up. X offset and TX/RX separation are applied horizontally after the tilt. Both Window FFT tabs mark true tip speed in pink and the maximum projected Doppler in white when they differ. For a centered radar at long range the projected speed approaches tip speed × cos(elevation). The shaft and tooth passage rates stay unchanged. The estimators receive no automatic angle correction.

The simulator uses three-dimensional path lengths, beam angles and incidence on the vertical perimeter. Visibility still uses a top-down approximation. Projected antennas inside the swept disk skip shadow tests. The model omits the top and bottom faces, so steep-angle amplitudes are especially uncertain.

### Measure spacing

For a two-stage measurement with a diameter cross-check, use **Dual rate** below. The Harmonics tab by itself uses the measured diameter as an input to calculate speed.

Open **Harmonics** and enter the assumed passes per turn and independently measured swept diameter. These stay fixed when the simulated weapon changes. Select **Harmonic spacing** in Measurement to use the result in the dashboard and tooth sweep. In Spectrum, **Measured comb** shows the fitted grid in blue and **Expected** shows the simulation's symmetry prediction in brown. Both grids thin out beyond 150 lines.

The upper plot autocorrelates a sparse train of spectral peaks. The lower plot divides frequency by the measured spacing to show harmonic orders. The detector folds I/Q by taking the stronger side, keeps up to 96 local peaks above both the noise threshold and 2% of the strongest in-band amplitude, and interpolates their frequencies. It tries correlation lags and adjacent differences divided by 1–4, then fits integer orders with square-root amplitude weights. Three matches are required. Sparse, competing or poorly supported fits are flagged. Consecutive mode requires agreement within one native bin. These thresholds are empirical.

RPM = 60 × spacing in Hz / assumed passes per turn. Speed in m/s = π × swept diameter in meters × RPM / 60. The comb fit uses neither input to find spacing. A wrong pass count still produces a plausible but wrong speed. Unequal teeth, roughness, missing orders and aliases can change the observed periodicity. No diameter is inferred from the envelope.

In three 101-row sweeps at the default ideal 250 mph and 150 mm, using the correct 1, 2 or 4 passes per turn, the largest absolute error across 300 nonzero-tooth rows was under 0.003 mph. The three homogeneous disks gave no reading. This measures interpolation on perfectly periodic synthetic data with known symmetry and diameter. At 50 mph the single-tooth spacing is just 47.43 Hz, below the fit's three-bin minimum of 58.59 Hz with the default FFT. The raw fit was near double and flagged ambiguous. Increase observation time to resolve closer lines.

### Dual rate · 30 kS/s followed by 500 kS/s

Open **Dual rate**. This tab temporarily takes over the ADC rate, duration and FFT size. Leaving the tab restores the normal capture settings. To sample everything at 500 kS/s instead, use **Receiver & ADC → ADC rate** in the normal views. At 500 kS/s, a 2,048-sample FFT has 244 Hz bins, too coarse to resolve many rotation combs.

1. The first capture uses the firmware settings of 4,096 samples at 30 kS/s, taking 136.53 ms. Requiring multiple consecutive FFTs extends this record. The measured harmonic spacing and operator's **Passes / turn** determine RPM. No accepted comb means no fast capture.
2. The target continues rotating through the adjustable **Switch delay**. The second capture samples the angular field directly at 500 kS/s. It contains at least 8,192 samples (16.38 ms, 16 KiB for real 16-bit codes) or six measured passages, whichever is longer, capped at 131,072 samples. This gives the two analysis periods surrounding filter context. The first capture supplies the window timing. Both captures share the front-end settings, with independent noise seeds and a fixed input noise density. Each practical filter warms up separately. Actual ADC reconfiguration transients, processing delays and motor speed changes are unmodeled. **Export ADCs** saves either stage with its own rate and local time origin.
3. Select a Doppler method in the right-hand panel. The sine fit defaults to 113 samples, about the same elapsed time as nine samples at 40 kS/s. The right-hand speed uses the peak retained frequency in the two-period excerpt. Excessive clipping, missing data and peaks at or above Nyquist suppress speed and diameter. The 400 mph plot limit is display-only. Set it to zero for autoscale. Hover a trace name to see its raw maximum.
4. The panel calculates **diameter = 60 × tip speed in m/s / (π × RPM)**. Enter a tape measurement for comparison. This field is shared with Harmonics but does not set the dual-rate speed. The simulated diameter is separate. Compare against the actual swept diameter, including protrusions. A wrong pass count, Doppler bias or changes between captures can all produce a mismatch. Agreement is a consistency check, not an independent verification of speed.

At the default simulated 250 mph and 150 mm, the slow capture measured 474.325 Hz or 14,230 RPM with two passes per turn. The fast sine fit returned 186.5 mph and an inferred diameter of 111.9 mm. The mismatch exposes the underestimate. A faster ADC can also reveal spurious very short intervals near sharp shadow transitions. The Hilbert peak changed from 317.1 to 282.2 mph when refining the angular table from 4,096 to 16,384 entries. Check mesh and angular convergence before interpreting weak returns.

For headless use, `slow, burst, excerpt, readings = dual_rate.simulate(Config(), gap=.005)` runs both stages with a 5 ms delay. Each reading has RPM, speed in m/s, diameter in m and status. An invalid slow capture raises `ValueError`. This is a simulator experiment. No firmware sampling changes are required to run it.

### Local chirp fit

**Chirp fit** shares the two captures, switch delay, pass count and diameter check with **Dual rate**. Click the IF or speed plot to inspect a window. The middle plot compares the actual ADC samples to the fit. On the bottom plot, violet projects that window's radial speed through the turn. Each dot is the peak predicted by a separate window. **Best accepted fit** selects the window explaining the most signal energy among those kept. If all fail it shows the best rejected fit for inspection. The operator panel always uses the median accepted peak.

For one rotating point in the far field, take shaft frequency `r = measured spacing / passes per turn` and angle `x = 2πr(t − center)`. The Doppler is `f cos(x) + g sin(x)` in Hz, so the peak magnitude is `hypot(f, g)`. Integrating gives phase `φ = (f sin(x) + g (1 − cos(x))) / r`. This lets us fit an arc that never reaches the maximum. A real mixer cannot distinguish a simultaneous sign reversal of f and g.

The solver fits the real ADC channel directly. Each window has its own DC level, linear background, mixer phase, amplitude and linear amplitude slope. The envelope stays nonnegative. A coarse search over f and g seeds nonlinear least squares. A 128 radian modulation index limit (peak Hz / shaft Hz) covers about 580 mm swept diameter at 10.525 GHz. Neither the target geometry nor the tape diameter enters the fit.

Window centers are 5° apart for up to one turn. The default 60° span is 353 samples for the default weapon. Try dragging **Window** from 30° to 90°. Short spans can leave too little curvature to determine the peak. Longer spans can mix several reflections. Defaults keep converged fits below the search limit and Nyquist with at least 80% of detrended energy explained, 5% of the strongest window's detrended RMS, and 2.5 cycles of total phase travel. The readout requires at least three accepted windows and passes the same clipping check as Dual rate. Overlapping fits are correlated. Their range is descriptive, not a confidence interval.

At 250 mph, 150 mm swept diameter, ideal real IF, 2 m range, zero switch delay and the correct pass count, the 60° results were

| Target | Accepted out of 72 | Median peak (mph) |
| --- | ---: | ---: |
| Isolated point at the tip | 49 | 250.0 |
| Half weapon, 50% tooth | 9 | 204.4 |
| Two teeth, 25% | 34 | 224.5 |
| Two teeth, 50% | 10 | 239.9 |
| Two teeth, 75% | 6 | 238.2 |
| Full rectangular bar | 6 | 411.2 |

For the 50% two-tooth target, ten delays from 0 to 90 µs in 10 µs steps gave medians from 236.3 to 251.0 mph. At zero delay, changing only the window to 45° gave 198.7 mph and 90° gave 100.9 mph. A high fit score only tells us how closely one chirp describes that part of the signal. Reflections from different radii and their interference can produce plausible arcs.

```python
import chirp, dual_rate

slow, burst, _, _ = dual_rate.simulate()
shaft = burst.spacing / slow.config.detection.repeats
fits = chirp.analyze(burst.wave.samples, burst.wave.rate, shaft, span=60)
print(chirp.reading(slow, burst, fits))
```

### Instrument controls

**Crossings** selects two consecutive periods of the measured spacing near the center of the ADC record. Override spacing manually or move Start sample to inspect other pairs. The gold curve is a forward/backward Butterworth low-pass baseline with cutoff defaulting to twice the spacing. Enter zero to restore Auto. Surrounding samples provide filter context. Only crossings inside the selected pair count. This offline filter uses future samples and has a squared magnitude response. The I/Q comparison uses I alone.

Blue dots mark sign changes of IF minus baseline, interpolated between ADC samples. The bottom plot compares four estimates from this same real residual. Toggle each trace separately. The numbers next to the checkboxes are maxima over the displayed excerpt after the selected quality gates. All four convert frequency magnitude to equivalent speed using the nominal wavelength. These experiments leave the main measurement and sweep untouched.

| Trace | How to read it |
|---|---|
| Interval | Each dot is at the midpoint of two crossings separated by Δt. Frequency is 1/(2Δt). Pink identifies the shortest gap, even if unreasonably short. |
| Normalized slope | At each crossing, divide the absolute local derivative by 2π times the amplitude. Amplitude is half the difference between the bracketing extrema. Local polynomial interpolation refines the extrema and slope between samples. Missing or same-sign extrema leave gaps. |
| Sine fit | Fit a single sine of unknown phase and amplitude around the nearest sample to each crossing. Choose 5–31 samples. A frequency grid with quadratic peak refinement minimizes squared error. The default gate keeps fits explaining at least 80% of residual energy. A longer fit can mix several blade orientations. |
| Hilbert | Form the analytic signal of the real residual including surrounding samples, unwrap phase, and differentiate in time. The sage curve is the envelope. Hide frequencies if any sample of the three-point derivative has amplitude below 5% of the excerpt maximum by default. Zero percent disables the relative gate. Exact nulls remain undefined. |

To compare the **Hilbert** curve with simulator-only references, uncheck the first three methods and enable **Complex field** and **One radial tip**. The first reference uses the absolute phase rate of the complex scattered field at actual ADC times, before mixing or baseline removal. It uses the same percentage floor relative to its own peak. The second follows one outermost material point, breaking ties toward +X then +Y. It shows absolute radial speed even when the point is invisible. Only the dashed gold line is true tangential tip speed. Neither reference feeds the four calculations.

On the default 250 mph simulation, the centered pair gave maxima of 191.3, 197.1, 187.1 and 191.9 mph respectively. Agreement does not guarantee accuracy. A sum of reflections can change shape or pass through a null, creating steep slopes, extra crossings and phase jumps. Negative phase rates are retained internally and plotted as magnitudes. A single real channel cannot recover direction. Edge effects, ADC aliasing and clipping also apply.

**Window FFTs** defaults to one period of the measured line spacing. **Window FFTs ×2** defaults to two periods. Both tabs use the same ADC capture and keep independent controls. Resetting **Periods** restores that tab’s default.

Enter a manual frequency to override the fit, or zero for Auto. Each start advances by one third of the selected window duration, rounded independently to the nearest ADC sample. The heatmap covers every complete window. Click a row or scrub First window to compare three adjacent spectra and their colored IF spans. Hide individual traces with their checkboxes. Pink marks the theoretical tip Doppler limit. The main measurement still uses the original capture.

Selecting a short window alone does not cancel a tone. **Subtract fundamental** fits sine, cosine and DC over the whole record and removes just the sine and cosine at the chosen spacing before segmentation. Other harmonics remain. The main FFT window function and per-window DC setting apply. At 474.324 Hz spacing and 40 kS/s a single passage gives 84 samples, roughly 476 Hz or 15 mph between native bins. Padding smooths the plot without improving that resolution. Try several periods for finer frequency discrimination or a fraction of a period for finer time localization.

- **Target & rotation** holds tip speed by default. Switch to RPM to keep shaft speed instead. Try the quick buttons under the slider. At 0.1% steps the slider requests 1,024-angle previews and restores the selected resolution on release. An in-flight calculation can finish, but obsolete final results are discarded.
- Select **Scattering & visibility**, **Radar & propagation**, **Receiver & ADC**, **Capture & FFT** or **Detection & validity** in the left dropdown. Zero roughness, diffuse strength, edge length and point length independently disable those additions. Set HPBW to zero for isotropic antennas. A nonzero width selects a Gaussian model. The suggested 80° is an assumption.
- **Linear / Log** and **Curve / Bars** work independently on Spectrum, Harmonics, Window FFTs and Field diagnostics. Log shows levels in dB. Frequency stays linear, including negative I/Q bins. Bars start at zero on a linear scale and at the display floor on a log scale. Spectrum and Window FFTs apply the same scale to their amplitude heatmaps. Tooth sweep has its own Linear / Log switch.
- On **Spectrum**, choose Amplitude, Power, Full scale, PSD or Peak relative. For dBFS choose Full scale and Log. For dB relative to each trace’s own peak choose Peak relative and Log. The controls only change the display.
- **Freeze FFT** keeps up to six colored references. The graph shows the first complete window. The lower panels show the waveform and the STFT of all complete windows. Drag to pan, use the wheel to zoom and right-click for plot options. The display floor affects rendering only. The normal dB view uses the same 1 V peak reference across geometries.
- **Pause**, step ±1°, enter a position or scrub. Hover over an outline segment for its complex return, mixer contribution and velocity. A gold cursor shows the first matching time and nearest ADC sample. If that angle never occurs during the record, the cursor hides. Playback time per turn, paused pose and visual roughness magnification have no effect on the simulated signal. **Full scene** fits the rotor and TX/RX midpoint on one scale. The default close-up crops the same plan around the rotor.
- **Field diagnostics** shows complex field, power, unwrapped phase, individual phasors and radial velocity distributions. Coherence is `abs(sum(E)) / sum(abs(E))`. The histograms omit phase. Compare them with the actual coherent FFT. The optional Fourier series uses the ideal mixer before receiver conditioning. Compare on integer-turn captures without aliasing, noise or filtering, with a rectangular window. Window spreading and folding otherwise change the comparison.
- **Measurement** shows all five methods. Click a row to promote it. Filtered selects the median over the configured number of consecutive valid windows beginning with window one. **Instrument values** lists the radar, sampling, mesh and rotation quantities. **Validation** reruns the numerical checks independently of current settings.
- **Tooth sweep** snapshots the controls and the selected method, then computes 0–100% including both endpoints. Use 1% for 101 rows. The gold line is true speed. Pink points are accepted first-window estimates. Each row has its own validity flag. Row normalization is a separate display option which leaves empty rows dark. The sweep stays on screen until replaced. Cancel stops between rows.
- **Export PNG** saves the whole display, active tab, target or a plot on the current tab. **Export ADC** saves sampled data. **Export data** on the sweep tab saves the full matrix and measurements.

## Headless use

From this directory, the following commands run without importing Qt. For tests use `.venv\Scripts\python.exe -m pytest -q` (the desktop test runs offscreen).

```bat
run.bat --validate
run.bat --benchmark
run.bat --sweep study.npz
run.bat --sweep study.csv
```

```python
from dataclasses import replace
from config import Config, MPH
from simulation import simulate
from sweeps import sweep
from receiver import export

c = Config()
# Use Barker's capture settings instead of the simulator's study defaults.
c = replace(c, receiver=replace(c.receiver, rate=30000, practical=True),
            dsp=replace(c.dsp, size=4096), duration=4096/30000)
r = simulate(c)
for name, e in r.estimates.items():
    speed = r.measured_speed(name)
    print(name, None if speed is None else speed/MPH, e.status)
export(r.wave, c.receiver, "adc.bin")
sweep(c, step=5, method="Power percentile").save("percentile.npz")
```

Internal units are meters, seconds, radians, m/s, Hz and volts, except explicit RPM, ppm and dB. Fractions run from 0 to 1. `Config.rpm=None` means speed control. Treat cached mesh and LUT data as read-only. The five most recent physical settings and angular sizes are cached. Changing speed, mixer phase, ADC, FFT or detection settings reuses the field. Worker threads run full simulations, sweeps, file writes and validation. No GUI is needed to import `simulation.py`.

### Data formats

The harmonic reading's `.hz` is a spacing. The other five methods report equivalent Doppler frequency. Use `result.measured_speed(method, filtered=False)` for either type. Sweep exports include `spacing_Hz`, `comb_rpm` and `comb_status` regardless of which estimator was selected.

- ADC CSV contains actual sample time and volts. NPY contains the real or complex voltage vector. WAV stores float32 volts at the nominal sample rate. Raw BIN contains little-endian unsigned 16-bit ADC codes, right justified with no header. I/Q uses interleaved I then Q. Raw export of an ideal bipolar signal adds the selected bias and quantizes to the configured rails.
- Sweep CSV contains per-row measurements and a column per spectral sample. NPZ includes a JSON configuration string, method, signed `mph` grid, `dbV` matrix, `tooth_pct`, peak absolute sampled volts, AC RMS, dominant frequency in the measurement band, cluster edge, selected raw speed, truth, signed error, validity and status. Missing numerical estimates use NaN. Load with `numpy.load(path, allow_pickle=False)`. Filtering and row normalization do not overwrite raw data.

## Model and assumptions

**Geometry.** Center at the origin, default radar at (0, −2 m), boresight +Y and positive rotation CCW. A positive target offset places the radar at negative X in this frame. The default 150 mm sweep and 25 mm width give radius R and half-width b. Half-length is `sqrt(R² − b²)`. The exterior is the union of this rectangle and a disk, whose radius is `R − T(R − b)` in normalized mode or `R(1 − T)` in literal mode. The latter can become rectangular early. Four teeth add a perpendicular bar. The width limit keeps length at least as large as width. Exposed length is measured along a straight side. The largest actual radius, including roughness or an outboard marker, sets angular speed. Motion is rigid, centered and constant.

**Field.** The mesh follows analytic intersections and subdivides the exterior into chords, nominally ≤1 mm. A homogeneous disk uses a fixed spatial quadrature grid by rotational symmetry to avoid simulating a rotating polygon. Surface elements with outward normals facing away are excluded. An optional angular index accelerates exact tests for sightlines to facet midpoints. Both legs must be visible. For each visible element, the coherent term is

```text
E = length × reflectivity × incidence × At × Ar × exp(−j k (Rt + Rr)) / (Rt Rr)
k = 2π / wavelength
```

Incidence is the positive normal cosine, or the geometric mean of the two cosines for separated phase centers. Each Gaussian one-way field gain is `exp(−2 ln(2) (angle / HPBW)²)`, so the one-way **power** halves at ±HPBW/2. The two legs give a monostatic field proportional to 1/R². Finite-strip lobes and nulls emerge from summing phased lengths, with no additional strip sinc factor. No radial-speed oscillators are added. Positive diagnostic velocity is receding, which corresponds to negative signed I/Q frequency under this phase convention. Equivalent speed uses the absolute frequency for measurement.

**Surface models.** A seeded periodic Gaussian profile follows perimeter distance with approximate covariance proportional to `exp(−distance²/(2 correlation²))`. Heights displace vertices along the averaged outward normal. The mesh refines to at least four samples per correlation length. Invalid folds cause a reported reduction in height or rejection. Diffuse strength adds an independent correlated complex coefficient in body coordinates. The empirical edge length contributes one half per visible adjacent facet at actual geometric discontinuities. An optional isotropic point has a configurable position, phase and equivalent length and is assumed raised above shadows. None of these coefficients is calibrated to a metal. The field reference stays fixed across objects.

**Sampling.** Periodic linear or cubic interpolation operates on the complex LUT. The suggested angular count bounds round-trip phase change to about π/8, with a 1,024 minimum. It cannot guarantee convergence through abrupt visibility changes. Increase angles and refine the mesh separately. For a real HB100 channel the mixer projects `real(sum(E) × exp(j phase))`. I/Q retains both components for comparison only. A single global gain maps relative field to illustrative volts. Ideal mode bypasses noise, filtering, bias, saturation and quantization. Carrier and clock offsets change actual physics while the instrument uses nominal calibration.

**Practical receiver.** The presets are illustrative. Leakage, seeded white noise (RMS per channel over the nominal Nyquist band), 60 Hz mains and a sinusoidal interferer precede gain. Interference settings specify peak input volts in I. Causal Butterworth SOS filters warm up over twelve slowest-pole time constants. Low-pass filtering requires at least 2× internal sampling and precedes decimation. High and low cutoffs of zero bypass the corresponding filters. The sampled biased voltage clips to [0, full scale] and rounds to the nearest ADC code. Clipping counts sample times at which either channel overran. Very high harmonics may still alias at the internal rate. Increase oversampling to check. The ADC and analog model omit nonlinearities beyond the rails.

**FFT.** Defaults are 40 kS/s, 250 ms, 2,048 samples, Hann and 50% overlap. A window spans 51.2 ms or about 12.14 turns at the default speed. Native bin spacing is 19.53125 Hz, about 0.622 mph. Zero padding only samples the spectrum more densely. Resolution depends on the window and observation length, and measurement accuracy also depends on what scattered the energy. Tone amplitudes divide by the sum of the window. A one-sided real FFT doubles interior amplitudes only. I/Q uses a signed two-sided FFT. PSD divides tone mean-square voltage by `Fs sum(w²) / sum(w)²`. dBFS uses half of the ADC span as the peak reference. The spectrogram limit is ten million values. Use a shorter record, less overlap or less padding for larger FFTs.

**Detection.** Methods are strongest in-band bin, three-bin log-amplitude peak fit, highest bin above a fixed absolute threshold, outer edge of a contiguous significant cluster and cumulative power percentile. The cluster threshold uses the in-band median plus a configurable margin. Minimum width is in native bins and Hz. The detector excludes DC and rejects numerical roundoff. It flags close peak ties, weak or absent returns, excessive clipping, too few confirmations and near-Nyquist alias risk. Folded aliases well inside the band can escape detection. A status of *Valid estimate* means only that the configured tests passed. No target dimensions, rotation or true speed enter the estimator. The inspection limit is a visual marker.

## Measured results

CPU timings on Windows 11, Intel family 6 model 183, Python 3.13.7, after the Numba cache had been populated. These are engine times without GUI painting. Fresh tables use the median of seven runs.

| Operation | Measured |
|---|---:|
| 1,024 angles | 9.90 ms |
| 4,096 angles | 33.63 ms |
| 16,384 angles | 125.16 ms |
| Speed change reusing LUT, median of 30 | 1.25 ms |
| 101-row sweep at 4,096 angles | 3.27 s |

All 13 reference checks passed. The stationary point had AC RMS 6.21e−17. Five radial speeds agreed within 7e−11 Hz. Smooth disk AC/DC was 2.07e−16. The rotating point's Bessel coefficient error was 6.71e−11. Opposing points suppressed odd harmonics and bar half-turn residual was 3.63e−14. The 150 mm strip's first null measured 5.45° against 5.448° predicted. Relative field changes fell from 1.43% to 0.36% under mesh refinement, and spectral changes from 0.82% to 0.24%. Cubic lookup error against 10,000 direct evaluations fell from 0.428% at 1,024 angles to 0.091% at 16,384. All six windows recovered the injected tone to numerical precision. The distance ratios were 4 for field and 16 for power. Seed reproduction and estimator input isolation passed.

### What happened at 250 mph?

Default ideal real receiver, 1 mm mesh, 4,096 angles, 10.525 GHz, two teeth, 250 mph true speed throughout. Values in mph are raw estimates, including rejected readings.

| Tooth fraction | Strongest bin | Peak fit | Fixed edge | Cluster edge | 99% power |
|---|---:|---:|---:|---:|---:|
| 0% | — | — | — | — | — |
| 50% | 181.1 | 181.3 | 378.3 | 635.3 (alias risk) | 257.0 |
| 100% | 75.3 | 75.6 | 287.5 | 408.2 | 241.4 |

The 101-row cluster sweep reported one absent return, 46 alias warnings and 54 accepted rows. Even the accepted rows had a median absolute error of 374.7 mph. The ideal model can have an extremely low median floor. A relative threshold picks up weak high-order lines. At 50% the fixed edge shifted from 378.3 to 408.2 mph when refining to 0.25 mm and 16,384 angles. Do not infer a universal correction or a winning detector from this experiment.

A centered twofold target can repeat at 474.32 Hz, equivalent to 15.11 mph spacing. There are only 16 such positive orders below the 7,847 Hz tip Doppler ceiling. The ceiling need not coincide with a spectral line. Frequency modulation, sharp visibility changes and numerical discretization can produce energy beyond it. The simulator deliberately retains that energy. Abrupt midpoint shadow tests and switched edge terms deserve particular scrutiny at weak levels.

## Physical limits and experiments

This is a quasi-static 2D scalar perimeter integral for uniform effective thickness, not a Maxwell solver. At 10.525 GHz the wavelength is 28.48 mm. A 10 mm tooth is electrically small and a 150 mm rotor spans only about 5.3 wavelengths. Sharp corners, grazing incidence, polarization, multiple reflections, true edge diffraction, antenna near fields, three-dimensional geometry, finite thickness and material structure can all differ substantially from this model. The output is neither calibrated radar cross section nor proof of inspection accuracy.

Start with recorded signals from a stationary target and a traceable reference for shaft speed. Compare matched, steady-speed captures of a smooth disk, a marked disk and a bar at several distances and orientations. Record raw IF, bias, clipping and the no-target noise floor. Compare observed line spacing, relative amplitude and dropout rate with the synthetic records. Measure the actual front-end transfer function separately. Evaluate detector settings on other captures than the ones used to tune them before considering any inspection use.
