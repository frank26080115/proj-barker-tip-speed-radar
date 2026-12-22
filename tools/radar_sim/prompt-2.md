Extend the existing BARKER CW Doppler radar simulator with a comprehensive
Bessel-function-based spectral edge analysis and tip speed estimation
research tool.

This is an extension of the existing simulator. Inspect the existing
architecture, physical scattering model, signal generation pipeline,
FFT processing, estimator implementations, UI framework, configuration
management, and validation infrastructure before implementing anything.

Preserve all existing functionality and estimators.

The purpose of this work is to investigate whether the mathematical
structure of rotational micro-Doppler spectra can be exploited to obtain
an accurate estimate of maximum physical tangential velocity, especially
when the spectral content extends beyond the theoretical maximum
instantaneous Doppler frequency.

This is a scientific investigation. Do not assume the proposed theory is
correct. Implement the mathematics faithfully, identify its limitations,
and provide tools that can demonstrate when and why it fails.

The simulator should help us discover an algorithm suitable for eventual
implementation on an ESP32-based handheld radar instrument.

======================================================================
1. BACKGROUND AND MOTIVATION
======================================================================

The physical instrument uses an HB100 continuous-wave Doppler radar module
operating at approximately 10.525 GHz.

Its intended application is measurement of the tip speed of rotating
combat robotics weapons.

Typical targets include:

- Single-tooth disks
- Two-tooth disks
- Multi-tooth disks
- Rectangular spinning bars
- Asymmetric spinning bars
- Nearly circular disks
- Weapons with very small protruding teeth
- Weapons with substantial central hubs
- Highly reflective machined metal surfaces
- Rough or damaged metal surfaces

The instrument ideally should measure the maximum tangential speed without
requiring the operator to supply:

- Weapon diameter
- Weapon RPM
- Tooth count
- Physical weapon geometry
- Estimated speed

The instrument may have access to viewing angle information from an IMU.
Treat this separately from the physical signal processing problem.

The existing simulator has demonstrated several difficulties:

- The strongest spectral component often corresponds to a velocity much
  lower than the tip speed.
- The fastest portion of a weapon may have very little scattering area.
- Large portions of the weapon contribute lower apparent velocities.
- Coherent interference changes the observed spectral envelope.
- Spectral components can exist above the maximum instantaneous physical
  Doppler frequency.
- A simple highest-frequency-above-threshold estimator overestimates.
- A power percentile estimator can underestimate.
- The location of the useful spectral edge appears easier to identify
  when viewing linear magnitude than logarithmic magnitude.
- In some simulations, the theoretical tip Doppler frequency appears to
  intersect the falling spectral envelope at approximately one-third of
  the apparent interior amplitude.

We want to investigate whether this final observation has a mathematical
basis in the Bessel function representation of rotational Doppler returns.

Do not hardcode a conclusion.

======================================================================
2. THEORETICAL FOUNDATION
======================================================================

Use the following physical constants and definitions.

c = 299792458 m/s

fc = radar carrier frequency in Hz
lambda = c / fc

R = maximum physical rotation radius in meters

fr = mechanical rotation frequency in Hz

omega = 2*pi*fr

v_tip = omega*R

alpha = angle between the radar line of sight and the plane of rotation

Define alpha = 0 degrees when the radar views the rotor edge-on and
maximum projected radial velocity is available.

projection = abs(cos(alpha))

v_projected = v_tip*projection

fd_max = 2*v_projected/lambda

beta = 4*pi*R*projection/lambda

Therefore:

fd_max = beta*fr

The dimensionless modulation index beta is also the theoretical harmonic
order at which the maximum instantaneous Doppler frequency occurs.

Keep the following quantities distinct throughout the implementation:

- Physical tip speed
- Maximum projected tip speed
- Maximum instantaneous physical Doppler frequency
- Highest observable harmonic frequency
- Estimated spectral edge frequency
- Mechanical rotation frequency
- Blade passage frequency
- Harmonic spacing of the observed spectrum

They are related but are not interchangeable.

Use double precision floating point for analytical calculations.

======================================================================
3. ANALYTICAL MODEL A: SINGLE ISOTROPIC POINT SCATTERER
======================================================================

Implement an ideal rotating point scatterer at radius R.

Assume:

- Far-field approximation
- Constant complex scattering coefficient
- Constant radar illumination
- No occlusion
- No directional scattering
- No multipath
- No noise
- No amplitude modulation other than explicitly requested effects

The complex baseband return is:

s(t) = A * exp(j*(phi0 + beta*cos(omega*t + theta0)))

Using the Jacobi-Anger expansion:

exp(j*beta*cos(theta))
    = sum over integer n of:
      j^n * J_n(beta) * exp(j*n*theta)

Therefore the complex Fourier coefficient is:

C_n = A * exp(j*phi0) * j^n * J_n(beta)
      * exp(j*n*theta0)

Where J_n is the Bessel function of the first kind.

Implement this using scipy.special.jv or an equivalent established
numerical implementation.

Calculate and expose:

- Signed Bessel coefficient
- Complex Fourier coefficient
- Linear magnitude
- Linear power
- Magnitude in dB
- Harmonic frequency
- Equivalent apparent velocity

Support positive and negative harmonic orders.

Demonstrate that the spectrum extends beyond harmonic order beta despite
the instantaneous Doppler frequency never exceeding beta*fr.

Do not interpret harmonics above beta as physical points moving faster
than the tip.

Provide a numerical time-domain reference by directly generating the
complex return over exactly one rotation and computing its Fourier series.

Compare this with the analytical result.

These should agree to numerical precision when sufficiently sampled.

Include a convergence test that increases angular sampling density and
checks for circular aliasing of higher harmonics.

======================================================================
4. ANALYTICAL MODEL B: MULTIPLE POINT SCATTERERS
======================================================================

Extend Model A to support N point scatterers equally spaced around the
rotation axis.

Initially all point scatterers should have identical amplitude and radius.

The coefficient becomes:

C_n = j^n * J_n(beta)
      * sum over k of:
        A_k * exp(j*n*theta_k)

For identical scatterers at equal angular spacing, only harmonic orders
that are multiples of N survive.

Implement and verify this cancellation.

Support optional:

- Unequal scatterer amplitudes
- Unequal radii
- Angular position perturbations
- Individual constant scattering phase offsets

Use this model to investigate:

- Missing harmonics
- Symmetry breaking
- Harmonic spacing ambiguity
- Effects of asymmetric teeth
- Difference between RPM and blade passage frequency

For a perfectly symmetrical two-point rotor, explicitly demonstrate that
odd harmonic orders vanish in the ideal complex spectrum.

======================================================================
5. ANALYTICAL MODEL C: UNIFORMLY SCATTERING RADIAL BLADE
======================================================================

Implement an ideal infinitesimally thin radial blade extending from radius
zero to radius R.

Assume a uniform coherent scattering coefficient per unit radial length.

The complex return is the coherent integral:

s(theta) = integral from 0 to R of:
           exp(j*k*r*cos(theta)) dr

where:

k = 4*pi*projection/lambda

The Fourier coefficients are proportional to:

C_n = j^n * integral from 0 to R of J_n(k*r) dr

Substituting x = k*r:

C_n = (j^n/k) * integral from 0 to beta of J_n(x) dx

Define the dimensionless integrated Bessel function:

