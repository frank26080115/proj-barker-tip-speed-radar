// The laser and HB100 are independently switched. Never cycle radar power to blink the laser.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "laser.h"
#include "barker_common.h"

namespace barker::Laser
{
// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

void init()
{
    // Set the inactive output level first. Remain off during boot and on startup failure.
}

void poll(TimeUs nowUs, LaserMode mode, Screen screen, bool radarHeld, bool compensated)
{
    // Configuration, Off or neither aiming nor measuring always wins. Cancel any blink.
    // Otherwise Continuous stays on. In Blink start with the on phase and alternate
    // kLaserOnMs / kLaserOffMs from a deadline. Don't restart the phase on every poll.
    // Use actual button state, independent of the minimum icon flash and stop handshake.
}

void off()
{
    // Force the gate inactive and forget the blink phase. Also used on shutdown.
}
} // namespace barker::Laser
