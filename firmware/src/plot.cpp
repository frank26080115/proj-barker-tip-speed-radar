// One column per measurement attempt, regardless of elapsed time. Drawing should never change the stored history.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "plot.h"
#include "barker_common.h"
#include "sprites.h"

namespace barker::Plot
{
// -----------------------------------------------------------------------------
// Function Prototypes
// -----------------------------------------------------------------------------

[[maybe_unused]] static void
drawColumn(Canvas& canvas, int16_t x, const PlotColumn& column, const Settings& settings, bool selected);
[[maybe_unused]] static void
drawReadout(Canvas& canvas, int16_t width, const History& history, const Settings& settings);

// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

void draw(Canvas& canvas, const History& history, const Settings& settings, bool compensated)
{
    // Draw the zero line at row 159, the dashed dark red limit at 39 and the grey
    // dividers at 188 and 199. Leave the horizon's 50 pixels clear when enabled.
    // Walk visible columns newest first. Speed and strength must line up at each X.
    // Finish with the selected slice and the numeric row. The GUI adds the battery.
}

int16_t slotAt(const History& history, int16_t x, bool compensated)
{
    // Share this mapping between touch and drawing. The newest slot is just before
    // history.next and appears at X=319 or 269. Unfilled space returns -1. A gap is
    // selectable, but has no numeric reading. Never stretch 320 samples into 270.
    return -1;
}

// -----------------------------------------------------------------------------
// Speed and signal bars
// -----------------------------------------------------------------------------

static void drawColumn(Canvas& canvas, int16_t x, const PlotColumn& column, const Settings& settings, bool selected)
{
    // Map 0..limit to 120 pixels and clip taller bars at the top. The saved
    // limit is at least 50.0 in the selected unit.
    // At or below the limit use green. Above, use yellow below the line with at least
    // one red pixel above it. Use the same unrounded comparison as the audible warning.
    // IF RMS strength grows upwards through rows 189..198, red to yellow to green.
    // Display min(strengthPercent, 100) * cfg::kSignalHeight / 100. Preserve 150% in history.
    // Gaps and separators leave both plots empty. The selected slice stays blue.
}

// -----------------------------------------------------------------------------
// Readout
// -----------------------------------------------------------------------------

static void drawReadout(Canvas& canvas, int16_t width, const History& history, const Settings& settings)
{
    // Put sprite_max at (0,160), then the independent MAX and latest/selected
    // readings in Font4. Center SPEED over MPH or KM/H in Font0. Show dashes for a gap.
    // Use one decimal, no leading zeroes. Check both numbers separately for overspeed.
    // Red takes precedence over selection blue.
}
} // namespace barker::Plot