B(n,beta) = integral from 0 to beta of J_n(x) dx

This is the primary analytical model for the proposed estimator.

Be careful about normalization.

For example:

- Unit scattering amplitude per meter produces a factor of 1/k.
- Unit total blade scattering amplitude produces a factor of 1/beta.
- The dimensionless B(n,beta) has its own useful normalization.

Expose all relevant normalization choices and document their meaning.

Do not normalize every individual spectrum by its maximum unless the
user explicitly selects this display mode.

For the ideal uniform blade, implement an independent time-domain
reference using the closed-form radial integral.

For q = beta*cos(theta):

s_normalized(theta) = exp(j*q/2) * sinc(q/2)

Here sinc(x) means sin(x)/x.

Remember that numpy.sinc uses sin(pi*x)/(pi*x).

Handle q near zero using a numerically stable implementation.

Validate the integrated Bessel coefficients against the Fourier
coefficients obtained from this closed-form time-domain model.

Support N equally spaced identical radial blades, including the harmonic
cancellation described in Model B.

======================================================================
6. ANALYTICAL MODEL D: NONUNIFORM RADIAL SCATTERING
======================================================================

Extend the uniform blade model to allow:

C_n = j^n * integral from 0 to R of:
      w(r) * J_n(k*r) dr

Use normalized radial position:

u = r/R

Implement configurable radial weighting functions.

At minimum:

1. Uniform
   w(u) = 1

2. Linearly increasing
   w(u) = u

3. Quadratically increasing
   w(u) = u^2

4. Linearly decreasing
   w(u) = 1-u

5. Power law
   w(u) = u^p

6. Hub-dominated
   Large central scattering contribution with weaker outer blade

7. Tip-dominated
   Stronger scattering close to u=1

8. Outer segment only
   w(u) = 0 below a selectable inner radius
   w(u) = 1 above that radius

9. Piecewise radial profile
   User configurable radial regions and scattering strengths

10. Uniform coherent blade plus a concentrated point reflector at the tip

11. Random coherent scattering
    Fixed random complex scattering coefficients associated with
    physical radial positions

For random scattering, maintain a fixed realization throughout each
rotation. Do not independently redraw scattering coefficients at every
angular sample.

Provide repeatable random seeds.

Distinguish coherent summation of complex fields from incoherent
summation of powers.

Optionally support an incoherent reference model:

P_n = integral of w_power(r)*J_n(k*r)^2 dr

This is useful for comparing fully coherent and decorrelated scattering.

Clearly label which physical assumptions each model makes.

======================================================================
7. ANALYTICAL MODEL E: EXISTING GEOMETRY SIMULATOR
======================================================================

Integrate the existing physical geometry-based scattering model into this
analysis without replacing or silently modifying it.

Use the existing models of:

- Weapon shape
- Diameter
- Tooth fraction
- Bar width
- Tooth count
- Surface normals
- Surface visibility
- Specular reflection
- Diffuse scattering
- Roughness
- Distance-dependent phase
- Coherent field summation
- Receiver and mixer behavior
- ADC behavior
- Noise

Use the actual available parameters in the existing codebase.

If the existing geometry definition differs from the ideal radial models,
document that difference.

The purpose of including the existing model is to determine how well an
analytical radial blade model approximates a more physically complicated
target.

Do not use the geometry model's ground-truth properties in an estimator
unless explicitly running an oracle or diagnostic mode.

======================================================================
8. THE ONE-THIRD HYPOTHESIS
======================================================================

Investigate the following mathematical observation.

For positive integer harmonic order n:

B(n,beta) = integral from 0 to beta of J_n(x) dx

For fixed nonnegative integer n:

integral from 0 to infinity of J_n(x) dx = 1

Near the transition region x approximately equal to n, large-order
Bessel functions have an Airy-function asymptotic approximation.

For large n:

J_n(n + a*n^(1/3))
    approximately equals

(2^(1/3)/n^(1/3)) * Ai(-2^(1/3)*a)

Consequently, at beta=n:

integral from 0 to n of J_n(x) dx

approaches:

integral from 0 to infinity of Ai(t) dt = 1/3

This suggests that, under ideal conditions, the linear harmonic amplitude
at the maximum instantaneous physical Doppler frequency may approach
one-third of the normalized interior envelope amplitude.

Important:

This is an asymptotic prediction for a particular coherent scattering
model.

It is not automatically true for:

- Point scatterers
- Arbitrary finite-width bars
- Incoherent scatterers
- Surface scattering with changing visibility
- Directional specular scattering
- Arbitrary radial weighting functions
- Real-only mixer outputs
- Arbitrary FFT windows
- Noise-contaminated observations

Do not describe one-third as a universal radar law.

Implement numerical verification of this asymptotic relationship for:

n = 1 through 1000

or as high as practical with reliable numerical accuracy.

Plot:

- B(n,n)
- B(n,n) minus 1/3
- Absolute error from 1/3
- Relative error from 1/3
- Error versus n on logarithmic axes

Provide a table of representative numerical values.

Explicitly verify the integral against scipy.integrate.quad or another
high-accuracy reference implementation.

Do not use the asymptotic approximation itself as the numerical ground
truth.

======================================================================
9. AIRY TRANSITION APPROXIMATION
======================================================================

Implement an optional approximate edge model based on the integrated
Airy function.

Near the transition region:

B(n,beta) approximately equals

integral from z to infinity of Ai(t) dt

where:

z = 2^(1/3)*(n-beta)/beta^(1/3)

This is a leading-order local approximation.

Verify the sign, scaling, and normalization against the exact integrated
Bessel model.

The approximation should produce approximately one-third at n=beta.

Its characteristic transition width in harmonic order should scale as:

Delta_n proportional to beta^(1/3)

Its fractional transition width should scale as:

Delta_n/beta proportional to beta^(-2/3)

Investigate whether this approximation is accurate enough for:

- The HB100 at 10.525 GHz
- 24.125 GHz radar
- 60 GHz radar
- 77 GHz radar
- 122 GHz radar

Do not extrapolate the Airy approximation across the entire interior
spectrum without evaluating its error.

Expose approximation error plots over a range of beta values.

The motivation is that an Airy-based lookup table or compact empirical
approximation may eventually be practical on an ESP32.

======================================================================
10. NUMERICAL IMPLEMENTATION AND PERFORMANCE
======================================================================

The exact integrated Bessel function can be expensive to evaluate during
interactive optimization and large parameter sweeps.

Implement a reliable, efficient numerical architecture.

Possible strategies include:

- Vectorized scipy.special.jv
- Fixed-order Gauss-Legendre quadrature
- Adaptive quadrature for reference calculations
- Precomputed cumulative integrals
- Cached coefficient arrays
- Interpolation in beta for each integer harmonic order
- Lookup tables
- Independent FFT-based coefficient generation using the analytical
  time-domain return

Choose appropriate strategies after profiling.

For high harmonic orders and large beta, check convergence carefully.

Avoid silent numerical errors caused by oscillatory integrands.

Maintain a high-accuracy reference implementation separate from any
optimized implementation.

Provide explicit tests comparing optimized and reference calculations.

Cache results using all parameters that affect the result.

The UI should remain responsive while expensive calculations run.

Use background workers, cancellation, progress reporting, and debounced
parameter changes where appropriate in the current application framework.

Do not perform expensive full sweeps synchronously on the UI thread.

