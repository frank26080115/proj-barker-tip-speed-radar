Implement a standalone, interactive Python application for simulating
a continuous-wave Doppler radar observing a rotating metallic object.

The primary objective is to investigate whether a low-cost HB100
10.525 GHz continuous-wave Doppler radar can reliably measure the
maximum tangential velocity (tip speed) of rotating objects with
different geometries.

This is an engineering investigation into the accuracy and limitations
of a non-contact speed measurement instrument intended for combat
robotics safety inspections.

The application should allow me to continuously vary the geometry
from a perfectly smooth circular disk to a rectangular spinning bar
using a slider, while observing the resulting simulated radar IF
waveform, FFT spectrum, spectrogram, and measurement characteristics.

The simulator should be physically motivated. Do not simply generate
a collection of sine waves with frequencies corresponding to a
histogram of surface velocities. I specifically want to investigate
the effects of coherent electromagnetic scattering, phase cancellation,
changing surface orientation, visibility, and finite wavelength.

Do not artificially ensure that the simulated radar successfully
detects the theoretical tip speed. Discovering conditions under which
the measurement fails is one of the primary goals of this project.

============================================================
1. SOFTWARE ARCHITECTURE
============================================================

Use Python 3.11 or newer.

Preferred dependencies:

- NumPy
- SciPy
- PySide6
- PyQtGraph
- Numba, where useful for computational acceleration
- Shapely, if useful for geometric construction
- pytest
- Matplotlib for exporting publication-quality plots, if appropriate

The application must run locally on Windows 11 without requiring
an internet connection, server, browser, or cloud services.

I have a desktop computer with an NVIDIA RTX 3060 with 12 GB of
VRAM, but the application must have a functional CPU implementation.

Optional GPU acceleration is welcome if it provides a meaningful
performance improvement, but do not make CUDA a mandatory dependency.

Organize the project into logical modules, for example:

radar_sim/
    main.py
    config.py
    geometry.py
    scattering.py
    propagation.py
    radar.py
    analog.py
    adc.py
    dsp.py
    estimators.py
    simulation.py
    visualization.py
    benchmarks.py
    ui/
    tests/
    requirements.txt
    README.md
    run.bat
    setup.bat

The exact file organization is flexible.

Keep these responsibilities independent:

1. Target geometry generation
2. Target rotation and kinematics
3. Electromagnetic scattering approximation
4. Radar propagation
5. Receiver and analog front-end simulation
6. ADC simulation
7. Digital signal processing
8. Speed estimation
9. Visualization
10. Simulation orchestration

The simulation engine must also be callable without the GUI so that
I can run automated parameter sweeps later.

Use documented SI units internally.

Do not put physical calculations directly inside GUI callbacks.

============================================================
2. RADAR PARAMETERS
============================================================

The reference radar is the HB100 microwave Doppler module.

Use the following defaults:

Carrier frequency:          10.525 GHz
Speed of light:             299792458 m/s
Wavelength:                 calculated from carrier frequency
Radar type:                 continuous wave
Receiver:                   real-valued homodyne mixer
Default target distance:    2.0 meters
Default target diameter:    150 mm
Default tip speed:          250 mph
Default tooth fraction:     50%
Default bar width:          25 mm
Default ADC sample rate:    40000 samples/second
Default FFT size:           2048
Default simulation length:  250 milliseconds
Default window:             Hann

Make these parameters configurable.

The HB100 is a single-channel radar, so the default simulated ADC
output must be a REAL-valued waveform.

The internal simulation should preserve complex-valued electromagnetic
fields until the mixer output is calculated.

Also provide an optional ideal complex I/Q receiver mode for scientific
comparison. Clearly distinguish this from the actual HB100 hardware.

The standard Doppler relationship is:

    fd = 2 * vr * fc / c

where:

    fd = Doppler frequency in Hz
    vr = radial velocity in m/s
    fc = radar carrier frequency in Hz
    c  = speed of light

Calculate and display:

- Carrier wavelength
- Doppler frequency per mph
- Doppler frequency per km/h
- Theoretical maximum Doppler frequency
- ADC Nyquist frequency
- Maximum unaliased radial speed
- FFT bin spacing in Hz
- FFT bin spacing in mph
- FFT observation duration
- Rotations per FFT observation window

Do not confuse FFT bin spacing with actual frequency estimation
accuracy or spectral resolution.

============================================================
3. TARGET COORDINATE SYSTEM
============================================================

Start with a two-dimensional simulation in the plane of rotation.

The rotating object's center is at:

    (0, 0)

The radar is positioned at:

    (0, -R)

The radar points toward the origin along the positive Y axis.

