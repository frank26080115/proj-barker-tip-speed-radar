// Core2 battery and charging indicator.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "battery.h"
#include "barker_common.h"
#include "sprites.h"

namespace barker::Battery
{
// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

void poll(TimeUs nowUs)
{
    // Use the board's power interface on the shared internal bus at kBatteryPollMs.
    // Read PMIC VBUS presence and battery millivolts separately. Charging can stop
    // while USB stays connected. Keep a failed voltage read distinct from zero volts.
}

PngIcon icon()
{
    // VBUS present: batt_chg_half only for a valid voltage below cfg::kBatteryFullMv.
    // Otherwise show batt_chg_full while plugged in, even without a voltage reading.
    // On battery, compare against the inclusive cfg thresholds in descending order.
    // Keep the last icon on read failure. Use batt_dead only for a measured low voltage.
    return {};
}
} // namespace barker::Battery