======================================================================
11. COMPLEX RETURN VERSUS REAL MIXER OUTPUT
======================================================================

This is an especially important part of the investigation.

The HB100 supplies a single real IF output rather than a complete
quadrature I/Q measurement.

The ideal complex spectral coefficient C_n does not generally have the
same magnitude as the coefficient observed after real-only mixing.

For a complex return s(t) with Fourier coefficients C_n, define:

y(t) = Re{exp(j*phi)*s(t)}

The resulting Fourier coefficients are:

Y_n = 0.5 * (
        exp(j*phi)*C_n
        + exp(-j*phi)*conj(C_-n)
      )

Implement this relationship analytically and verify it against direct
time-domain real mixing.

Investigate how the following affect the apparent spectral envelope:

- Initial propagation phase
- Receiver reference phase
- Small changes in target distance
- Single-channel real mixing
- Ideal complex I/Q mixing
- DC removal
- AC coupling
- Amplifier bandwidth
- ADC sampling
- ADC clipping
- ADC quantization
- Additive noise

In particular, investigate whether changing the target range by a
fraction of a radar wavelength causes substantial changes in harmonic
amplitudes or alternating harmonic suppression.

Include a phase sweep from 0 to 360 degrees.

Include a physical range sweep covering at least one full round-trip
phase cycle.

At 10.525 GHz this corresponds to approximately 14.24 mm of physical
range change.

Do not assume that measuring a real signal simply divides the complex
spectrum amplitude by two.

Allow the user to switch among:

- Ideal complex field spectrum
- Ideal real mixer spectrum
- Actual simulated analog IF spectrum
- Actual simulated ADC spectrum

All four should be comparable in the same analysis view.

======================================================================
12. DISTINGUISH FOUR SOURCES OF SPECTRAL TAILS
======================================================================

Provide diagnostic tools to distinguish:

A. Intrinsic Bessel sidebands

These exist even for a noiseless rotating point reflector and can extend
beyond the maximum instantaneous Doppler frequency.

B. Amplitude modulation and scattering effects

These include:

- Visibility changes
- Surface normal changes
- Specular flashes
- Shadowing
- Coherent interference
- Abrupt scattering transitions

C. Signal processing artifacts

These include:

- Finite FFT window leakage
- Window function main-lobe width
- Noninteger number of revolutions per capture
- Frequency interpolation errors
- Temporal aliasing
- Angular discretization
- Mesh discretization
- Insufficient interpolation resolution

D. Instrument effects

These include:

- Noise
- Clipping
- Nonlinearities
- Analog filters
- ADC characteristics
- External interference

Allow the user to progressively enable these effects and observe how
the spectral edge changes.

Include convergence diagnostics to determine whether high-frequency
components disappear when angular resolution, mesh resolution, and ADC
sampling frequency are increased.

Ensure that sharp visibility transitions in the existing geometric model
are identified as a potential source of artificial high-frequency energy.

======================================================================
13. NEW UI TAB: BESSEL ANALYSIS
======================================================================

Add a new top-level tab named:

Bessel Analysis

Preserve the existing visual theme, typography, colors, and dark
background.

Retain the existing target configuration controls and animated geometry
preview where practical.

The new tab should support interactive comparison between analytical
models and the simulated measurement.

Suggested layout:

Top row:

- Main spectrum plot occupying most of the available width
- Numerical fit results and model selection controls

Middle row:

- Magnified spectral edge
- Fit residuals
- Harmonic amplitude comparison

Bottom row:

- Bessel transition diagnostic
- Estimated speed comparison
- Confidence and identifiability diagnostics

Adapt the layout to the existing framework and screen dimensions.

Prioritize useful plot size and legibility over fitting every possible
plot on one screen.

Use sub-tabs or collapsible diagnostic panels if necessary.

======================================================================
14. MAIN SPECTRUM PLOT
======================================================================

The primary plot should support the following horizontal axes:

- Frequency in Hz
- Frequency in kHz
- Equivalent velocity in m/s
- Equivalent velocity in MPH
- Equivalent velocity in km/h
- Mechanical harmonic order n
- Normalized harmonic order n/beta

Support vertical axes:

- Linear amplitude
- Linear power
- Magnitude in dB
- Normalized linear amplitude
- Normalized linear power

Default to LINEAR AMPLITUDE.

The user has specifically observed that the falling edge is easier to
interpret in linear amplitude.

Provide independently selectable overlays for:

- Existing simulated ADC FFT
- Ideal complex spectrum
- Ideal real mixer spectrum
- Single-point Bessel model
- Integrated uniform blade Bessel model
- Weighted blade model
- Airy approximation
- Best-fit analytical envelope
- Measured harmonic peak amplitudes
- Estimated noise floor
- Estimated interior amplitude
- One-third horizontal threshold
- Conventional detection threshold
- True maximum Doppler frequency
- One-third crossing estimate
- Bessel fit estimate
- Airy fit estimate
- Existing estimator outputs

Use distinct colors and line styles.

Suggested colors:

- Measured spectrum: cyan
- Analytical reference: gold
- Fitted model: magenta
- True physical edge: white dashed
- One-third threshold: green dashed
- Estimated edge: bright green
- Noise floor: muted gray
- Residual or failure indication: orange/red

Provide a legend with interactive visibility toggles.

Show data tooltips on hover.

Allow zooming and panning.

Include a button to automatically zoom to the falling spectral edge.

======================================================================
15. MAGNIFIED EDGE PLOT
======================================================================

This is one of the most important plots.

Display the region surrounding the expected or estimated spectral edge.

Show actual harmonic measurements as distinct markers.

Do not visually imply that the region between two harmonics was directly
measured.

Use separate display styles for:

- Measured harmonic amplitudes
- Interpolated empirical envelopes
- Analytical continuous-order diagnostic curves
- Predicted discrete harmonic amplitudes

Show the following annotations:

- True maximum Doppler frequency
- Nearest surviving harmonic below the true edge
- Nearest surviving harmonic above the true edge
- Estimated one-third crossing
- Estimated Bessel edge
- Estimated Airy edge
- Absolute speed error
- Relative speed error
- Harmonic spacing expressed in equivalent MPH

Provide an optional normalized plot in which:

x = (n-beta)/beta^(1/3)

y = amplitude / estimated interior amplitude

This should allow comparison of the shapes of the falling edges for
different weapon diameters and radar frequencies.

======================================================================
16. AMPLITUDE NORMALIZATION
======================================================================

The phrase "one-third of the amplitude" is ambiguous.

Implement multiple independent normalization strategies.

At minimum:

A. Theoretical uniform blade normalization

Only available for compatible analytical models.

B. Maximum harmonic amplitude

Useful as a comparison, but potentially biased by isolated strong peaks.

C. Interior mean amplitude

Mean of selected harmonic magnitudes within a configurable interior band.

D. Interior median amplitude

More robust to isolated strong peaks.

E. Trimmed mean amplitude

Discard a configurable fraction of highest and lowest amplitudes.

F. Interior percentile amplitude

Configurable percentile.

G. Local envelope normalization

Estimate the interior level from several harmonics immediately before
the falling edge.

H. Robust fitted scale factor

Estimate the amplitude scale simultaneously with the Bessel model.

I. Robust upper-envelope fit

Fit the upper portion of the harmonic amplitude envelope while reducing
sensitivity to deep coherent cancellation nulls.

