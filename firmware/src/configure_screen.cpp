// Speed limit, units and laser mode share one screen and one Save action.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "configure_screen.h"
#include "barker_common.h"
#include "sprites.h"

namespace barker::ConfigureScreen
{
// -----------------------------------------------------------------------------
// Private state
// -----------------------------------------------------------------------------

static Settings pending = cfg::kDefaultSettings;

// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

void open(const Settings& saved)
{
    // Copy the saved settings and wait for the original five-second hold to end.
    // Ignore its release. The next distinct press can discard the draft.
}

Action poll(const Input& input)
{
    // Left discards, right saves, center is unused. Only act on a fresh touch.
    // Give each +/- target the width of its digit. The decimal point isn't editable.
    // Change just that digit, wrapping 9 <-> 0 without carrying into its neighbors.
    //
    // Change only the unit label when tapped. 250.0 MPH becomes 250.0 KM/H.
    // Let the operator edit digits in any order. Require 050.0..999.9 on Save.
    // Any tap in the laser strip cycles Continuous -> Blink -> Off -> Continuous.
    // Change the draft icon only. Holding it down must not advance it again.
    return Action::Editing;
}

const Settings& draft()
{
    return pending;
}

void draw(Canvas& canvas)
{
    // Center "Configure Speed Limit". Use four fixed digit positions with leading
    // zeroes and the decimal before tenths. Outline the selected unit in green.
    // Use the laser-mode-on, laser-mode-blink or laser-mode-off graphic at (299,44).
    // Regenerate sprites from gfx before referencing the new laser symbols.
    // Gui draws the two outside controls in their usual dashboard positions.
}
} // namespace barker::ConfigureScreen
