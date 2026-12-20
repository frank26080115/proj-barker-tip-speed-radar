// Live aiming aid on the right of the dashboard.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "artificial_horizon.h"
#include "barker_common.h"
#include <M5GFX.h>
#include <cmath>

namespace barker::ArtificialHorizon
{
// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

void draw(Canvas& canvas, const Attitude& live)
{
    const int   w = canvas.width(), h = canvas.height();
    const int   y      = cfg::kHorizonCenterY;
    const float angle  = live.elevationDeg;
    const int   edge   = y + lroundf(y * fmaxf(-1, fminf(1, angle / cfg::kHorizonHalfRangeDeg)));
    const auto  ground = angle < cfg::kGroundOrangeBelowDeg   ? cfg::kOrange
                         : angle < cfg::kGroundYellowBelowDeg ? cfg::kYellow
                                                              : cfg::kGround;
    canvas.fillScreen(cfg::kSky);
    if (edge < h)
    {
        canvas.fillRect(0, edge, w, h - edge, ground);
    }
    canvas.drawFastHLine(0, y, w, cfg::kRed);
    canvas.setTextDatum(bottom_center);
    canvas.setTextColor(cfg::kRed);
    char text[16];
    snprintf(text, sizeof(text), "%.1f", angle);
    canvas.drawString(text, w / 2 - 2, y - 2);
    canvas.drawCircle(w / 2 + canvas.textWidth(text) / 2 + 1, y - 9, 1, cfg::kRed);
    // Clip to X=270..319, Y=0..199. Fill sky blue and ground dark green. At level,
    // split them equally. Looking up 22.5 degrees gives 150 rows of sky.
    // We normally point down, so ground dominates. Color the whole ground orange
    // below -30 degrees, yellow below -22, otherwise dark green. Keep the sky blue.
    // Move the boundary with beam elevation. Keep the red reference fixed at Y=100.
    //
    // Draw the red signed elevation just above the reference with a degree symbol
    // and one decimal. Clip the graphic beyond +/-45 degrees, not the number.
    // Make a stale or missing attitude obvious instead of showing a false level.
}
} // namespace barker::ArtificialHorizon
