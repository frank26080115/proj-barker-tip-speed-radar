// Speeds have exactly one internal unit, metres per second. The editor stores the
// operator's digits in tenths of the chosen unit so a unit tap leaves those digits alone.

#include "misc_utils.h"
#include <cmath>
#include <cstdio>

namespace barker::Utils
{
// -----------------------------------------------------------------------------
// Speed calculations
// -----------------------------------------------------------------------------

float toDisplaySpeed(float mps, SpeedUnit unit)
{
    return unit == SpeedUnit::Mph ? mps / constants::kMpsPerMph : mps * constants::kKmhPerMps;
}

float toMps(float speed, SpeedUnit unit)
{
    return unit == SpeedUnit::Mph ? speed * constants::kMpsPerMph : speed / constants::kKmhPerMps;
}

bool overLimit(float mps, const Settings& settings)
{
    // Convert the threshold, leaving the measurement unrounded. Even an overshoot
    // smaller than one display digit must turn the number red and trigger the warning.
    return mps > toMps(settings.limitTenths / 10.0f, settings.unit);
}

// -----------------------------------------------------------------------------
// Formatting and checksums
// -----------------------------------------------------------------------------

bool formatSpeed(char* out, size_t capacity, float speed, bool leadingZeroes)
{
    if (!out || !capacity)
    {
        return false;
    }
    out[0] = 0;
    if (!std::isfinite(speed) || speed < 0)
    {
        return false;
    }
    const int n = snprintf(out, capacity, leadingZeroes ? "%05.1f" : "%.1f", speed);
    if (n >= 0 && size_t(n) < capacity)
    {
        return true;
    }
    out[0] = 0;
    return false;
}

const char* unitLabel(SpeedUnit unit)
{
    return unit == SpeedUnit::Mph ? "MPH" : "KM/H";
}

uint32_t crc32(const uint8_t* data, size_t length)
{
    // CRC-32/ISO-HDLC for general use. NVS already checks its own records.
    uint32_t crc = 0xffffffffu;
    for (size_t i = 0; i < length; ++i)
    {
        crc ^= data[i];
        for (int bit = 0; bit < 8; ++bit)
        {
            crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320u : 0u);
        }
    }
    return ~crc;
}
} // namespace barker::Utils