J. User-selected manual normalization region

Allow the user to drag a region on the plot and calculate its statistics.

Keep all normalization definitions explicit and reproducible.

For each normalization strategy, display the resulting value of:

A_edge / A_reference

When running diagnostic analysis where true speed is known, calculate
this ratio at the true maximum Doppler frequency.

When running blind estimation, calculate the reference without accessing
true speed.

Do not confuse one-third linear amplitude with one-third power.

One-third amplitude is equivalent to:

- 0.333333 linear magnitude
- 0.111111 linear power
- Approximately -9.5424 dB

======================================================================
17. HARMONIC EXTRACTION
======================================================================

Implement a robust harmonic extraction stage.

Support two main modes.

ORACLE MODE

Use known mechanical rotation frequency and known symmetry order.

This establishes the best achievable result under controlled conditions.

BLIND MODE

Estimate the harmonic structure from the measured waveform alone.

Possible techniques:

- Autocorrelation
- Cepstrum
- Harmonic summation
- Harmonic product spectrum
- Spectral peak spacing
- Robust linear regression of harmonic peak locations
- Periodicity estimation across multiple FFT windows

Do not equate the strongest low-frequency spectral component with
mechanical RPM without checking harmonic consistency.

Consider candidate symmetry orders:

N = 1 through 6

Consider missing harmonics and subharmonic ambiguities.

For every candidate:

- Estimate mechanical rotation frequency
- Estimate observable harmonic spacing
- Predict harmonic locations
- Determine which harmonics have supporting evidence
- Estimate the quality of the harmonic lattice

Improve amplitude estimation by evaluating the Fourier transform at
the estimated harmonic frequencies.

Possible implementations:

- Direct DFT
- Goertzel algorithm
- Complex sinusoidal least-squares fitting
- Joint multi-tone regression
- Window-corrected interpolated FFT

Account for coherent gain of the selected FFT window.

Avoid measuring the amplitude from the nearest FFT bin alone when the
frequency lies between bins.

If adjacent harmonics overlap substantially because of window width,
report insufficient resolution or use an appropriate joint fit.

Do not treat every FFT bin as an independent harmonic observation.

Provide a diagnostic view showing:

- Candidate fundamental frequencies
- Candidate harmonic spacings
- Harmonic alignment error
- Number of detected harmonics
- Number of missing harmonics
- Ambiguity between possible symmetry orders

======================================================================
18. ESTIMATOR 1: ONE-THIRD CROSSING
======================================================================

Implement a simple empirical estimator.

Its processing sequence should be approximately:

1. Obtain measured harmonic magnitudes.
2. Estimate the noise floor.
3. Identify a candidate falling spectral edge.
4. Estimate an interior amplitude reference.
5. Set a threshold of one-third of that reference.
6. Find the descending threshold crossing.
7. Interpolate between neighboring harmonic measurements.
8. Convert the estimated crossing frequency to projected velocity.
9. Apply viewing-angle compensation if requested.

Support configurable threshold ratios from 0.01 through 0.99.

Default to 1/3.

Support interpolation methods:

- Linear interpolation of amplitude
- Linear interpolation of power
- Linear interpolation of dB
- Monotonic cubic interpolation of amplitude
- Local linear regression
- Local monotonic regression

Support optional envelope processing:

- No smoothing
- Moving median
- Moving average
- Robust local regression
- Isotonic decreasing regression over the selected edge
- Savitzky-Golay smoothing where applicable

Avoid forcing the entire physical spectrum to be monotonic.

Some portions of the interior Bessel envelope naturally oscillate.

Do not automatically select the final downward crossing if a weak noise
peak or unrelated interferer occurs at a higher frequency.

Evaluate edge support using neighboring harmonics and the estimated
noise floor.

Return a structured estimate containing:

- Estimated Doppler frequency
- Estimated projected speed
- Estimated corrected tip speed
- Reference amplitude
- Threshold amplitude
- Selected harmonic indices
- Interpolation fraction
- Estimated uncertainty
- Validity status
- Failure reason

======================================================================
19. ESTIMATOR 2: EXACT INTEGRATED BESSEL FIT
======================================================================

Implement nonlinear fitting of the integrated Bessel model to measured
harmonic amplitudes.

For a trial modulation index beta, predict:

M_n = A * abs(B(n,beta))

where:

B(n,beta) = integral from 0 to beta of J_n(x) dx

A is an unknown amplitude scale factor.

For known harmonic symmetry, evaluate only physically permitted harmonic
orders.

Consider the following observation models:

1. Linear amplitude without noise

   predicted_n = A*abs(B(n,beta))

2. Approximate amplitude with noise floor

   predicted_n = sqrt((A*B(n,beta))^2 + sigma^2)

3. Power-domain model

   predicted_power_n = A^2 * B(n,beta)^2 + P_noise

4. Real mixer-aware model using the positive and negative complex
   coefficients and a nuisance phase parameter

5. Optional statistically motivated likelihood for noisy complex
   coefficients or magnitude measurements

Do not assume a constant additive magnitude floor is statistically exact.

Provide a selectable cost function:

- Ordinary least squares
- Weighted least squares
- Huber loss
- Soft-L1 loss
- Cauchy loss
- Relative error with bounded denominator
- Noise-aware negative log-likelihood if implemented

Fit at least the following parameters:

- beta
- Amplitude scale A

Optionally fit:

- Noise floor
- Receiver phase
- Radial weighting exponent
- Weak edge broadening
- Additional tip scatterer amplitude

Keep simple models available.

Do not allow excessive nuisance parameters to hide a poor physical fit.

For known rotation frequency:

fd_estimated = beta_estimated * fr

v_projected_estimated = lambda*fd_estimated/2

If angle compensation is enabled:

v_tip_estimated = v_projected_estimated/projection

For blind operation, evaluate candidate rotation frequencies and symmetry
orders obtained by the harmonic extraction stage.

Use physically reasonable broad bounds that do not depend on the true
target state.

Use a coarse global search followed by local refinement where necessary.

The fitting objective may have multiple local minima.

Expose:

- Best beta
- Best amplitude
- Best noise floor
- Best phase if applicable
- Cost at optimum
- Residual RMS
- Number of harmonics used
- Number of rejected outliers
- Speed estimate
- Candidate alternative minima
- Parameter uncertainty
- Model validity

Provide a cost-versus-beta plot.

This plot is extremely important for determining whether an apparent
solution is actually identifiable.

If several substantially different speeds produce almost equally good
fits, report ambiguity.

======================================================================
20. ESTIMATOR 3: AIRY EDGE FIT
======================================================================

Implement a simplified estimator using the integrated Airy transition.

Define:

F(z) = integral from z to infinity of Ai(t) dt

Use a model:

M(f) = A*abs(F((f-f_edge)/width))

Provide two fitting modes.

PHYSICALLY CONSTRAINED WIDTH

Derive the transition width from estimated mechanical frequency and
modulation index.

Use the scaling derived from the large-order Bessel approximation.

FREE WIDTH

Fit:

- Edge frequency
- Amplitude scale
- Transition width
- Optional noise floor

The free-width version is particularly interesting because it may work
without explicitly identifying RPM or tooth count.

Restrict fitting to an appropriate local transition region.

Do not fit the entire spectrum with the local Airy approximation.

Provide diagnostics for:

