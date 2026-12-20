// Common calculations and formatting. These stubs have no functional return values yet.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "misc_utils.h"
#include "barker_common.h"

namespace barker::Utils
{
// -----------------------------------------------------------------------------
// Speed calculations
// -----------------------------------------------------------------------------

float toDisplaySpeed(float mps, SpeedUnit unit)
{
    // Keep the queue and history in m/s. Convert before formatting.
    return {};
}

float toMps(float speed, SpeedUnit unit)
{
    // Inverse of toDisplaySpeed. Convert the configured limit once per settings change.
    return {};
}

bool overLimit(float mps, const Settings& settings)
{
    // Strictly greater than the limit. Compare in common units before display rounding.
    // Called only for valid readings. Never make sound or change MAX from here.
    return false;
}

// -----------------------------------------------------------------------------
// Small Helpers
// -----------------------------------------------------------------------------

bool formatSpeed(char* out, size_t capacity, float speed, bool leadingZeroes)
{
    // One decimal. The editor needs 085.0 where the dashboard shows 85.0.
    // Fail cleanly on truncation or nonfinite input. Caller supplies its own buffer.
    return false;
}

const char* unitLabel(SpeedUnit unit)
{
    // The two labels are MPH and KM/H.
    return "";
}

uint32_t crc32(const uint8_t* data, size_t length)
{
    // Use one documented CRC variant for the explicit bytes of the settings record.
    // Exclude the CRC field itself. Never depend on the in-memory layout of Settings.
    return {};
}
} // namespace barker::Utils
