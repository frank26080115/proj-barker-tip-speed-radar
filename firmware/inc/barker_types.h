#pragma once

#include "barker_consts.h"
#include "barker_defs.h"

namespace barker
{
// -----------------------------------------------------------------------------
// Settings and controls
// -----------------------------------------------------------------------------

enum class SpeedUnit : uint8_t
{
    Mph,
    Kmh
};
enum class LaserMode : uint8_t
{
    Off,
    Continuous,
    Blink
};
enum class Screen : uint8_t
{
    Dashboard,
    Configure
};
enum class Button : uint8_t
{
    Left,
    Center,
    Right
};

// Only these fields persist. Keep the exact digit the operator picked, e.g. 2500 for 250.0 MPH.
// Do not write compiler padding or a whole application state object to flash.
struct Settings
{
    uint16_t  limitTenths;
    SpeedUnit unit;
    LaserMode laserMode;
};

// One snapshot per UI pass. Press and release edges are consumed once, even during a screen change.
struct ButtonState
{
    bool   down;
    bool   pressed;
    bool   released;
    TimeUs pressedAtUs;
};

struct Input
{
    ButtonState left, center, right;
    int16_t     touchX, touchY;
    bool        touchDown, touchPressed;
};

struct PngIcon
{
    const uint8_t* data;
    uint32_t       bytes;
    uint16_t       width, height;
};

// -----------------------------------------------------------------------------
// Core 0 to core 1
// -----------------------------------------------------------------------------

// Optional USB dump. The worker retains both arrays until core 1 releases the view.
struct SampleDump
{
    CaptureId       capture;
    SampleIndex     index;
    float           sampleRateHz;
    uint32_t        count;
    uint32_t        acquisitionUs, fftUs, totalUs;
    const uint16_t* raw;
    const float*    bins; // 2 * count floats, interleaved real and imaginary.
};

enum class RadarEventKind : uint8_t
{
    Midpoint, // Latch the live angle for this capture and index. No plot advance.
    Reading,
    End,
    Fault
};

// Queue events by value. Only the optional SampleDump view borrows completed buffers.
// A rejected reading still consumes a sample index. End and Fault close the run.
// The index on a terminal event is the next index, so even trailing gaps are detectable.
struct RadarEvent
{
    CaptureId      capture;
    SampleIndex    index;
    TimeUs         midpointUs;
    float          radialMps;
    float          ifRmsCounts; // Pre-window, after DC removal. Independent of peak confidence.
    uint32_t       droppedReadings;
    uint32_t       adcOverflows;
    RadarEventKind kind;
    uint8_t        strengthPercent;
    bool           valid;
};

// -----------------------------------------------------------------------------
// Core 1 only
// -----------------------------------------------------------------------------

struct Attitude
{
    TimeUs measuredUs;
    float  elevationDeg; // Signed angle of the radar beam above horizontal, independent of roll.
    float  rollDeg;
    float  pitchDeg;
    float  yawDeg; // Relative heading only. Six-axis fusion has no absolute yaw reference.
    bool   valid;
};

enum class CapturePhase : uint8_t
{
    Idle,
    Settling,
    Sampling,
    Stopping
};
enum class ColumnKind : uint8_t
{
    Gap,
    Reading,
    Separator
};

struct PlotColumn
{
    Attitude   attitude;          // Snapshot at the ADC midpoint. Also retained by latest and MAX.
    bool       correctionApplied; // False for level, upward or disabled compensation.
    float      speedMps;          // Final speed. Never apply the live angle when redrawing.
    uint8_t    strengthPercent;
    ColumnKind kind;
};

// Capture owns the ring. Plot receives a read-only view and never moves the write position.
// Empty columns and separators are distinct from a valid measurement of 0 MPH.
struct History
{
    PlotColumn columns[constants::kHistoryCapacity];
    uint16_t   next;
    uint16_t   count;
    PlotColumn latest;
    PlotColumn maximum;
    int16_t    selected = -1; // Physical ring slot, only used while stopped.
};
} // namespace barker