- Estimated transition width
- Expected physical transition width
- Width ratio
- Edge location
- Fit residual
- Parameter correlation
- Sensitivity to selected fitting region

Compare this estimator against the exact integrated Bessel fit.

======================================================================
21. ESTIMATOR 4: EMPIRICAL EDGE SHAPE FIT
======================================================================

Implement a purely empirical falling-edge estimator as a control experiment.

Possible models:

- Logistic function
- Generalized logistic function
- Complementary error function
- Monotonic spline
- Piecewise linear plateau and falling slope

The purpose is to determine whether the Bessel mathematics provides
meaningful improvement over a generic edge-shape fit.

For each empirical fit, define the reported edge using a configurable
fraction of fitted interior amplitude.

Default to one-third.

Fit using the same measured observations and comparable robust losses
as the Bessel and Airy estimators.

Avoid giving one estimator access to better ground-truth information
than another.

======================================================================
22. ESTIMATOR 5: COMPLEX COEFFICIENT FITTING
======================================================================

As an optional advanced research mode, investigate fitting coherent
complex harmonic coefficients instead of only magnitudes.

For ideal complex I/Q observations, fit:

C_n = A_complex * j^n * B(n,beta) * exp(j*n*theta0)

Include the known or estimated symmetry factor.

For a real-only measurement, use the correct real-mixer relationship.

Investigate whether the phases of the positive-frequency Fourier
coefficients of a real time series contain useful information for
estimating beta.

Account for the arbitrary time origin.

A time shift changes spectral phase linearly with harmonic order.

Include nuisance parameters for:

- Initial rotation angle
- Global propagation phase
- Amplitude
- Possible analog-filter phase response

This mode is exploratory.

Report whether the extra phase information improves performance or
makes the method excessively sensitive to scattering differences.

======================================================================
23. NEW UI TAB OR SUBTAB: ONE-THIRD RULE SWEEP
======================================================================

Implement a dedicated automated sweep tool.

Name it:

One-Third Rule Sweep

Make it accessible from the Bessel Analysis section.

The primary question is:

At the true maximum instantaneous Doppler frequency, what fraction of
the observed linear spectral envelope remains?

The secondary question is:

If we blindly assume the answer is one-third, how accurately can we
recover the true weapon tip speed?

For each simulation, record both:

A. Forward diagnostic

   What is the normalized amplitude at the known true edge?

B. Inverse estimation

   What is the estimated edge when a specified amplitude ratio is used?

Do not confuse these two experiments.

The forward diagnostic can use ground truth.

The inverse estimator must not use ground truth except for evaluating
its final error.

======================================================================
24. PRIMARY GEOMETRY SWEEP
======================================================================

Implement a default geometry sweep using the existing target definitions.

Default radar frequency:

10.525 GHz

Default physical tip speed:

250 MPH

Default weapon diameter:

150 mm

Default bar width:

25 mm

Default tooth count:

2

Default tooth fraction sweep:

0% to 100% inclusive in 1% increments.

Interpret tooth fraction using the existing simulator's geometry
definition.

Preserve the meaning of:

0% = smooth circular disk

100% = full bar or corresponding existing maximum-tooth geometry

For every tooth fraction calculate:

- Actual physical radius
- Mechanical rotation frequency
- Theoretical Doppler edge
- Theoretical modulation index
- Number of observable harmonics
- Total received signal energy
- Spectral energy below the true edge
- Spectral energy above the true edge
- Ratio of energy above the true edge
- Normalized amplitude at the true edge
- One-third crossing estimated speed
- Exact Bessel fit estimated speed
- Airy fit estimated speed
- Empirical edge fit estimated speed
- Existing estimator outputs
- Absolute speed error
- Relative speed error
- Validity
- Confidence
- Failure reason

Display the following plots:

PLOT A — Edge amplitude ratio versus tooth fraction

X axis: tooth fraction
Y axis: normalized amplitude at true edge

Include a horizontal reference line at 1/3.

Show separate series for each selected normalization method.

PLOT B — Estimated speed versus tooth fraction

X axis: tooth fraction
Y axis: estimated MPH

Show the true speed as a horizontal reference line.

Include all selected estimators.

PLOT C — Signed speed error versus tooth fraction

Positive means the estimate is faster than the actual speed.
Negative means the estimate is slower than the actual speed.

Include horizontal reference lines at:

- 0 MPH
- +/-1 MPH
- +/-3 MPH
- +/-5 MPH
- +/-10 MPH

PLOT D — Spectral energy beyond the physical edge

Show the fraction of total spectral power occurring above the maximum
instantaneous physical Doppler frequency.

PLOT E — Confidence and model fit quality

Include:

- Residual RMS
- Fit ambiguity
- Number of useful edge harmonics
- Measured SNR
- Validity status

PLOT F — Spectrum waterfall or heatmap

X axis: equivalent velocity
Y axis: tooth fraction
Color: spectral magnitude

Provide linear and dB modes.

Overlay the true speed and estimated edge curves.

This plot should make it visually obvious how the falling spectral
envelope develops as the geometry changes from disk to bar.

Allow clicking a point in any sweep plot to load that exact configuration
into the main simulator and Bessel Analysis view.

======================================================================
25. SMOOTH DISK NEGATIVE CONTROL
======================================================================

The 0% tooth case is a critically important negative control.

An ideal perfectly smooth, rotationally symmetric disk with uniform
scattering properties may produce no observable rotational modulation.

The fact that its material has high tangential velocity does not guarantee
that a conventional CW radar receives a measurable Doppler signature.

The estimator must be allowed to report:

- Unobservable target
- Insufficient signal
- Insufficient harmonic structure
- Ambiguous speed
- Model mismatch

Do not force a speed estimate of zero merely because the rotor is
unobservable.

Do not count an unobservable spinning disk as a valid zero-speed reading.

Compare:

- Perfectly smooth disk
- Smooth disk with fixed material roughness
- Smooth disk with one small reflective imperfection
- Smooth disk with varying surface scattering
- Disk with a very small protruding tooth

Check for numerical mesh artifacts that incorrectly create periodic
returns from a physically symmetric disk.

======================================================================
26. TWO-DIMENSIONAL GEOMETRY SWEEPS
======================================================================

Provide configurable two-dimensional heatmap sweeps.

At minimum implement the following axis combinations.

A. Tooth fraction versus diameter

Tooth fraction:
0% through 100%

Diameter:
25, 50, 75, 100, 125, 150, 175, 200, 250, 300,
400, 500, 600 mm

B. Tooth fraction versus bar width

Use physically valid combinations.

Example widths:
5, 10, 15, 20, 25, 30, 40, 50 mm

C. Tooth fraction versus tooth count

Tooth counts:
1, 2, 3, 4, 5, 6

D. Diameter versus radar carrier frequency

Radar frequencies:
10.525 GHz
24.125 GHz
60 GHz
77 GHz
122 GHz

E. Tooth fraction versus surface roughness

Use the existing simulator's physical roughness parameters.

F. Tooth fraction versus specular/diffuse scattering balance

Use the existing scattering model.

G. Tooth fraction versus viewing angle

Viewing angles:
0, 5, 10, 15, 20, 30, 45, 60 degrees

H. Diameter versus tip speed

Tip speeds:
25, 50, 75, 100, 125, 150, 175, 200,
225, 250, 275, 300, 350, 400 MPH

