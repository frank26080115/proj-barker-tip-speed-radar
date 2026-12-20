// Persistent user settings. The capture history and IMU toggle are session state.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "nvm.h"
#include "barker_common.h"

namespace barker::Nvm
{
// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

bool load(Settings& destination)
{
    // Read one versioned record. Check length, checksum, 500..9999 tenths and both enums before
    // assigning anything. On first boot or failure leave cfg::kDefaultSettings in place.
    return false;
}

bool save(const Settings& candidate)
{
    // Validate the same range on Save. Write only on explicit confirmation after capture
    // stops. Serialize the limit in tenths, units and laser mode with fixed sizes and byte order.
    // Check the write result. A failed save must not silently replace live settings.
    return false;
}
} // namespace barker::Nvm
