// One column per measurement attempt, regardless of elapsed time. Drawing should never change the stored history.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "plot.h"
#include "barker_common.h"
#include "sprites.h"
#include <M5GFX.h>
#include <cmath>

namespace barker::Plot
{
// -----------------------------------------------------------------------------
// Configuration
// -----------------------------------------------------------------------------

constexpr int kLimitHeight = cfg::kBaselineY - cfg::kLimitLineY;
constexpr int kDashWidth   = 10;
constexpr int kDashGap     = 3;
constexpr int kTextCenterY = (cfg::kReadoutY + cfg::kSignalDividerY) / 2;
static_assert(cfg::kSignalDividerY + 1 + cfg::kSignalHeight == cfg::kButtonDividerY);

// -----------------------------------------------------------------------------
// Function Prototypes
// -----------------------------------------------------------------------------

static void drawColumn(Canvas& canvas, int x, const PlotColumn& column, const Settings& settings, float pixelsPerMps);
static void
drawReadout(Canvas& canvas, int width, const History& history, const Settings& settings, const PlotColumn* selected);
static void     drawSpeed(Canvas& canvas, int x, const PlotColumn& column, const Settings& settings, bool selected);
static int      plotWidth(bool compensated);
static Color565 strengthColor(int percent);

// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

void draw(Canvas& canvas, const History& history, const Settings& settings, bool compensated)
{
    const int width = plotWidth(compensated);
    canvas.fillRect(0, 0, width, cfg::kButtonY, cfg::kBackground);
    canvas.drawFastHLine(0, cfg::kBaselineY, width, cfg::kWhite);
    canvas.drawFastHLine(0, cfg::kSignalDividerY, width, cfg::kDivider);
    canvas.drawFastHLine(0, cfg::kButtonDividerY, width, cfg::kDivider);

    // Put the dashed guide behind the bars. Even a sample exactly at the limit
    // should have an entirely green bar, regardless of where a dash falls.
    for (int x = 0; x < width; x += kDashWidth + kDashGap)
    {
        const int remaining = width - x;
        canvas.drawFastHLine(x, cfg::kLimitLineY, remaining < kDashWidth ? remaining : kDashWidth, cfg::kLimitLine);
    }

    // Only the scale changes with the limit. At 240 MPH the 120 pixels below
    // the guide are worth 2 MPH each. Saved settings enforce a nonzero limit.
    const float       limitMps     = Utils::toMps(settings.limitTenths / 10.0f, settings.unit);
    const float       pixelsPerMps = kLimitHeight / limitMps;
    const PlotColumn* selected     = nullptr;
    for (int x = width - 1; x >= 0; --x)
    {
        const int slot = slotAt(history, x, compensated);
        if (slot < 0)
        {
            break; // All remaining columns to the left have never been filled.
        }
        const auto& column = history.columns[slot];
        if (slot == history.selected)
        {
            // Leave a visible cursor even on an empty sample. Don't draw over
            // the numbers or the horizontal dividers between the two plots.
            selected = &column;
            canvas.drawFastVLine(x, 0, cfg::kBaselineY, cfg::kSelected);
            canvas.drawFastVLine(x, cfg::kSignalDividerY + 1, cfg::kSignalHeight, cfg::kSelected);
        }
        else if (column.kind == ColumnKind::Reading)
        {
            drawColumn(canvas, x, column, settings, pixelsPerMps);
        }
        // Rejected readings and run separators occupy one blank column each.
    }
    drawReadout(canvas, width, history, settings, selected);
}

int16_t slotAt(const History& history, int16_t x, bool compensated)
{
    // Measure from the right edge for both painting and touch. The horizon
    // reduces the visible window to 270 entries. The ring still wraps at 320.
    const int age = plotWidth(compensated) - 1 - x;
    if (x < 0 || age < 0 || age >= history.count)
    {
        return -1;
    }
    const int slot = history.next - 1 - age;
    return slot < 0 ? slot + constants::kHistoryCapacity : slot;
}

// -----------------------------------------------------------------------------
// Speed and signal bars
// -----------------------------------------------------------------------------

static void drawColumn(Canvas& canvas, int x, const PlotColumn& column, const Settings& settings, float pixelsPerMps)
{
    const int height = lroundf(fminf(column.speedMps * pixelsPerMps, cfg::kBaselineY));
    if (Utils::overLimit(column.speedMps, settings))
    {
        // The buzzer and the plot compare the full precision reading. A tiny
        // overspeed may round to zero extra pixels, but must still show red.
        const int extra = height > kLimitHeight ? height - kLimitHeight : 1;
        canvas.drawFastVLine(x, cfg::kLimitLineY, kLimitHeight, cfg::kYellow);
        canvas.drawFastVLine(x, cfg::kLimitLineY - extra, extra, cfg::kRed);
    }
    else if (height > 0)
    {
        canvas.drawFastVLine(x, cfg::kBaselineY - height, height, cfg::kGreen);
    }

    // Keep the original IF calibration (up to 150%) in history. Only the
    // drawing saturates at 100%, one row for each complete ten percent.
    const int percent = column.strengthPercent > 100 ? 100 : column.strengthPercent;
    const int rows    = percent * cfg::kSignalHeight / 100;
    if (rows > 0)
    {
        canvas.drawFastVLine(x, cfg::kButtonDividerY - rows, rows, strengthColor(percent));
    }
}

// -----------------------------------------------------------------------------
// Readout
// -----------------------------------------------------------------------------

static void
drawReadout(Canvas& canvas, int width, const History& history, const Settings& settings, const PlotColumn* selected)
{
    canvas.drawPng(sprite_max, SPRITE_MAX_BYTES, 0, cfg::kReadoutY);

    // The canvas is shared with the configuration page and horizon. Keep font
    // size, color and alignment local to this layer, even on a screen change.
    const auto style = canvas.getTextStyle();
    canvas.setTextSize(1);
    canvas.setTextPadding(0);
    canvas.setTextDatum(middle_left);
    drawSpeed(canvas, SPRITE_MAX_WIDTH + 1, history.maximum, settings, false);
    canvas.setTextDatum(middle_right);
    drawSpeed(canvas, width - 1, selected ? *selected : history.latest, settings, selected != nullptr);

    // Anchor the labels between the two numeric fields. They stay put as
    // the digits change width, even when a new MAX scrolls off the left.
    const int center = (SPRITE_MAX_WIDTH + width) / 2;
    canvas.setTextDatum(middle_center);
    canvas.setTextColor(cfg::kWhite);
    canvas.drawString("SPEED", center, kTextCenterY - 6, &fonts::Font0);
    canvas.drawString(Utils::unitLabel(settings.unit), center, kTextCenterY + 6, &fonts::Font0);
    canvas.setTextStyle(style);
}

static void drawSpeed(Canvas& canvas, int x, const PlotColumn& column, const Settings& settings, bool selected)
{
    // MAX and the current reading age independently. Red wins over blue for
    // a selected overspeed, but its cursor always remains blue.
    const bool valid = column.kind == ColumnKind::Reading;
    const bool over  = valid && Utils::overLimit(column.speedMps, settings);
    canvas.setTextColor(over ? cfg::kRed : selected ? cfg::kSelected : cfg::kWhite);
    char       text[16];
    const bool formatted =
        valid && Utils::formatSpeed(text, sizeof(text), Utils::toDisplaySpeed(column.speedMps, settings.unit), false);
    canvas.drawString(formatted ? text : "---", x, kTextCenterY, &fonts::Font4);
}

// -----------------------------------------------------------------------------
// Small helpers
// -----------------------------------------------------------------------------

static int plotWidth(bool compensated)
{
    return constants::kDisplayWidth - (compensated ? cfg::kHorizonWidth : 0);
}

static Color565 strengthColor(int percent)
{
    // Interpolate the RGB565 channels through red (10%), yellow (50%) and
    // green (100%). Each column is solid so a 1-pixel bar still reads as red.
    if (percent <= 10)
    {
        return cfg::kRed;
    }
    if (percent < 50)
    {
        return cfg::kRed | (((percent - 10) * 63 / 40) << 5);
    }
    return cfg::kGreen | (((100 - percent) * 31 / 50) << 11);
}
} // namespace barker::Plot