Positive rotational angles are counterclockwise.

The target rotates around its geometric center unless an optional
eccentricity setting is enabled.

Use SI units internally.

Represent the rotating object using a closed polygonal boundary
discretized into small surface elements.

Each surface element should contain:

- Position in local coordinates
- Surface outward normal
- Segment length
- Material reflectivity
- Optional roughness information
- Optional edge classification
- Parent geometric feature identifier

At each simulated time sample, transform the surface elements
according to the current angular displacement.

For constant rotational speed:

    theta(t) = theta_initial + omega * t

    omega = RPM * 2*pi / 60

For a specified maximum tip speed:

    omega = tip_speed_mps / maximum_actual_radius

Allow either RPM or tip speed to be the controlled quantity.

When the geometry changes, preserve whichever quantity is currently
selected as the independent control variable.

The default mode should preserve constant tip speed so that different
geometry configurations can be compared at identical maximum
tangential velocities.

============================================================
4. CONTINUOUS DISK-TO-BAR GEOMETRY
============================================================

This is one of the most important features of the application.

Provide a prominently displayed slider labeled:

    TOOTH FRACTION

Range:

    0% to 100%

Resolution:

    At least 1%, preferably 0.1%

At 0%, the target must be a perfectly circular disk.

At 100%, the target must be a rectangular bar.

Intermediate values must produce a circular disk with two
diametrically opposed rectangular teeth or protrusions.

The overall maximum swept diameter must remain constant as the
slider moves.

Implement the geometry as the geometric union of:

1. A centered circular disk of variable radius
2. A centered rectangular bar of fixed width

Let:

    D = maximum swept diameter
    R = D / 2
    W = bar width
    T = tooth fraction from 0.0 to 1.0

The circular core radius is:

    R_core = R * (1 - T)

The bar must have its outermost corners located exactly at radius R.

Therefore:

    bar_half_width = W / 2

    bar_half_length = sqrt(R² - bar_half_width²)

The rectangle extends from:

    -bar_half_length to +bar_half_length in X

and:

    -bar_half_width to +bar_half_width in Y

The union of the rectangle and circular core creates the target.

At T = 0:
    The entire rectangle is contained within the circle.
    The resulting geometry is a smooth disk.

At T = 1:
    The circular core disappears.
    The resulting geometry is a rectangular bar.

Only the exterior boundary of the resulting union should contribute
to scattering.

Do not include internal overlapping surfaces.

Be aware that with this geometry definition, the object becomes
a complete rectangle before T reaches 100%, once the circular core
fits entirely within the rectangle.

Provide TWO geometry parameterization modes:

A. Literal core-radius fraction
   Use R_core = R * (1 - T).

B. Normalized disk-to-bar morph
   Use:

       R_core = R - T * (R - W/2)

   This maps the useful geometric transition across the entire
   slider range and eliminates the dead region near 100%.

Use mode B by default.

Clearly display the actual core diameter, maximum radius, bar width
and exposed tooth length.

If implementing the circle using polygon approximation, ensure
that its discretization is sufficiently fine that the approximation
does not create artificial periodic radar returns.

Prefer an analytical circle representation where feasible.

Provide controls for:

- Overall swept diameter, 30 to 500 mm
- Tooth fraction, 0% to 100%
- Bar width, constrained to valid geometry
- Number of teeth, initially two
- Initial angular position
- Rotation direction

Additional optional target geometry presets:

- Perfect circular disk
- Two-tooth disk
- Single-tooth disk
- Four-tooth disk
- Rectangular bar
- Rounded-end bar
- Circular disk with discrete scattering points

The continuous two-tooth disk-to-bar slider is mandatory.
Additional presets are secondary.

============================================================
5. SURFACE DISCRETIZATION
============================================================

Discretize the exterior boundary into segments with configurable
maximum length.

Suggested initial discretization:

    1.0 mm

Allow:

    0.1 mm to 5 mm

For each segment, calculate:

    midpoint
    length
    tangent
    outward normal
    surface identity

Use length-weighted scattering amplitudes.

The total simulated scattering amplitude must not increase simply
because the mesh has more elements.

Refining a mesh must approximately converge to the same physical
result.

For circular arcs, consider using analytical arc normals rather
than normals calculated from coarse polygon vertices.

Avoid duplicate vertices and zero-length segments.

Verify that the geometry is watertight and normals point outward.

Display the number of surface elements in the GUI.

Provide a mesh visibility checkbox in the geometry visualization.

============================================================
6. COHERENT ELECTROMAGNETIC SCATTERING
============================================================

The simulation must preserve coherent phase.

