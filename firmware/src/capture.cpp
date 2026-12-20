// Own the radar power gate, match each measurement to its attitude and keep the
// display history on core 1. The ADC worker never edits anything in this file.

#include "capture.h"
#include "barker_common.h"
#include "cli.h"
#include "feedback.h"
#include "imu.h"
#include "radar.h"
#include <Arduino.h>
#include <cmath>

namespace barker::Capture
{
// -----------------------------------------------------------------------------
// State
// -----------------------------------------------------------------------------

static History      readings{};
static uint32_t     changes;
static bool         compensationEnabled;
static bool         workerReady, failed;
static bool         requested, discarded;
static CapturePhase state = CapturePhase::Idle;
static CaptureId    run;
static TimeUs       settledAt;
static SampleIndex  expected;
static Attitude     snapshot;
static SampleIndex  snapshotIndex;

static void beginRun(TimeUs nowUs);
static void power(bool on);
static void consume(const RadarEvent& event);
static void recordGaps(SampleIndex next);
static void recordReading(const RadarEvent& event);
static void append(const PlotColumn& column);

// -----------------------------------------------------------------------------
// Main flow
// -----------------------------------------------------------------------------

bool init()
{
    pinMode(hw::kRadarEnablePin, OUTPUT);
    power(false);
    workerReady = Radar::init();
    failed      = !workerReady;
    return workerReady;
}

void poll(TimeUs nowUs)
{
    // Never skip straight to the newest reading. An older queued result might
    // be the only overspeed during the whole run.
    RadarEvent event;
    while (Radar::receive(event))
    {
        if (event.capture == run && (state == CapturePhase::Sampling || state == CapturePhase::Stopping))
        {
            consume(event);
        }
    }

    // A quick second press may arrive before the previous End. Always finish
    // that handshake before switching the power back on for a fresh run.
    if (state == CapturePhase::Idle && requested)
    {
        beginRun(nowUs);
    }
    if (state == CapturePhase::Settling && nowUs >= settledAt)
    {
        if (Radar::requestStart(run))
        {
            state = CapturePhase::Sampling;
        }
        else
        {
            power(false);
            requested = false;
            failed    = true;
            state     = CapturePhase::Idle;
        }
    }
}

// -----------------------------------------------------------------------------
// Controls
// -----------------------------------------------------------------------------

void setHeld(bool down, TimeUs nowUs)
{
    if (down == requested || !workerReady)
    {
        return;
    }
    requested = down;
    if (down)
    {
        select(-1);
        if (state == CapturePhase::Idle)
        {
            beginRun(nowUs);
        }
        return;
    }

    // Timestamp the last acceptable ADC conversion BEFORE cutting the supply.
    // The final FFT might still be running. Its input and any USB lease are in
    // RAM and do not require the HB100 to stay on.
    if (state == CapturePhase::Sampling)
    {
        Radar::requestStop(run, nowUs);
        state = CapturePhase::Stopping;
    }
    else if (state == CapturePhase::Settling)
    {
        // The worker never saw Start, so there will be no End to wait for.
        state = CapturePhase::Idle;
    }
    power(false);
}

void clear(TimeUs nowUs)
{
    setHeld(false, nowUs);
    // A queued result or End must not restore a deleted MAX or add a separator
    // to an empty plot. Still drain the run so another one can start.
    discarded     = true;
    snapshot      = {};
    readings.next = readings.count = 0;
    readings.latest = readings.maximum = {};
    readings.selected                  = -1;
    ++changes;
}

void setCompensation(bool enabled, TimeUs nowUs)
{
    if ((enabled && !Imu::available()) || enabled == compensationEnabled)
    {
        return;
    }
    compensationEnabled = enabled;
    clear(nowUs);
}

void select(int16_t slot)
{
    if (state == CapturePhase::Idle && slot >= -1 && slot < readings.count && slot != readings.selected)
    {
        readings.selected = slot;
        ++changes;
    }
}

// -----------------------------------------------------------------------------
// Capture lifecycle
// -----------------------------------------------------------------------------

static void beginRun(TimeUs nowUs)
{
    if (++run == 0)
    {
        ++run; // Zero is the worker's idle ID.
    }
    discarded = failed = false;
    expected           = 0;
    snapshot           = {};
    Feedback::beginCapture();
    power(true);
    settledAt = nowUs + cfg::kRadarSettleMs * constants::kUsPerMs;
    state     = CapturePhase::Settling;
}

static void consume(const RadarEvent& event)
{
    if (event.kind == RadarEventKind::Midpoint)
    {
        // Freeze the live attitude now, before the second half of the window
        // and the FFT. Later tilting the device moves only the horizon.
        snapshot      = Imu::latest();
        snapshotIndex = event.index;
        return;
    }

    if (!discarded && event.index >= expected)
    {
        recordGaps(event.index);
        if (event.kind == RadarEventKind::Reading)
        {
            recordReading(event);
            ++expected;
            return;
        }
    }
    if (event.kind == RadarEventKind::Reading)
    {
        Cli::onReading(event, 0, false);
        return;
    }

    // Terminal markers carry the next sample number, so even a dropped final
    // reading can be represented. Blank separators never overwrite either number.
    power(false);
    if (event.kind == RadarEventKind::Fault)
    {
        failed    = true;
        requested = false;
    }
    if (!discarded)
    {
        PlotColumn spacer{};
        spacer.kind = ColumnKind::Separator;
        for (int i = 0; i < cfg::kRunSeparatorColumns; ++i)
        {
            append(spacer);
        }
    }
    state = CapturePhase::Idle;
}

static void recordGaps(SampleIndex next)
{
    if (next == expected)
    {
        return;
    }
    // Missing sequence numbers mean lost measurements. A long USB transfer
    // with consecutive numbers is fine and mustn't add columns.
    const auto missing = next - expected;
    for (SampleIndex i = 0; i < missing && i < constants::kHistoryCapacity; ++i)
    {
        append({});
    }
    readings.latest = {};
    Feedback::onReading(0, false, false);
    expected = next;
}

static void recordReading(const RadarEvent& event)
{
    PlotColumn       column{};
    const TimeUs     delta     = snapshot.measuredUs - event.midpointUs;
    constexpr TimeUs tolerance = cfg::kMaxAttitudeAgeMs * constants::kUsPerMs;
    if (snapshotIndex == event.index && snapshot.valid && delta >= -tolerance && delta <= tolerance)
    {
        column.attitude = snapshot;
    }
    snapshot = {};

    bool valid      = event.valid && std::isfinite(event.radialMps) && event.radialMps >= 0;
    column.speedMps = event.radialMps;
    if (valid && compensationEnabled)
    {
        // Pointing up is the quick bypass. A missing angle, on the other hand,
        // is an invalid measurement and should never silently become zero tilt.
        valid = column.attitude.valid;
        if (valid && column.attitude.elevationDeg < 0)
        {
            valid = Radar::compensate(event.radialMps, column.attitude.elevationDeg, column.speedMps);
            column.correctionApplied = valid;
        }
    }
    if (valid)
    {
        column.kind            = ColumnKind::Reading;
        column.strengthPercent = event.strengthPercent;
        if (readings.maximum.kind != ColumnKind::Reading || column.speedMps > readings.maximum.speedMps)
        {
            readings.maximum = column;
        }
    }

    // A rejected sample still occupies a column, with dashes in the readout.
    // Only live, confident samples can sound the warning. Selection is silent.
    append(column);
    readings.latest = column;
    Feedback::onReading(event.midpointUs, valid, valid && Utils::overLimit(column.speedMps, settings));
    Cli::onReading(event, column.speedMps, valid);
}

// -----------------------------------------------------------------------------
// Ring and read-only UI access
// -----------------------------------------------------------------------------

static void append(const PlotColumn& column)
{
    readings.columns[readings.next] = column;
    readings.next                   = (readings.next + 1) % constants::kHistoryCapacity;
    if (readings.count < constants::kHistoryCapacity)
    {
        ++readings.count;
    }
    ++changes;
}

static void power(bool on)
{
    digitalWrite(hw::kRadarEnablePin, on == hw::kRadarEnableHigh);
}

CapturePhase phase()
{
    return state;
}

bool compensated()
{
    return compensationEnabled && Imu::available();
}

bool held()
{
    return requested;
}

bool faulted()
{
    return failed;
}

uint32_t revision()
{
    return changes;
}

const History& history()
{
    return readings;
}
} // namespace barker::Capture