I. Tooth fraction versus target range

Use realistic configurable ranges including:

0.25 m
0.5 m
1 m
1.5 m
2 m
3 m
5 m

J. Tooth fraction versus receiver phase

Receiver phase:
0 through 360 degrees

For each heatmap allow the displayed metric to be selected from:

- True-edge amplitude ratio
- Deviation from 1/3
- Best empirical amplitude ratio
- Estimated speed
- Signed speed error
- Absolute speed error
- Relative error
- Confidence
- Fit residual
- Failure rate
- Out-of-band energy fraction
- Estimated beta
- Beta estimation error
- Number of useful harmonics
- False-valid rate

Use diverging colors for signed errors.

Center the color scale at zero for signed error plots.

Center the color scale at one-third for edge-ratio deviation plots.

Clearly distinguish invalid measurements from genuine zero error using
a dedicated gray or hatched appearance.

Do not silently clamp physically impossible geometry combinations.

======================================================================
27. OPTIMAL THRESHOLD RATIO INVESTIGATION
======================================================================

Implement an automated search for the best empirical amplitude threshold.

For a chosen set of simulated measurements, evaluate threshold ratios:

0.01 through 0.99 in increments of 0.01

Include the exact value 1/3 as an additional candidate.

Allow finer search resolution near the optimum.

For every threshold compute:

- Mean signed error
- Mean absolute error
- Median absolute error
- Root mean square error
- 90th percentile absolute error
- 95th percentile absolute error
- 99th percentile absolute error
- Maximum absolute error
- Measurement coverage
- Invalid measurement fraction
- False-valid measurement fraction
- Dangerous underestimation fraction

Plot error metrics versus amplitude threshold.

Mark:

- The theoretical 1/3 ratio
- The best global ratio
- The best ratio for each normalization method
- The best ratio for each geometry family
- The best ratio for each radar frequency

Investigate whether the optimum ratio depends on:

- Modulation index
- Weapon diameter
- Tooth fraction
- Tooth count
- Radial scattering distribution
- Receiver phase
- Surface roughness
- Window function
- SNR

Provide a histogram or distribution plot showing the per-configuration
ideal edge amplitude ratios.

Calculate:

- Mean
- Median
- Standard deviation
- Interquartile range
- 5th and 95th percentiles

Do not optimize a threshold on the same scenarios used for the final
reported validation results.

Provide separate calibration and validation datasets.

Use grouped holdout validation so that nearby variations of the same
geometry do not trivially appear in both sets.

At minimum support holding out entire:

- Diameter groups
- Geometry families
- Roughness seeds
- Tooth count groups

This is intended to reveal whether a globally useful threshold exists,
or whether the apparent relationship is merely a result of a particular
simulation configuration.

======================================================================
28. HARMONIC ALIGNMENT AND FRACTIONAL ORDER SWEEP
======================================================================

This experiment is especially important.

The true modulation index beta is generally not an integer.

For N identical blades, the surviving harmonics are typically spaced
N mechanical harmonic orders apart.

Therefore, the true physical edge may occur:

- Exactly at a surviving harmonic
- Between two surviving harmonics
- Exactly at a suppressed harmonic
- Very close to an observable harmonic

Define a fractional harmonic alignment parameter:

alignment = fractional_part(beta/N)

Investigate estimation error as a function of this alignment.

Sweep beta continuously across several intervals while holding as many
other parameters constant as practical.

For example:

beta = 20 through 60 in increments of 0.05

For symmetry orders:

N = 1, 2, 3, 4

Plot:

- Estimated beta versus true beta
- Beta estimation error versus true beta
- Beta estimation error versus fractional alignment
- One-third crossing error versus fractional alignment
- Airy fit error versus fractional alignment
- Exact Bessel fit error versus fractional alignment

Investigate whether residual speed error has a periodic dependence on
beta modulo N.

This may reveal a systematic interpolation bias that can be corrected
without knowledge of weapon geometry, provided sufficient harmonic
structure is observable.

======================================================================
29. REFERENCE TEST CASE FROM EXISTING SIMULATOR
======================================================================

Reproduce the following reference case from the existing simulator.

Radar frequency:
10.525 GHz

Target diameter:
150 mm

Bar width:
25 mm

Tooth fraction:
100%

Tooth count:
2

True tip speed:
250 MPH

Expected approximate values:

Radius:
75 mm

True velocity:
111.76 m/s

Mechanical frequency:
237.16 Hz

RPM:
14230

Radar wavelength:
28.48 mm

Maximum instantaneous Doppler frequency:
Approximately 7847 Hz

Modulation index:
Approximately 33.09

Two-blade harmonic spacing:
Approximately 474.32 Hz

For the ideal dimensionless integrated Bessel model, verify approximately
the following harmonic amplitudes:

n = 28    B approximately 1.257
n = 30    B approximately 0.917
n = 32    B approximately 0.501
n = 34    B approximately 0.215
n = 36    B approximately 0.0754
n = 38    B approximately 0.0221
n = 40    B approximately 0.00553

Recalculate these values using the exact constants rather than hardcoding
them as ground truth.

Report any discrepancies.

The surviving n=32 and n=34 harmonics correspond approximately to
241.8 MPH and 256.9 MPH.

The true speed falls between them.

Investigate how accurately the following methods recover 250 MPH:

- Nearest spectral peak
- Highest peak above noise threshold
- One-third linear crossing
- One-third logarithmic crossing
- Integrated Bessel fit
- Airy transition fit
- Generic empirical edge fit
- Existing fixed edge estimator
- Existing cluster edge estimator
- Existing power percentile estimator

Run the reference case separately for:

1. Ideal single point
2. Two identical points
3. Ideal uniform radial blade
4. Two ideal uniform radial blades
5. Existing physical bar geometry
6. Existing physical bar geometry through ideal real mixer
7. Existing physical bar geometry through complete instrument simulation

The purpose is to identify exactly which physical or numerical step
causes the analytical estimator to begin failing.

======================================================================
30. RADAR FREQUENCY INVESTIGATION
======================================================================

Investigate how radar carrier frequency affects the achievable accuracy.

For a fixed physical weapon geometry and fixed physical tip speed:

- Increase carrier frequency
- Recalculate wavelength
- Recalculate beta
- Recalculate expected Doppler bandwidth
- Recalculate the analytical spectrum
- Recalculate the geometry-based coherent return

Adjust the ADC sample rate and analog bandwidth appropriately for each
carrier frequency.

Provide two comparison modes.

IDEAL BANDWIDTH MODE

Increase ADC sample rate and analog bandwidth so all radar frequencies
can be compared without aliasing or unintended attenuation.

FIXED INSTRUMENT MODE

Keep the original ESP32 instrument configuration unchanged.

Explicitly report when the carrier frequency exceeds the usable
instrument bandwidth.

Do not attribute analog filter attenuation or aliasing to improvements
in physical radar performance.

At 250 MPH, expected approximate maximum physical Doppler frequencies:

10.525 GHz    7.85 kHz
24.125 GHz   17.99 kHz
60 GHz       44.73 kHz
77 GHz       57.41 kHz
122 GHz      90.96 kHz

Provide plots showing:

- Absolute edge width in Hz
- Edge width in equivalent MPH
- Relative edge width as a fraction of speed
- Number of useful harmonics near the transition
- Speed estimation accuracy
- False-valid rate
- Dependence on target geometry