For each surface element i, at time t:

    p_i(t) = world position of scattering element

    R_i(t) = distance from radar to scattering element

    k = 2*pi / wavelength

For the initial monostatic radar approximation:

    phase_i(t) = -2*k*R_i(t)

Equivalently:

    phase_i(t) = -4*pi*R_i(t)/wavelength

The factor of two represents the round-trip propagation distance.

Calculate complex reflected field contributions:

    E_i(t) = A_i(t) * exp(j * phase_i(t))

Calculate the total received field:

    E_total(t) = sum(E_i(t))

The default simulated HB100 mixer output is:

    IF(t) = real(E_total(t) * exp(j * mixer_phase))

The mixer phase must be adjustable from 0 to 360 degrees.

The following implementation is explicitly incorrect and must NOT
be used as the primary simulation:

    sum(abs(E_i))

or:

    sum(abs(E_i)**2)

Those discard phase cancellation.

Do not calculate abs(E_total) before generating the HB100 IF
waveform.

Use the coherent complex sum.

The changing propagation distance must naturally produce the
Doppler modulation.

Do not independently add a velocity-derived Doppler sinusoid to
each element if its propagation phase is already changing with time,
because that would double-count the Doppler effect.

Radial velocities should still be calculated independently for
diagnostics, visualization and validation.

============================================================
7. INITIAL SCATTERING AMPLITUDE MODEL
============================================================

Implement a simplified scalar physical-optics-inspired surface
integral as the primary model.

For a visible surface element:

    A_i =
        K
        * segment_length_i
        * reflectivity_i
        * incidence_weight_i
        * antenna_field_weight_i
        / R_i²

Where K is an arbitrary normalization constant.

The amplitude falls as 1/R², corresponding to received power
falling as 1/R⁴ under the usual monostatic far-field approximation.

For the initial incidence weighting:

    direction_i =
        (radar_position - surface_position_i) / R_i

    cos_incidence_i =
        dot(surface_normal_i, direction_i)

    incidence_weight_i =
        max(0, cos_incidence_i)

This is an approximation to a scalar physical optics model.

Document its limitations, especially for:

- Electrically small objects
- Sharp corners
- Grazing incidence
- Polarization
- Multiple reflections
- Diffraction
- Near-field effects
- Finite target thickness
- Three-dimensional geometry

The initial version is a 2D perimeter integral representing an
extruded target with uniform effective thickness.

Do not present the calculated amplitude as an absolute physically
calibrated radar cross section.

Use consistent arbitrary relative field units.

Do not normalize each target geometry independently, because I
want to compare relative received amplitudes between geometries.

Provide a global receiver gain and fixed reference level.

============================================================
8. SPECULAR REFLECTION AND DIFFRACTION
============================================================

Do not assume that every metallic surface is an isotropic point
reflector.

Also do not assume that a perfectly smooth finite metallic surface
only reflects at one infinitely precise angle.

The coherent integration of reflected fields across a finite
surface should naturally produce angular interference patterns,
including sidelobes and nulls.

For example, the simplified physical optics far-field response
of a flat conducting strip of length L should resemble:

    E(theta) proportional to

    cos(theta) *
    sinc(2 * L * sin(theta) / wavelength)

using NumPy's normalized sinc convention.

Use this as a validation case.

Implement a test where a flat strip is rotated through a range
of incidence angles and the numerical coherent scattering response
is compared to the analytical sinc-like response.

Report the location of the first null where applicable.

Do not multiply each individual small segment by the sinc pattern
of the entire object. That would double-count the coherent
integration effect.

Optionally implement exact integration over straight line segments
under a locally planar incident wave approximation to reduce
discretization error.

Keep the distinction clear between:

1. Specular reflection
2. Finite-aperture diffraction
3. Diffuse scattering from roughness
4. Edge scattering
5. Discrete scattering centers

============================================================
9. VISIBILITY AND OCCLUSION
============================================================

Surface elements on the back of the object must not contribute
as if the metal were transparent.

First perform back-face rejection using outward normals.

For non-convex geometry, also implement self-occlusion.

For example, a protruding tooth may block part of the circular
core from being illuminated or observed by the radar.

Provide at least two selectable visibility models:

1. Front-facing surfaces only
2. Front-facing surfaces plus geometric occlusion

The second model should be the preferred accurate mode.

Use an efficient method where possible:

- Ray-to-segment intersection
- Angular depth buffer
- Visibility polygon
- Spatial acceleration structure
- Analytical geometry for circles and rectangles

Avoid a naive implementation that always performs an O(N²)
intersection test for every ADC sample if a more efficient
approach is available.

Include an option to visualize:

