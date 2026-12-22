# One-Third Rule Sweep

Open **Bessel Analysis → One-Third Rule Sweep**. Experiments start from a snapshot of the left controls and the Bessel settings, using frame zero. Run **geometry** for the full 101-point experiment with the current receiver. The default receiver bypasses quantization, filtering and clipping. To model the handheld capture, select the practical real receiver, 30,000 samples/s and 4,096 samples. A changing angle in the scene never silently updates the assumed IMU correction.

**Quick grid** thins the tooth, alignment and phase grids. **Fine ratios** evaluates thresholds every 0.001 from 0.01 to 0.99. The normal search uses 0.01 steps. Both include exactly ⅓. Most jobs finish much faster than the initial 150 ms/case allowance. The running estimate uses actual throughput. Cancel after any case to save the completed portion with **Export sweep**. On large jobs allow time for the current angular table and summary statistics to finish.

## What to run

| Preset | Experiment |
|---|---|
| geometry | Tooth fraction 0 to 100% by 1%. At startup this is 10.525 GHz, 250 MPH, 150 × 25 mm, two teeth. |
| grid | Select two different axes. Leave value boxes empty for the supplied grids. Type comma-separated numbers in the displayed units to restrict numeric axes. |
| reference | Seven controlled 250 MPH cases from one point through the full bar and 30 kS/s ADC. |
| disk | Smooth disk, rough disk, marker, diffuse material and a 1% tooth. |
| phase / range | 0 to 360° in 5° steps, or one round-trip phase cycle obtained by increasing range 0 to λ/2. |
| alignment | Uniform blades, known spacing, β = 20 to 60 by 0.05 with N = 1 to 4. Quick uses steps of 1. The standalone alignment benchmark skips rendering physical fields. |
| frequency | Five carriers. Fixed ADC, widened ADC, known complex physical geometry and known uniform-blade coefficients. |
| windows | 256 to 16,384 samples at the current rate, all seven windows. Set Kaiser β on Capture & FFT. |
| turns | Four extraction methods over 0.5 to 20 nominal turns. Known spacing isolates amplitude errors. The record length rounds to whole samples. |
| noise | Choose 10, 100 or 1,000 realizations per SNR and a subset of disturbances in Randomize. Practical ADC enabled. |
| safety | Eleven speeds including the limit and ±1 and ±2 MPH. The pass boundary includes equality. |
| ablation | Twelve controlled stages described in the [report](bessel-report.md). Use a fresh default scene to reproduce the study. |
| holdout | Vary the selected holdout group against tooth fraction. Each selected group is left out in turn during calibration. |
| profiles | Known spacing, ideal analytical source, twelve radial and point models. |
| receiver | Compare ideal, high-pass or low-pass bypass, analog, ADC, I/Q, reduced resolution, noise, overload and DC retention. |

For **grid**, choose Tooth % versus Diameter mm, Width mm, Teeth, Roughness mm, Diffuse RMS, Elevation deg, Range m or Phase deg. Try Diameter mm versus Carrier GHz or Speed mph. Different widths can be impossible at small diameters. The drawn bar has corners on the swept circle and must fit its sector. N = 3, 5 and 6 use the same rotated rectangle construction as the cross. A physically impossible cell is recorded as INFEASIBLE with the error message. It contributes to neither acceptance nor rejection counts.

For **frequency**, the fixed instrument uses a real receiver at 30 kS/s, 4,096 samples and the configured filters. The default low-pass corner is 14 kHz. Internal integration oversampling can increase to resolve the incoming field before filtering. The wide instrument multiplies rate, FFT size and low-pass corner by ceil(carrier / 10.525 GHz), keeping duration fixed. This targets the reference 250 MPH experiment. Check the exported bandwidth flags when changing speed or filters. The physical mesh interval is at most λ/10 and angular count at least the phase-step recommendation. The fixed receiver and wide receiver use identical scattering tables. A filter flag is a diagnostic, not an estimator input.

## Reading results

**Comparison** plots individual measurements. Choose **Edge / reference** to see the forward ratio at the simulated edge. That value uses linear interpolation between measured magnitudes, and is undefined outside their span. It may be available even for a clipped capture. **Estimate**, **Signed error**, **Absolute error** and **Relative error** show the inverse problem. A speed comes from a measured edge, nominal carrier and optional operator-supplied angle. Speed error means estimated minus physical speed. Set Compare off for a single method. Click a plotted observation to load it into the main simulator.

**Heatmap** uses equal-width categorical cells labeled with physical values. Signed errors center on zero. Edge / reference centers on ⅓. Gray means missing data or a rejected estimate. Failure and false-valid maps show individual indicators. Group scores give rates. **Waterfall** uses the selected source's nonnegative finite FFT magnitude, interpolated onto a fixed 0–500 MPH display grid, with the true speed and accepted edge overlaid. It has linear and dB views. The full frequency range remains in the case export. Click a heatmap cell or waterfall row to restore its SI inputs.

**Fractional alignment** plots the selected metric against frac(β/N). **Threshold search** scans linear-amplitude fractions. Turn off Compare to see group optima. **Ratio distribution** and **Ratio statistics** describe the forward ratios. **Threshold optima** separates exploratory fits from held-out scores. **Scores** summarizes every estimator and **Group scores** groups by the second axis, or by SNR for noise trials. **Coverage tradeoff** changes the minimum accepted confidence in 0.05 steps. Conventional detectors have binary confidence only. A summary point aggregates many cases, so it has no unique scene to restore.

## Headless workflow

From the simulator directory on Windows, after running setup once

