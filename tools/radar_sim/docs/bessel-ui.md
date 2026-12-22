# Using Bessel Analysis

Start the desktop simulator with `run.bat` and select **Bessel Analysis**. The left controls still describe the physical target, radar and receiver. The animated target stays at the upper right. Select a row under the animation to inspect that estimator.

## Try the hypothesis first

1. Select **Analytical**, check **Oracle**, and set **Reference** to **Theoretical**. Leave the analytical profile on **Uniform**, one blade, with **Total** scattering strength. This gives an ideal coherent radial blade with harmonic magnitudes |B(n,β)| / β.
2. Enable **Uniform blade**, **Airy approx.** and **Scaled edge**. The lower plot now shows (n−β) / β^(1/3) horizontally and amplitude divided by the selected interior level vertically. The expected asymptotic crossing is at x = 0, y = ⅓. Try changing diameter. There is rarely a measurement exactly at x = 0.
3. Choose **Median**, then compare **Analytical real** while varying the receiver phase. Watch for missing or alternating harmonics. The real mixer combines contributions from both signs of the complex spectrum.
4. Select **ADC** to return to the geometric target and receiver. Clear **Oracle**. Now the extraction has to find a line spacing. With **N** set to **Auto**, open **Lattice & references** to see which rotation rates the spacing could represent. An apparently good fit can give the wrong RPM or tip speed.

**Oracle** supplies known rotation and symmetry. On ideal sources it uses Fourier coefficients directly. ADC and analog observations still go through the selected finite-frame measurement. In blind mode, the truth markers, normalized order axes, error columns and true-edge ratios are display and scoring aids. **Assumed IMU** in Settings is the angle supplied to the estimator. Its default of zero leaves projected speed unchanged. Physical elevation is independent.

## Reading the plots

### Bessel Analysis ×2

Set spacing, period count, padding and fundamental subtraction on **Window FFTs ×2**. **Bessel Analysis ×2** shares its first-window position and the resulting complex FFTs. You can open the analysis directly with the two-period defaults. Auto spacing still comes from the capture's measured comb. If that fails, set a manual spacing on **Window FFTs ×2**.

Each colored button shows the selected method's estimate for one of the three overlapping windows. Click it to inspect that window's harmonics, fit, residuals and other methods. The three FFT checkboxes control visibility independently. The Bessel plot uses two-sided Fourier magnitudes, so a real tone has half the peak voltage shown on Window FFTs ×2. All three fits use the same spacing. Zero padding makes the plot denser without improving resolution. Very short windows can give an indeterminate result.

The only extraction choices here are **Peak interpolation** and **FFT bin**. The analytical curves are visual references. The full-record ADC spectrum and exact oracle coefficients never supply amplitudes to these fits. **CSV + JSON** exports the selected window, including settings for replay. **All windows → Run sweep** fits each complete window once. Click a plotted result to revisit that FFT. Overlapping windows share samples, so the readings are correlated.

### Spectrum controls

- Drag to pan, scroll to zoom, hover over data to inspect it. **Zoom to edge** applies the lower plot's frequency interval to the main spectrum. **Negative orders** includes the opposite side of the spectrum. DC is omitted from the plot and included in the coefficients table.
- Cyan circles are observed harmonics. Open pink diamonds are discrete predictions. The dotted line shows the crossing interpolation. A dashed fit guide connects predictions over the fitted interval or shows the continuous empirical fit. Only the circles represent measurements on the selected lattice.
- The dashed white line marks β times the actual rotation frequency. A separate dotted white line appears when the exact geometric path limit differs. Bracketing markers use the closest measured lines above twice the estimated floor on either side of the far-field edge.
- IF and ADC traces are Fourier magnitudes in volts. A real cosine of 1 V peak contributes 0.5 V at each sign. The original Spectrum tab shows real tones in peak volts. Complex field and ideal blade traces use their own scattering units. The overlays share a vertical axis, with no per-trace peak rescaling.
- Power here means |C|². Normalized plots divide amplitude by one common reference before squaring or taking dB. A ⅓ amplitude crossing appears at 1/9 normalized power or −9.5424 dB. Changing the display never changes a fit.
- **Settings** changes the assumed model, reference and fit options. Choose **Manual** and drag the shaded band on the main plot to set a fixed Hz interval. Individual reset arrows restore defaults. The profile controls describe an independent analytical target. **Sampled blade** always uses a uniform radial midpoint sum.

## What counts as evidence?

**Extraction VALID** means a lattice was obtained. Check the selected estimator separately. Asterisks mark rejected candidates. Inspect **Residuals & cost** for competing minima, systematic residuals and sensitivity to changing the fitting region. Confidence and uncertainty are conditional on the model and candidate lattice. They have no real-world calibration.

**Lattice & references** measures each edge ratio by interpolating the observed magnitude at the true edge, then dividing by the indicated reference. The theoretical reference needs compatible oracle data. Mean, median, trimmed mean and percentile operate on a fraction of the detected edge frequency. Local uses up to four preceding lines. Scale uses the Bessel fit. Upper extrapolates a robust line through local upper quartiles. Manual uses the median in the dragged interval. Missing data appear as dashes.

**Bessel & Airy** compares B(n,n) with ⅓ and independent quadrature. The lower plot compares local Airy error at five carrier frequencies for the current radius and elevation. **Tails** repeats the geometric simulation with finer angular, mesh and ADC sampling in turn. A persistent tail can come from the scattering model itself.

## Repeating a case

Open **One-Third Rule Sweep**, select a preset and use **Run sweep**. Click an individual curve point, heatmap cell or waterfall row to load that case into **Edge**. The original sweep stays available. **Export sweep** saves the study. The upper **CSV + JSON** button saves the current analysis to a chosen folder. Use **Export PNG** for screenshots or choose an individual plot and select SVG in the save dialog.