- Visible surfaces in bright colors
- Occluded surfaces in dark gray
- Back-facing surfaces in muted colors
- Surface normals
- Radar illumination rays

============================================================
10. SURFACE ROUGHNESS AND DIFFUSE SCATTERING
============================================================

Provide several scattering model options.

MODEL 1: Perfectly smooth conducting surface

- Uniform material reflectivity
- No random perturbations
- No artificial diffuse return
- No additional scattering centers

This is the primary theoretical reference.

MODEL 2: Physical surface roughness

Generate a random surface-height profile along the object's
perimeter.

Parameters:

    RMS surface roughness
    Spatial correlation length
    Random seed

Suggested RMS roughness values:

    0 mm
    0.01 mm
    0.05 mm
    0.1 mm
    0.25 mm
    0.5 mm
    1.0 mm

Suggested correlation lengths:

    1 mm
    3 mm
    5 mm
    10 mm

Use a spatially correlated Gaussian height profile or another
well-documented stochastic surface model.

Perturb the surface geometry along its local outward normals.

Recalculate normals and segment lengths after perturbation.

Ensure the resulting boundary remains physically valid and
does not self-intersect.

The random surface profile must remain fixed in the rotating
object's coordinate system.

DO NOT generate new random roughness at every ADC sample.

That would create artificial temporal noise unrelated to the
physical surface.

Use a reproducible random seed.

Ensure that changing animation speed, FFT parameters or receiver
gain does not change the physical roughness realization.

Use sufficient spatial resolution to resolve the specified
correlation length.

Warn the user when the mesh is too coarse for the requested
roughness model.

MODEL 3: Phenomenological diffuse scattering

Provide an optional simplified diffuse-scattering approximation
for sensitivity studies.

This may consist of additional spatially correlated complex-valued
scattering coefficients attached to the target surface.

Expose a configurable diffuse scattering strength.

These coefficients must remain fixed in the target's local
coordinate system.

Document that this is a phenomenological model and is not a
quantitatively validated material model.

Do not arbitrarily inject temporally uncorrelated phase noise to
represent surface diffusion.

The scattering normalization should remain approximately stable
under mesh refinement.

MODEL 4: Edge and discrete scattering centers

Introduce optional scattering centers at geometric discontinuities:

- Bar corners
- Tooth corners
- Circular-to-rectangular transitions
- User-defined positions

Each scattering center has:

    Local position
    Complex scattering strength
    Angular response
    Visibility behavior

These are intended to approximate scattering mechanisms that a
simple physical optics surface integral may miss.

Provide adjustable relative scattering strength.

Do not create artificial edge scattering at every polygon vertex
used to approximate a circular boundary.

Only physical geometric discontinuities should be classified
as edges.

Allow the different scattering mechanisms to be enabled and
disabled independently.

============================================================
11. ANTENNA AND PROPAGATION MODEL
============================================================

Initially use a monostatic radar with a single effective phase
center.

Provide an ideal isotropic antenna option.

Also provide an approximate HB100 antenna pattern.

Use configurable half-power beamwidth values.

If verified manufacturer values are unavailable, label all
beamwidth defaults as assumptions.

Implement a Gaussian antenna power pattern as a starting point.

Be careful about converting power gain to field amplitude.

The received complex field should include both transmit and
receive antenna pattern effects.

Do not accidentally apply a power pattern twice as an amplitude
pattern.

Allow adjustment of:

- Target distance
- Radar pointing direction
- Horizontal target offset
- Antenna beamwidth
- Mixer phase

As an optional advanced feature, provide separate TX and RX
antenna phase centers.

For the bistatic approximation:

    R_tx = distance from transmitter to element
    R_rx = distance from element to receiver

    phase = -k * (R_tx + R_rx)

    amplitude proportional to 1 / (R_tx * R_rx)

This would allow investigation of whether the physical separation
of the HB100 TX and RX antennas matters at close distances.

============================================================
12. SIMULATION PERFORMANCE AND ANGULAR LOOKUP TABLE
============================================================

This is extremely important for interactive performance.

For a rigid object rotating at constant speed in a stationary
environment, the complex radar return is fundamentally a periodic
function of rotational angle.

Do not recompute the entire scattering geometry for every ADC
sample when this can be avoided.

Implement an angular lookup table:

    E(theta)

Precompute the complex reflected field over one complete rotation.

For example:

    1024 angular samples for interactive preview
    4096 angular samples for normal simulation
    16384 angular samples for high accuracy

These are suggested defaults, not guaranteed sufficient values.

Estimate an adequate angular resolution based on the target
radius, wavelength, maximum phase change per angular step,
visibility transitions and desired convergence.