Compare observed transition width against the theoretical beta^(-2/3)
fractional scaling.

Clearly state whether improvements are observed in the ideal analytical
model, the existing geometry model, or both.

======================================================================
31. FFT WINDOW AND CAPTURE DURATION INVESTIGATION
======================================================================

Investigate how finite observation time changes the results.

Support sweeps over:

FFT sizes:
256, 512, 1024, 2048, 4096, 8192, 16384

Capture duration:
As supported by the existing sampling configuration.

Window functions:

- Rectangular
- Hann
- Hamming
- Blackman
- Blackman-Harris
- Flat top
- Kaiser with selectable beta

Number of mechanical revolutions per capture:

0.5, 1, 2, 3, 4, 5, 8, 10, 20

Include both integer and noninteger capture durations.

Compare:

- Raw FFT bin amplitudes
- Peak-interpolated FFT amplitudes
- Direct harmonic DFT measurements
- Joint harmonic least-squares amplitudes
- Theoretical Fourier series coefficients

Do not claim that zero-padding increases fundamental spectral resolution.

Support zero-padding as an interpolation and visualization tool.

Expose:

- FFT bin width
- Main-lobe width
- Mechanical harmonic spacing
- Blade harmonic spacing
- Number of revolutions captured
- Estimated edge transition width in bins
- Estimated edge transition width in independent harmonics

Determine the minimum useful acquisition duration for each estimator.

======================================================================
32. NOISE AND ROBUSTNESS MONTE CARLO TESTS
======================================================================

Implement repeatable Monte Carlo experiments.

Use deterministic master seeds with independent derived seeds.

Support variations in:

- Initial angular position
- Propagation phase
- Target range
- ADC noise
- Analog gain
- ADC DC offset
- Receiver saturation
- Surface roughness realization
- Specular scattering strength
- Diffuse scattering strength
- External narrowband interference
- Background broadband interference
- Slight RPM variation
- Acceleration or deceleration
- Small angular misalignment

Support SNR values including:

-10, -5, 0, 5, 10, 15, 20, 30, 40, 60 dB

Define exactly how SNR is calculated.

Distinguish whole-signal SNR from spectral edge SNR.

A weapon with very strong low-frequency returns may have excellent
whole-signal SNR and extremely poor tip-region SNR.

Provide presets:

Quick:
10 realizations per selected configuration

Standard:
100 realizations

Extended:
1000 realizations

Allow the user to choose a subset of parameters to randomize.

Do not create an enormous Cartesian product by default.

Estimate run time before large sweeps.

Provide cancellation and partial-result saving.

======================================================================
33. MEASUREMENT CONFIDENCE AND SAFETY
======================================================================

This instrument is intended to support safety inspections.

An apparently valid underestimation can be more problematic than an
explicit measurement failure.

Implement confidence diagnostics rather than always returning a number.

Evaluate:

- Number of usable edge harmonics
- Harmonic lattice consistency
- Signal-to-noise ratio near the edge
- Goodness of analytical fit
- Residual structure
- Alternative fit minima
- Uncertainty in beta
- Uncertainty in rotation frequency
- Stability across successive windows
- Agreement among independent estimators
- Sensitivity to normalization region
- Sensitivity to amplitude threshold

Return statuses such as:

VALID
LOW_CONFIDENCE
INSUFFICIENT_SIGNAL
UNOBSERVABLE_TARGET
INSUFFICIENT_HARMONICS
HARMONIC_AMBIGUITY
EDGE_BELOW_NOISE
MODEL_MISMATCH
MULTIPLE_FIT_MINIMA
ADC_CLIPPING
ALIASING_RISK
INSUFFICIENT_CAPTURE_DURATION

For each estimator calculate:

- Measurement coverage
- Mean absolute error among valid measurements
- Worst valid underestimation
- Worst valid overestimation
- Fraction of valid measurements exceeding 3 MPH error
- Fraction exceeding 5 MPH error
- Fraction exceeding 10 MPH error

For a configurable speed limit defaulting to 250 MPH, also calculate:

- Correct pass rate
- Correct fail rate
- False pass rate
- False fail rate
- Indeterminate rate

Include test cases immediately above and below the limit.

Example true speeds:

235, 240, 245, 248, 249, 250, 251, 252, 255, 260, 265 MPH

Define the pass/fail boundary explicitly.

Do not treat rejected measurements as successful measurements.

Do not improve reported accuracy merely by rejecting all difficult
geometries without also reporting the resulting coverage.

Provide a coverage-versus-error plot.

Provide a coverage-versus-false-pass-rate plot.

Any uncertainty estimates should be identified as model-based or
empirically calibrated.

Do not claim that simulation alone establishes real-world safety
certification or metrological accuracy.

======================================================================
34. ABLATION STUDY
======================================================================

Implement a guided experiment that progressively increases model
complexity.

Start with:

Stage 1:
Exact integrated Bessel coefficients.

Stage 2:
Closed-form continuous ideal radial blade return.

Stage 3:
Numerically sampled ideal radial blade return.

Stage 4:
Finite-width geometric bar with uniform scattering.

Stage 5:
Geometric bar with surface normal weighting.

Stage 6:
Add visibility and shadowing.

Stage 7:
Add specular and diffuse scattering.

Stage 8:
Add realistic roughness and phase-dependent scattering.

Stage 9:
Add real-only receiver mixing.

Stage 10:
Add analog filtering.

Stage 11:
Add finite FFT window and ADC sampling.

Stage 12:
Add noise and quantization.

At each stage record:

- True-edge amplitude ratio
- Estimated tip speed for every estimator
- Change in error from previous stage
- Spectral energy above the true edge
- Fit residual
- Confidence

Provide a waterfall-style comparison or table that identifies which
added physical effects are responsible for loss of accuracy.

Where the existing simulator cannot independently toggle a particular
effect, document that limitation or refactor the relevant code carefully.

======================================================================
35. RESULTS EXPORT AND REPRODUCIBILITY
======================================================================

Allow exporting:

- Current analytical harmonic coefficients
- Current measured harmonic coefficients
- Current fitting results
- Cost-versus-beta data
- Spectrum data
- Sweep data
- Monte Carlo statistics
- Heatmap matrix data
- Complete experiment configuration
- Random seeds
- Software version or Git commit when available

Use CSV for tabular numerical results.

Use JSON for configuration and structured metadata.

Allow saving plots as PNG and preferably SVG.

Include physical units in column names or metadata.

Provide a way to reproduce any individual sweep result from its exported
configuration.

Support running important sweeps headlessly from the command line.

Example conceptual commands:

python -m <existing_package> bessel-validate

python -m <existing_package> bessel-sweep \
    --preset geometry \
    --output results/geometry

python -m <existing_package> bessel-sweep \
    --preset frequency \
    --output results/frequency

Adapt these commands to the existing project's structure.

Avoid duplicating the underlying simulation implementation between the
UI and command-line tools.

======================================================================
36. ESP32 IMPLEMENTATION FEASIBILITY
======================================================================

We do not need to port the estimator to firmware in this task.

However, include an engineering feasibility assessment.

For each estimator estimate or measure:

- Number of harmonic observations required
- Number of scalar optimization parameters
- Number of function evaluations
- Approximate lookup table size
- Required numerical precision
- Approximate working RAM
- Whether floating point is necessary
- Whether the algorithm could use fixed-point arithmetic
- Whether the algorithm requires complex FFT output
- Whether the algorithm requires true I/Q radar hardware

Implement at least one simplified embedded-oriented estimator.

Suggested approach:

- Estimate harmonic spacing
- Extract a small number of edge harmonic amplitudes
- Use a small normalized Airy or integrated Bessel lookup table
- Search candidate fractional edge locations
- Solve amplitude scale analytically where possible
- Select minimum residual
- Reject ambiguous or poor-quality fits

Evaluate a configuration using approximately 4 to 12 edge harmonics.

Investigate whether an accurate implementation is possible with a
lookup table smaller than 16 KB.

Compare its accuracy against the full desktop numerical optimizer.

Measure actual desktop computation performance.

Do not present desktop Python timings as measured ESP32 performance.

======================================================================
37. AUTOMATED TESTS
======================================================================

Add automated numerical and regression tests.

At minimum verify:

1. Point scatterer analytical coefficients match direct numerical FFT.

2. Multiple identical point scatterers cancel forbidden harmonics.

3. Integrated Bessel coefficients match the closed-form ideal blade
   time-domain model.

4. Optimized Bessel integration agrees with high-accuracy quadrature.

5. B(n,n) approaches one-third as n increases.

6. Airy approximation has the correct sign, scaling and transition
   direction.

7. Single-channel real mixer coefficients follow the correct complex
   conjugate relationship.

8. Unit conversions are correct.

9. Doppler frequency conversion is correct.

10. Viewing-angle compensation is correct.

11. One-third amplitude corresponds to one-ninth power.

12. Noise-free exact-model fitting recovers beta within numerical
    tolerance when sufficient identifiable harmonics are supplied.

13. The estimator reports ambiguity when the available observations
    are insufficient.

14. Perfectly symmetric unobservable disk cases do not produce
    confidently valid arbitrary speeds.

15. Harmonic amplitude extraction is insensitive to FFT bin alignment
    within documented limits.

16. Sweep exports reproduce the individual configurations.

17. Random seeds make Monte Carlo results repeatable.

18. Existing simulator estimators continue to behave as before.

19. Blind estimators do not access ground-truth geometry, RPM,
    diameter, or speed.

20. Invalid or nonfinite observations are handled gracefully.

Choose realistic numerical tolerances and document them.

Do not weaken tests simply to make incorrect numerical results pass.

======================================================================
38. SCIENTIFIC REPORT
======================================================================

After implementing the feature, actually run the experiments.

Do not stop after implementing the UI.

Create a Markdown research report within the project documentation.

Include:

- Mathematical derivation
- Physical assumptions
- Numerical validation of the Bessel model
- Numerical validation of the one-third asymptotic relationship
- Reference 150 mm weapon results
- Geometry sweep results
- Radar frequency comparison
- Receiver phase sensitivity
- Noise sensitivity
- Harmonic alignment results
- Comparison against existing estimators
- Accuracy versus measurement coverage
- Embedded implementation feasibility
- Known limitations
- Recommended next experiments

Answer the following research questions explicitly.

1. Does the ideal integrated Bessel model predict the one-third
   amplitude crossing?

2. How close is the relationship at modulation indices typically
   encountered with an HB100?

3. Does it survive finite blade width?

4. Does it survive realistic disk-and-tooth geometry?

5. Does it survive directional scattering and coherent cancellation?

6. Does it survive a single-channel real mixer?

7. Does the optimal threshold differ from one-third?

8. Is the optimal threshold stable across unseen geometries?

9. Does exact integrated Bessel fitting outperform the simple crossing?

10. Does the Airy approximation offer comparable accuracy at lower
    computational cost?

11. Can the estimator work without knowing mechanical RPM?

12. Can the estimator work without knowing tooth count?

13. Does increasing carrier frequency materially improve accuracy?

14. What is the smallest tooth fraction that remains reliably
    measurable under the simulated assumptions?

15. Under what conditions should the instrument refuse to give a
    speed reading?

16. Can any tested method achieve +/-3 MPH at 250 MPH with useful
    measurement coverage?

17. Is the dominant error caused by the physical scattering process,
    the single-channel receiver, or the numerical estimator?

18. Are additional measurements or a different sensor architecture
    necessary?

Distinguish theoretical predictions, measured simulation results,
engineering judgments, and unverified hypotheses.

Never invent experimental results.

If a hypothesis fails, explain why.

A scientifically useful negative result is a successful outcome of
this task.

======================================================================
39. REFERENCES AND MATHEMATICAL RESOURCES
======================================================================

Use the following mathematical references when verifying formulas.

NIST Digital Library of Mathematical Functions:

Jacobi-Anger expansions
https://dlmf.nist.gov/10.12

Large-order Bessel asymptotic expansions
https://dlmf.nist.gov/10.19

Airy function integrals
https://dlmf.nist.gov/9.10

Relevant radar research:

Analytical formulation for the micro-Doppler spectrum for rotating
targets in the near-field.

A Micro-Motion Parameters Estimation Method for Multi-Rotor Targets
without a Prior.
https://www.mdpi.com/2072-4292/16/8/1409

An Investigation of Rotary Drone HERM Line Spectrum under
Manoeuvering Conditions.
https://pmc.ncbi.nlm.nih.gov/articles/PMC7590031/

Use these references for background and mathematical verification.

Do not attribute the proposed one-third estimator to these papers unless
the source explicitly establishes it.

The one-third crossing estimator is a research hypothesis derived from
the integrated Bessel model for this project.

======================================================================
40. IMPLEMENTATION PRIORITIES
======================================================================

Organize implementation into the following stages, completing and
validating each stage before building dependent features.

P0 — Mathematical correctness

- Analytical point scatterer model
- Integrated Bessel blade model
- Numerical validation
- Real mixer relationship
- One-third asymptotic verification

P1 — Interactive investigation

- Bessel Analysis tab
- Linear amplitude spectrum
- Analytical overlays
- Magnified edge view
- One-third estimator
- Exact Bessel estimator
- Airy estimator
- Cost-versus-beta visualization

P2 — Primary research sweeps

- Tooth fraction sweep
- Diameter sweep
- Two-dimensional geometry heatmaps
- Amplitude normalization investigation
- Threshold optimization
- Harmonic alignment study
- Phase sensitivity

P3 — Practical signal processing

- Blind harmonic extraction
- Receiver and ADC analysis
- FFT duration and window analysis
- Noise robustness
- Monte Carlo simulation
- Confidence and ambiguity handling

P4 — Engineering validation

- Higher radar frequency comparison
- Simplified embedded-oriented estimator
- Headless experiment runner
- Data export
- Automated regression tests
- Research report

Continue through all stages unless a genuine dependency blocks progress.

Do not remove existing functionality to simplify this task.

Do not silently change existing physical parameters to make the proposed
estimator appear more successful.

Do not hardcode the reference weapon configuration into fitting logic.

Do not select fitting regions using the known true tip speed in blind
mode.

Keep the distinction between a diagnostic experiment and a deployable
measurement algorithm visible in both the code and the UI.

The ultimate objective is to determine whether the intrinsic mathematical
shape of rotational Doppler spectral tails can be used to recover the
true maximum tangential velocity of an unknown rotating target with
sufficient accuracy and confidence for a practical handheld instrument.