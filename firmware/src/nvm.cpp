// One NVS blob makes Save a single settings update. NVS supplies its own CRC.
// Keep the schema version separate from the firmware's human-readable version.

#include "nvm.h"
#include <nvs.h>

namespace barker::Nvm
{
constexpr char    kNamespace[] = "barker";
constexpr char    kKey[]       = "config";
constexpr uint8_t kVersion     = 1;
constexpr size_t  kRecordBytes = 5;

static bool valid(const Settings& candidate);

// -----------------------------------------------------------------------------
// Main flow
// -----------------------------------------------------------------------------

bool load(Settings& destination)
{
    // Arduino initializes NVS at boot. Don't erase anyone else's namespace to
    // recover from a failed open, and never replace the defaults with half a record.
    nvs_handle_t handle;
    if (nvs_open(kNamespace, NVS_READONLY, &handle) != ESP_OK)
    {
        return false;
    }
    uint8_t    bytes[kRecordBytes]{};
    size_t     size   = sizeof(bytes);
    const auto result = nvs_get_blob(handle, kKey, bytes, &size);
    nvs_close(handle);
    if (result != ESP_OK || size != sizeof(bytes) || bytes[0] != kVersion)
    {
        return false;
    }

    const Settings candidate{uint16_t(bytes[1] | (bytes[2] << 8)), SpeedUnit(bytes[3]), LaserMode(bytes[4])};
    if (!valid(candidate))
    {
        return false;
    }
    destination = candidate;
    return true;
}

bool save(const Settings& candidate)
{
    if (!valid(candidate))
    {
        return false;
    }
    // Serialize explicitly. A future change to struct padding mustn't move the fields.
    const uint8_t bytes[kRecordBytes]{kVersion,
                                      uint8_t(candidate.limitTenths),
                                      uint8_t(candidate.limitTenths >> 8),
                                      uint8_t(candidate.unit),
                                      uint8_t(candidate.laserMode)};
    nvs_handle_t  handle;
    if (nvs_open(kNamespace, NVS_READWRITE, &handle) != ESP_OK)
    {
        return false;
    }
    const bool saved = nvs_set_blob(handle, kKey, bytes, sizeof(bytes)) == ESP_OK && nvs_commit(handle) == ESP_OK;
    nvs_close(handle);
    return saved;
}

static bool valid(const Settings& candidate)
{
    return candidate.limitTenths >= constants::kMinLimitTenths && candidate.limitTenths <= constants::kMaxLimitTenths &&
           (candidate.unit == SpeedUnit::Mph || candidate.unit == SpeedUnit::Kmh) &&
           (candidate.laserMode == LaserMode::Off || candidate.laserMode == LaserMode::Continuous ||
            candidate.laserMode == LaserMode::Blink);
}
} // namespace barker::Nvm