Then generate arbitrarily long sampled radar waveforms by
evaluating the periodic lookup table at:

    theta[n] = theta_initial + omega*n/Fs

Interpolate real and imaginary parts of the complex field.

Use periodic interpolation and ensure there are no discontinuities
at the 0/360-degree boundary.

Allow comparison of interpolation methods:

- Linear
- Periodic cubic
- Fourier interpolation, if useful

Do not interpolate wrapped phase angles directly.

The lookup table should be invalidated when physical scattering
parameters change, including:

- Geometry
- Target distance
- Roughness
- Antenna configuration
- Carrier frequency
- Reflection model

The lookup table should NOT need to be regenerated merely because
the following change:

- RPM
- Tip speed
- FFT size
- Window function
- Analog gain
- ADC sample rate
- ADC resolution
- Mixer phase
- Noise level

This should allow very responsive interaction with the DSP
parameters and rotational speed controls.

Use NumPy vectorization in manageable chunks.

Avoid allocating enormous angular-sample-by-surface-element arrays
when chunking is more appropriate.

Use background workers for expensive computations.

Do not block the Qt GUI thread.

When dragging the geometry slider:

- Use a reduced-resolution preview model.
- Debounce expensive recalculations.
- Cancel or discard obsolete simulation requests.
- Update the full-resolution result after the slider is released.

Clearly indicate when a preview-quality simulation is being shown.

Target interactive performance:

- Smooth GUI interaction at all times
- Preview updates several times per second where practical
- Full-resolution recomputation within a few seconds where practical

Benchmark actual performance rather than claiming these targets
have been achieved without measuring them.

============================================================
13. ANALOG FRONT END AND ADC
============================================================

Preserve the ideal complex scattered signal before simulating
receiver imperfections.

Provide a configurable receiver chain:

1. Real-valued mixer projection
2. Optional static leakage/DC offset
3. Optional receiver and environmental noise
4. AC coupling / high-pass filter
5. Low-pass anti-aliasing filter
6. Analog gain
7. DC bias
8. Saturation
9. ADC sampling
10. Quantization

Provide the following configurable controls:

- ADC sample rate
- ADC bit depth, default 12 bits
- ADC full-scale voltage
- ADC DC bias
- Analog gain
- High-pass cutoff
- Low-pass cutoff
- Filter order
- Additive noise level
- Optional mains interference
- Optional narrowband interference
- Optional carrier frequency error
- Optional ADC clock frequency error

Use scipy.signal where appropriate.

Use numerically stable second-order-section filters.

Provide a clean ideal receiver preset with no noise, clipping,
filtering or quantization.

Provide a separate configurable practical receiver preset.

Do not imply that arbitrary default receiver parameters accurately
represent my particular HB100 analog front end.

Provide optional internal oversampling before analog filtering
and ADC downsampling.

This is important for investigating aliasing.

Do not apply an anti-aliasing filter only after the original signal
has already been sampled at a rate that aliases its components.

Use proper filter initialization or a warm-up interval so that
startup transients do not dominate the FFT.

Display clipping percentage and ADC RMS.

Allow export of the generated ADC waveform as:

- CSV
- NumPy .npy
- WAV
- Raw unsigned 16-bit binary containing ADC codes

The purpose is to allow the same sample buffers to be fed into
my embedded firmware's DSP implementation later.

============================================================
14. FFT AND SIGNAL PROCESSING
============================================================

Compute FFT spectra directly from the generated time-domain
waveforms.

Do not derive the displayed radar spectrum from a velocity
histogram.

For real-valued HB100 output, use a one-sided real FFT.

For optional complex I/Q output, provide a two-sided spectrum.

Support FFT sizes:

    128
    256
    512
    1024
    2048
    4096
    8192
    16384

Support window functions:

- Rectangular
- Hann
- Hamming
- Blackman
- Blackman-Harris
- Flat top

Support configurable overlapping windows.

Support optional DC removal.

Support configurable zero padding.

Make it clear that zero padding increases the density of plotted
frequency samples but does not improve fundamental frequency
resolution.

Provide spectrum display modes:

- Linear amplitude
- Linear power
- Relative dB
- dBFS, when the ADC reference is defined
- Power spectral density
- Peak-normalized spectrum, explicitly optional

Correct for window coherent gain when plotting tone amplitude.

Correctly account for equivalent noise bandwidth when computing
noise power spectral density.

Use consistent one-sided FFT normalization.

Handle DC and Nyquist bins correctly.

Provide selectable horizontal axis units:

- Hz
- kHz
- mph
- km/h
- m/s

Default primary frequency display should be equivalent speed in MPH.

Provide vertical markers for:

- True commanded maximum tangential tip speed
- Maximum geometrically possible radial speed
- Strongest FFT peak
- Estimated spectral edge
- Configurable inspection threshold

These markers must use distinct colors and a clear legend.

The true tip-speed marker is ground truth for diagnostics only.

The speed estimation algorithm must not use knowledge of the
ground truth to determine its measurement.

============================================================
15. SPECTRAL EDGE ESTIMATION
============================================================

One of my primary engineering questions is whether the highest
significant frequency component of the radar IF spectrum can
reliably determine the maximum tangential tip speed.

Implement multiple independently selectable measurement approaches
for comparison.

1. Strongest FFT bin
2. Strongest interpolated spectral peak
3. Highest FFT bin above a fixed threshold
4. Highest significant frequency cluster above a noise threshold
5. Spectral power percentile
6. Optional adaptive noise-floor thresholding

For each method, report:

- Estimated speed
- Absolute error relative to ground truth
- Percentage error
- Confidence or validity indication
- Failure to detect a credible signal

Do not silently return zero speed if a valid measurement cannot
be established.

Distinguish:

- No detectable return
- Insufficient SNR
- Clipping
- Aliasing risk
- Ambiguous spectrum
- Valid estimate

Provide configurable detection parameters:

- Minimum measurement frequency
- Maximum measurement frequency
- Threshold above noise floor in dB
- Minimum number of significant bins
- Minimum frequency cluster width
- Number of consecutive observations
- Maximum permitted sample clipping fraction

Do not hardcode a correction factor that forces estimated speed
to agree with the theoretical velocity.

Allow examination of both raw instantaneous estimates and
temporally filtered estimates.

============================================================
16. IMPORTANT PHYSICS: ROTATIONAL HARMONICS
============================================================

The simulator must correctly represent the fact that a rigid
periodically rotating target produces a periodic complex radar
return.

For a perfectly periodic rotation with no noise, acceleration
or jitter, the long-duration Fourier spectrum will consist of
discrete rotational harmonics.

For a twofold symmetric target rotating at f_rot, the scattering
pattern may repeat twice per revolution.

This can result in spectral line spacing of:

    2 * f_rot

For a target with N-fold rotational symmetry, corresponding
symmetry-related harmonics may appear at:

    N * f_rot

Asymmetric features, roughness and unequal scattering centers
can break this symmetry.

Compute and display:

- Rotation frequency
- Expected blade or tooth passage frequency
- Expected harmonic spacing
- Number of harmonics below theoretical tip-speed frequency
- Harmonic spacing expressed in equivalent MPH

Do not assume that the theoretical maximum instantaneous Doppler
frequency must correspond to an actual FFT bin or spectral peak.

A periodically frequency-modulated signal can also contain
sidebands beyond its maximum instantaneous frequency deviation.

Do not artificially truncate the spectrum at theoretical tip speed.

Do not suppress such components merely because they appear
physically inconvenient.

Provide optional vertical grid lines marking rotation harmonics.

Provide optional comparison between:

1. FFT of the time-domain sampled mixer waveform
2. Fourier series coefficients of the angular scattering lookup
   table, mapped to frequency according to rotation speed

These should agree under appropriate sampling and observation
conditions.

============================================================
17. USER INTERFACE
============================================================

Use a dark theme suitable for an engineering instrument.

The application should be designed for a 1920x1080 desktop screen
or larger.

Make the FFT plot the largest and most visually prominent element.

Suggested layout:

LEFT SIDEBAR:
    Target geometry controls
    Radar parameters
    Surface model selection
    Receiver parameters
    FFT settings

CENTER TOP:
    Large FFT spectrum plot

CENTER BOTTOM:
    IF waveform
    Spectrogram

RIGHT TOP:
    Animated top-down target geometry

RIGHT BOTTOM:
    Measurement summary
    True vs estimated speed
    Signal strength
    Measurement error

The TOOTH FRACTION slider should be prominently positioned and
always accessible without scrolling.

Show a small animated representation of the rotating object.

The animation should be intentionally slowed down so the user
can visually understand the geometry.

Animation playback speed must be independent of simulated physical
rotation speed.

For example, a target actually rotating at 15000 RPM may be
displayed at one revolution every four seconds.

Provide a pause button and an angle scrubber.

The user must be able to:

- Stop rotation at a specific angle.
- Inspect the instantaneous scattering contributions.
- Step forward or backward in small angular increments.
- Observe the corresponding point on the IF waveform.
- Resume animation.

When paused, changing tooth fraction should preserve the current
displayed orientation.

============================================================
18. GEOMETRY VISUALIZATION
============================================================

