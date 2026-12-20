// Join radar events with attitude on core 1. No other module writes plot history.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "capture.h"
#include "barker_common.h"
#include "feedback.h"
#include "imu.h"
#include "radar.h"

namespace barker::Capture
{
// -----------------------------------------------------------------------------
// Private state
// -----------------------------------------------------------------------------

// Placeholder for the fixed 320-column ring. Keep MAX and latest outside the scrolling data.
static History readings{};
static bool    compensationEnabled;
// TODO: Track the requested button state, phase, settling deadline, active capture ID,
// next expected sample index and whether this run was discarded while stopping.
// Keep one pending angle tagged with capture ID and sample index until Reading arrives.

// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

bool init()
{
    // Establish the radar gate's inactive level before enabling the output.
    // Initialize the worker with the radar off. Stay idle if initialization fails.
    return false;
}

void poll(TimeUs nowUs)
{
    // After settling, requestStart once. Drain pending RadarEvents before the next draw.
    // Process EVERY reading, even if several arrived while the screen was being sent.
    //
    // Midpoint: latch Imu::latest() with the capture ID and index. Compare the sensor
    // timestamp to the ADC midpoint using cfg::kMaxAttitudeAgeMs. Never advance the plot here.
    //
    // Reading: match that exact pair of IDs and save the snapshot in the PlotColumn.
    // In compensation mode a stale or missing angle invalidates the reading. Correct only
    // negative elevations, flag the correction and use the final speed for MAX and feedback.
    // Never recompute old speeds. Copy the whole column into latest and MAX when applicable.
    // Call Cli::onReading(event, finalSpeedMps, valid) before Cli::poll for every result.
    // One column per attempt, including invalid readings. No filler for time between attempts.
    //
    // End: append two separators without changing latest or MAX. On Fault ensure power is off.
    // Discard orphaned snapshots. Ignore stale readings and complete the stop handshake
    // even after clear or a mode change. Never wait for a USB write.
    // Service a pending fresh press only once the previous capture has stopped.
}

// -----------------------------------------------------------------------------
// Controls
// -----------------------------------------------------------------------------

void setHeld(bool held, TimeUs nowUs)
{
    // Press: clear selection, allocate a fresh ID, rearm the warning, power up and settle.
    // On release request stop and switch the MOSFET off immediately, before any more USB
    // work. Cancel a pending start during settling. End closes the run after complete results.
}

void clear()
{
    // Reset the ring in place. A temporary History would exceed the loop task stack.
    readings.count = readings.next = 0;
    readings.latest = readings.maximum = {};
    readings.selected                  = -1;
    // Clear history, selection, latest and MAX immediately. Invalidate pending readings
    // from this run and stop it. Never let its trailing separators repopulate the plot.
}

void setCompensation(bool enabled)
{
    if ((enabled && !Imu::available()) || enabled == compensationEnabled)
    {
        return;
    }
    compensationEnabled = enabled;
    clear();
    // The angle button clears history, MAX and selection. Pointing up only bypasses
    // correction on that sample. It never changes the mode or clears the plot.
}

void select(int16_t slot)
{
    // Latch a valid ring position while idle. Selecting a gap is allowed and shows dashes.
}

// -----------------------------------------------------------------------------
// Read-only UI access
// -----------------------------------------------------------------------------

CapturePhase phase()
{
    return CapturePhase::Idle;
}

bool compensated()
{
    return compensationEnabled && Imu::available();
}

const History& history()
{
    return readings;
}
} // namespace barker::Capture
