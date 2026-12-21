// Live aiming aid on the right of the dashboard.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "artificial_horizon.h"
#include "barker_common.h"
#include <M5GFX.h>
#include <cmath>
#include <cstdio>

namespace barker::ArtificialHorizon
{
// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

void draw(Canvas& canvas, const Attitude& live)
{
    // This strip overlays the right ends of the plots and the dividers. Keep
    // all 320 pixels of the button row below it available for the three icons.
    constexpr int w        = cfg::kHorizonWidth;
    constexpr int x        = constants::kDisplayWidth - w;
    constexpr int h        = cfg::kButtonY;
    constexpr int y        = cfg::kHorizonCenterY;
    const float   angle    = live.elevationDeg;
    char          text[16] = "---";
    if (live.valid && std::isfinite(angle))
    {
        // Aim up 22.5 degrees and we get 150 rows of sky. Clip only the
        // boundary at +/-45 degrees. The readout follows the full tilt.
        const float fraction = fmaxf(-1.0f, fminf(1.0f, angle / cfg::kHorizonHalfRangeDeg));
        const int   edge     = y + lroundf((fraction > 0 ? h - y : y) * fraction);
        const auto  ground   = angle < cfg::kGroundOrangeBelowDeg   ? cfg::kOrange
                               : angle < cfg::kGroundYellowBelowDeg ? cfg::kYellow
                                                                    : cfg::kGround;
        if (edge > 0)
        {
            canvas.fillRect(x, 0, w, edge, cfg::kSky);
        }
        if (edge < h)
        {
            canvas.fillRect(x, edge, w, h - edge, ground);
        }
        canvas.drawFastHLine(x, y, w, cfg::kRed);

        // M5GFX Font2 puts its degree symbol in the grave accent slot (0x60).
        // Avoid showing "-0.0" while hovering just below level.
        // Show downward tilt as positive. Only the readout reverses elevation.
        snprintf(text, sizeof(text), "%.1f\x60", fabsf(angle) < 0.05f ? 0.0f : -angle);
    }
    else
    {
        // Never show a level horizon for a missing measurement.
        canvas.fillRect(x, 0, w, h, cfg::kBackground);
    }

    const auto style = canvas.getTextStyle();
    canvas.setTextSize(1);
    canvas.setTextPadding(0);
    canvas.setTextDatum(bottom_center);
    canvas.setTextColor(cfg::kRed);
    canvas.drawString(text, x + w / 2, y - 2, &fonts::Font2);
    canvas.setTextStyle(style);
}
} // namespace barker::ArtificialHorizon
