// HB100 IF acquisition and Doppler processing. See docs/adc-sampling-study.md.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "radar.h"
#include "barker_common.h"
#include <cmath>

namespace barker::Radar
{
// -----------------------------------------------------------------------------
// Private types
// -----------------------------------------------------------------------------

enum class BlockStatus : uint8_t
{
    Pending, // A bounded read timed out. Check for Stop before reading again.
    Ready,
    Discontinuity,
    Fault
};

struct SpectrumPeak
{
    float bin; // Fractional position in the positive half of the spectrum.
    float snrDb;
};

// -----------------------------------------------------------------------------
// Private state
// -----------------------------------------------------------------------------

// TODO: Keep task and result queue handles here. Only the worker may touch the driver.
// Budget 8 KiB raw, 32 KiB complex FFT, 16 KiB coefficients and 16 KiB if caching Hann weights.
// We're not dumb enough to measure while the weapon is accelerating. The judge or referee
// is also trained in separating stuck robots and putting out LiPo fires. Assume steady speed.
// Use internal DMA-capable RAM for acquisition. Do not put these buffers on the task stack.

// -----------------------------------------------------------------------------
// Function Prototypes
// -----------------------------------------------------------------------------

// Future worker entry point. Never register the empty stub as a FreeRTOS task.
[[maybe_unused]] static void        task(void* context);
[[maybe_unused]] static BlockStatus readBlock(TimeUs& midpointUs);
[[maybe_unused]] static void        analyzeBlock(RadarEvent& reading);
[[maybe_unused]] static bool        transformBlock();
[[maybe_unused]] static bool        findTipPeak(SpectrumPeak& peak);
[[maybe_unused]] static float       radialSpeedMps(float bin, float sampleRateHz);
static uint8_t                      strengthPercent(float rmsCounts);
[[maybe_unused]] static void        publish(RadarEvent event);

// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

bool init()
{
    // Create the queue, then start the worker on cfg::kRadarCore. Report allocation
    // and ADC/DSP startup failures to core 1 before allowing a capture.
    return false;
}

static void task(void* context)
{
    // TODO: Initialize ADC1 continuous mode and ESP-DSP on core 0. ADC DMA needs I2S0.
    // Check the radix-2 size against CONFIG_DSP_MAX_FFT_SIZE and check FFT init status.
    //
    // Sleep on the task notification while idle. During a run, drain DMA with bounded
    // waits and check for stop even when no ADC frame arrives. One result per full block.
    // Enforce cfg::kSampleTimeoutMs through peak selection. Publish before USB.
    // Keep servicing Stop while waiting for a dump release. Never overwrite a leased buffer.
    // Publish Midpoint while acquiring, tagged with capture ID and sample index.
    // Use the ADC clock timeline. Repeat that timestamp and ID pair on Reading.
    //
    // Stop the driver, drop the partial tail, then publish End after all complete results.
    // On failure also shut down the driver before posting Fault.
}

// -----------------------------------------------------------------------------
// Capture control
// -----------------------------------------------------------------------------

bool requestStart(CaptureId id)
{
    // Notify the worker with a nonzero run ID. Only one run can be outstanding.
    // Flush old DMA data and start sample numbering at zero on each new run.
    return false;
}

bool requestStop(CaptureId id, TimeUs releasedUs)
{
    // Reject blocks ending after releasedUs, even if DMA drained after the MOSFET went low.
    // Never lose a quick press/release if the worker hasn't consumed Start yet.
    // A cancelled start still needs a matching terminal event to close the run.
    return false;
}

bool receive(RadarEvent& event)
{
    // Try one queue read with no wait. Never pass a pointer to an ADC block.
    return false;
}

// -----------------------------------------------------------------------------
// Optional USB diagnostics
// -----------------------------------------------------------------------------

void setDumpEnabled(bool enabled)
{
    // Default off. Notify the worker on start and stop commands. Cancel queued views on disable.
}

bool acquireDump(SampleDump& view)
{
    // Nonblocking handoff of one complete window, including low-confidence results.
    // Cli emits RADARIF lines with raw counts and all N magnitudes. See docs/usb-debugging.md.
    // Preserve the original counts and complex values, even for a rejected peak.
    return false;
}

void releaseDump()
{
    // Acknowledge completion or cancellation. No pointers remain usable after this.
}

// -----------------------------------------------------------------------------
// ADC and signal processing on core 0
// -----------------------------------------------------------------------------

static BlockStatus readBlock(TimeUs& midpointUs)
{
    // Accumulate kFftSize consecutive ADC1 samples in the worker's input buffer.
    // Validate channel tags and preserve partial reads across timeouts. On overflow,
    // invalidate that attempt. Do not infer skipped indices from elapsed time.
    return BlockStatus::Fault;
}

static void analyzeBlock(RadarEvent& reading)
{
    // The worker supplies capture, index and midpoint. Fill in speed, strength and
    // validity. Return an invalid reading for a rejected block so time still advances.
    // Strength is RMS of the IF signal after subtracting the block mean, before Hann.
    // Keep the original RMS. Use the two sine references in cfg for the 0..150% scale.
    reading.strengthPercent = strengthPercent(reading.ifRmsCounts);
    // Peak SNR may inform confidence. It does not drive the signal strength plot.
}

static bool transformBlock()
{
    // Check clipping before subtracting the measured DC bias. Apply the Hann window,
    // fill the imaginary components with zero and run dsps_fft2r_fc32 followed by
    // dsps_bit_rev_fc32. Pause acquisition until the sample is finished.
    return false;
}

static bool findTipPeak(SpectrumPeak& peak)
{
    // Experimental. We have no evidence yet that this identifies the blade tip.
    // Estimate the local noise floor over the positive Doppler band. Look for the
    // highest credible frequency. The strongest return may be from the hub.
    // Reject isolated noise and check for harmonics before interpolating the bin.
    return false;
}

static float radialSpeedMps(float bin, float sampleRateHz)
{
    // Convert bin * actual sample rate / FFT size to Hz, then fD * c / (2 * carrierHz)
    // to radial m/s. A 9408 Hz test tone at 30 kS/s should peak near bin 1285 of 4096.
    // 300 MPH is a validation target. Keep credible higher results within the usable IF band.
    // Exercise the math with synthetic ADC buffers when real high-speed testing is impractical.
    return {};
}

static uint8_t strengthPercent(float rmsCounts)
{
    constexpr float low  = cfg::kSignalZeroPeakCounts / 1.41421356237f;
    constexpr float high = cfg::kSignal150PeakCounts / 1.41421356237f;
    static_assert(low > 0 && high > low);
    if (!(rmsCounts > low))
    {
        return 0;
    }
    if (rmsCounts >= high)
    {
        return 150;
    }
    return static_cast<uint8_t>(150.0f * logf(rmsCounts / low) / logf(high / low));
}

static void publish(RadarEvent event)
{
    // Queue by value without waiting for the screen. If full, drop the oldest
    // queued reading and update the drop count. Never lose End or Fault.
}

// -----------------------------------------------------------------------------
// Angle correction on core 1
// -----------------------------------------------------------------------------

bool compensate(float radialMps, float elevationDeg, float& tipMps)
{
    // For an upward or level beam keep radial speed unchanged. The yellow and orange
    // ground colors are warnings only. The +/-45 degree display scale is independent.
    // The blade velocity is assumed horizontal and aligned with the horizontal
    // projection of the beam. Divide by cos(elevation) only for a usable angle.
    // Reject nonfinite or near-vertical inputs. We cannot infer horizontal aiming error.
    return false;
}
} // namespace barker::Radar
