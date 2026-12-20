// Live aiming aid on the right of the dashboard.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "artificial_horizon.h"
#include "barker_common.h"

namespace barker::ArtificialHorizon
{
// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

void draw(Canvas& canvas, const Attitude& live)
{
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