Provide a top-down visualization with the radar positioned below
the object and pointing upward.

Allow schematic scaling so that the radar and target are visible
simultaneously even when the actual distance is much larger than
the target diameter.

Clearly indicate when the drawing is not to physical scale.

Show:

- Rotating target
- Rotation axis
- Radar location
- Radar boresight
- Approximate antenna illumination cone
- Maximum swept diameter as a dashed circle
- Current angular position
- Optional surface normals
- Optional radar propagation rays

Provide selectable surface coloring:

1. Uniform material color
2. Signed radial velocity
3. Incident field amplitude
4. Reflected field magnitude
5. Complex reflected phase
6. Real-valued contribution to instantaneous IF
7. Visibility and occlusion

For signed radial velocity, use a diverging color scale:

    Blue = moving toward radar
    Red = moving away from radar
    Neutral = zero radial velocity

For complex phase, use a cyclic color map.

For instantaneous IF contribution, show positive and negative
contributions so that destructive interference can be understood
visually.

Provide a toggle to exaggerate surface roughness visually without
changing the actual electromagnetic simulation.

============================================================
19. ADDITIONAL DIAGNOSTIC PLOTS
============================================================

Provide a diagnostics tab with the following plots:

A. Received complex field versus target angle
B. Received field magnitude versus target angle
C. Received power versus target angle
D. Unwrapped phase versus target angle
E. Real and imaginary field components
F. Phasor diagram of individual surface contributions
G. Histogram of visible surface radial velocities
H. Histogram of amplitude-weighted radial velocities
I. Actual coherent FFT spectrum

The velocity histograms should be clearly labeled as diagnostic
quantities that are NOT equivalent to a coherent radar spectrum.

One especially useful visualization would be a complex-plane
phasor plot showing how all the individual reflected signal
contributions add together at a particular orientation.

Allow subsampling or grouping of phasors for readability.

Show the final coherent resultant as a prominent arrow.

Optionally display the ratio:

    abs(sum(E_i)) / sum(abs(E_i))

as a dimensionless coherence indicator between 0 and 1.

============================================================
20. COMPARISON AND PARAMETER SWEEPS
============================================================

Allow the user to freeze the current FFT as a reference trace.

Subsequent geometry changes should update the live spectrum while
retaining the reference trace for comparison.

Support multiple reference traces with identifiable colors.

Provide quick presets for tooth fraction:

    0%
    1%
    5%
    10%
    25%
    50%
    75%
    100%

Provide an automated tooth-fraction sweep.

For example:

    T = 0% to 100% in 1% increments

At each tooth fraction, calculate:

- FFT spectrum
- Maximum signal amplitude
- AC RMS
- Dominant frequency
- Estimated spectral edge
- Estimated speed
- True speed
- Speed error
- Detection validity

Generate a two-dimensional heatmap:

    Horizontal axis: Equivalent Doppler speed in MPH
    Vertical axis: Tooth fraction from 0% to 100%
    Color: Spectral magnitude in dB

Use a consistent absolute reference across the heatmap.

Also allow per-row normalization as a separate optional view.

Overlay the theoretical maximum tip speed as a vertical line.

This heatmap is a particularly important deliverable.

It should allow me to immediately see whether changes in geometry
cause spectral components near the true tip speed to appear,
disappear, shift or become weaker.

Additional optional parameter sweeps:

- Diameter
- RPM at constant diameter
- Diameter at constant tip speed
- Surface roughness
- Target distance
- Receiver noise level
- FFT size
- Mixer phase

Allow export of sweep data to CSV and NumPy arrays.

Allow export of heatmaps and plots to PNG.

============================================================
21. PHYSICS VALIDATION AND UNIT TESTS
============================================================

Create automated tests and a GUI-accessible validation report.

Do not consider the project complete merely because the GUI
renders an attractive spectrum.

The following validation cases are mandatory.

TEST 1: Stationary point scatterer

A stationary point scatterer must produce constant complex phase
and no AC Doppler signal.

TEST 2: Constant radial velocity

A single point scatterer moving radially at a known constant
velocity must produce the expected Doppler frequency:

    fd = 2*v/lambda

Verify the result for several velocities.

TEST 3: Perfectly smooth circular disk

A perfectly circular homogeneous disk rotating about its center,
with no roughness, asymmetry or additional scatterers, must have
a rotation-invariant electromagnetic scattering response under
the implemented quasi-static scalar model.

After DC removal, its Doppler signal should approach zero as
numerical accuracy improves.

Any residual rotational components should be investigated as
potential mesh artifacts.

Report the residual AC-to-DC ratio.

TEST 4: Single rotating point scatterer