~~~bat
run.bat bessel-validate
run.bat bessel-sweep --preset geometry --esp32 --output out/adc
run.bat bessel-sweep --preset frequency --output out/carriers
run.bat bessel-sweep --preset grid --x "Tooth %" --y Teeth --holdout Teeth --quick --output out/counts
run.bat bessel-sweep --preset grid --x "Diameter mm" --xs 100,150,200 --y "Speed mph" --ys 249,250,251 --output out/limits
run.bat bessel-sweep --preset alignment --quick --output out/align
run.bat bessel-sweep --preset noise --esp32 --seed 42 --repeats 10 --random "Mixer phase" "Start angle" "ADC noise" --output out/noise
run.bat bessel-replay --input out/adc/study.json --index 50 --output out/inspect
run.bat bessel-sweep --input out/inspect/config.json --preset phase --output out/rephase
~~~

Use a separate output directory for each run. The zero-based index is the id in cases.csv. An exported study includes complete per-case settings, even when the numerical editors show fewer digits. Replay restores the realized noise level and seed without drawing them again. The report suite uses fixed comparison inputs. All other presets accept a saved scene as their starting point. Run `run.bat bessel-sweep --help` for flags. The original --validate, --sweep and --benchmark entry points remain available.

## Measurement and export conventions

- **study.json** contains the plan, case inputs, software versions, Git HEAD when available, timing and partial flag. Local edits can differ from HEAD. **cases.csv** contains simulation truth, reference amplitudes, forward ratios, bandwidth flags, duration, estimated lattice diagnostics and power. SI by default, with explicit MHz/GHz, mm, degrees and MPH where named. Phase is in degrees, resolution is native Hz per FFT bin, stability is the fractional change in spacing between neighboring frames. A missing stability means there was no second usable frame.
- **estimates.csv** keeps rejected candidates and reasons. Use the valid column before plotting speeds. Candidate values stay available for diagnosis. **summary.csv**, **grouped.csv**, **thresholds.csv**, **coverage.csv**, **optima.csv** and **distribution.csv** contain aggregate statistics when defined. **grid_*.csv** holds common matrices, with the method-specific matrices using Bessel. **waterfall.csv** is in case order. Click and export a case to get the full-resolution spectrum, signed coefficients, harmonics, selected fit indices, costs, normalizers and lattice alternatives.
- Magnitudes are two-sided Fourier coefficients. Analog and ADC units are volts. The physical and analytical fields each have their own arbitrary scale. Power uses the squared magnitude, adding the negative partner for interior real FFT bins. The integrated AC energy estimate multiplies summed tone power by displayed frequency spacing / ENBW and capture duration, in signal units squared times seconds. DC is excluded. Out-of-band power uses |frequency| above the theoretical far-field edge. The exact numerical ray ceiling is recorded separately.
- The blind comb detector searches peak spacings and their divisors, refines them against a zero-origin lattice and rejects inconsistent or unstable combs. On that lattice the auto fit compares six N values using the valid Bessel fit with lowest RMS. Similar residuals with materially different edge predictions trigger ambiguity. A low residual gives no guarantee that N or the underlying rotor is correct. Oracle uses the known lattice and, for periodic pre-instrument sources, exact coefficients. Under acceleration the periodic reference freezes at the initial rate.
- Direct DFT evaluates off-grid harmonics with a chirp Z transform and coherent gain correction. Peak interpolation uses log magnitude and center-referenced phase. The FFT bin option intentionally retains the raw bin phase as a baseline. Joint least squares solves for DC and signed tones on the full unwindowed record using a Toeplitz system, capped at 256 positive orders. Other methods cap at 2,048 lines. Ordinary extraction requires separation of at least a half main lobe. Padding changes interpolation density only. The spacing uncertainty comes from residuals of matched lines, conditional on the selected lattice.
- **False valid** means accepted with absolute error over 3 MPH. **Dangerous** counts accepted underestimates by more than 3 MPH. These and the pass/fail fractions use all feasible attempts as denominator. The columns above3, above5 and above10 divide by accepted attempts. An indeterminate reading is neither a pass nor a fail. Empty accepted populations have undefined error. Confidence and local uncertainty are model-based diagnostics.
- A threshold's score is MAE among accepted estimates. To avoid selecting an isolated lucky case, a candidate must retain at least 90% of the largest coverage on the calibration set. Held-out rows calibrate on the complement of a whole diameter, family, surface seed, tooth count or carrier group. The individual optimum and exploratory group optima use truth and must never be treated as blind predictions.
- Noise trials derive independent streams from master seed, SNR index, trial index and disturbance identity. Signal RMS is the standard deviation of the clean mixer waveform before filtering at unit gain, divided by √2 for I/Q. Injected per-channel noise RMS in the nominal ADC Nyquist band is signal RMS × 10^(−SNR/20). Existing broadband variance adds in quadrature. Gain, anti-alias filtering, clipping and quantization follow. The fitted edge SNR is local and uses the measured spectral floor. Leaving ADC noise unchecked retains the configured noise and removes the nominal SNR intervention.
- The stress test also varies range ±5%, gain ×0.5–1.5, bias ±15% of full scale, saturation gain ×1–12, roughness realization, specular coefficient ×0.5–1.5, diffuse RMS 0–0.25, a narrowband tone, broadband noise, speed ±1%, acceleration ±20 rad/s², start angle and mixer phase over a turn, and elevation ±0.035 radians. These uniform ranges are experimental choices. The speed label under acceleration is the initial tip speed. The truth-independent estimator sees the changing waveform.