A single point scatterer at radius r rotating at constant angular
velocity must produce a sinusoidally varying radial velocity in
the far-field approximation.

Its complex signal should approximate:

    E(t) = A * exp(j * beta * cos(omega*t))

where:

    beta = 4*pi*r/lambda

Its Fourier series magnitudes should correspond to the absolute
values of Bessel functions:

    abs(J_n(beta))

Use scipy.special.jv for the analytical comparison.

This is an important validation of the relationship between
instantaneous Doppler frequency and the actual FFT spectrum.

TEST 5: Two identical opposing point scatterers

Verify that two identical opposing scattering centers produce
the expected half-revolution symmetry and suppression of odd
rotational harmonics under ideal symmetric conditions.

TEST 6: Rotating rectangular bar

Verify 180-degree periodicity of the complex field for a centered,
uniform rectangular bar.

TEST 7: Flat plate angular response

Compare a sufficiently distant flat strip's numerical angular
scattering response to the analytical sinc-like approximation.

TEST 8: Mesh refinement

Repeat representative simulations at progressively finer surface
element spacing.

Quantify whether the field and spectrum converge.

TEST 9: Angular lookup table convergence

Compare the angular lookup table implementation against direct
per-sample calculations.

TEST 10: FFT normalization

Inject a known sinusoid and verify reported amplitude, frequency,
RMS and dBFS using different FFT windows.

TEST 11: Distance scaling

For a single point scatterer, verify that doubling distance
reduces received field amplitude by approximately a factor of four
and received power by approximately a factor of sixteen under
the assumed propagation model.

TEST 12: Reproducibility

Verify that a fixed random seed produces repeatable surface
roughness and scattering characteristics.

TEST 13: Ground-truth independence

Verify that speed estimators receive only the waveform or
spectrum, sampling parameters, instrument configuration and
permitted detection limits.

Speed estimators must not receive actual simulated target speed
or geometry as hidden inputs.

============================================================
22. PHYSICAL LIMITATIONS
============================================================

Include a clearly written section in README.md explaining what
this simulator can and cannot establish.

This is not a full-wave electromagnetic solver.

The initial model does not solve Maxwell's equations using FEM,
FDTD or method-of-moments techniques.

The simplified scattering model may be inaccurate for objects
whose dimensions are comparable to the wavelength.

At 10.525 GHz, a 10 mm feature is electrically small, while a
150 mm object is only approximately five wavelengths across.

Do not claim that this simplified model establishes the absolute
measurement accuracy of a real radar instrument.

The intended purposes are:

- Investigating qualitative scattering behavior
- Identifying potential measurement failure modes
- Studying coherent cancellation
- Comparing DSP algorithms
- Generating synthetic test waveforms
- Understanding sensitivity to geometry
- Formulating hypotheses for physical experiments

Keep all empirical or phenomenological parameters identifiable
and documented.

Distinguish analytical predictions from numerical approximations
and arbitrary simulation assumptions.

============================================================
23. IMPLEMENTATION PRIORITIES
============================================================

Implement this project incrementally.

Phase 1:
    Geometry generation
    Smooth disk-to-bar slider
    Coherent field calculation
    Angular lookup table
    Real-valued IF waveform
    FFT visualization
    Basic GUI
    Analytical point-scatterer validation

Phase 2:
    Accurate visibility and occlusion
    Geometry-based surface visualization
    Reference FFT overlays
    Spectrogram
    Automated tooth-fraction heatmap
    Validation tests

Phase 3:
    Roughness models
    Discrete edge scatterers
    Noise and analog signal conditioning
    ADC quantization
    Multiple speed estimation algorithms

Phase 4:
    Performance optimization
    Advanced diagnostics
    Parameter sweeps
    Optional bistatic geometry
    Export features
    Documentation

Complete all phases where practical.

Do not sacrifice the correctness of Phase 1 to implement
additional cosmetic features.

If implementing GPU acceleration, first establish a correct
and tested CPU reference implementation.

Run the application and automated tests.

Resolve runtime errors.

Inspect generated spectra and validation results for numerical
or physical inconsistencies.

Provide a Windows setup.bat and run.bat so I can launch the
application without manually entering Python commands.

Include a concise report of:

- Implemented functionality
- Installation instructions
- Computational performance
- Validation results
- Remaining physical approximations
- Known limitations
- Recommended physical experiments

Do not fabricate benchmark results or validation results.

The most important user experience is this:

I launch the application, see a rotating metallic object and
its radar FFT, drag a slider from a smooth circular disk through
increasingly prominent teeth until it becomes a rectangular bar,
and immediately observe how the measured spectrum changes while
the true maximum tip speed remains constant.
