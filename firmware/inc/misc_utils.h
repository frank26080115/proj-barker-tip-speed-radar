#pragma once

#include <stddef.h>
#include "barker_types.h"

namespace barker::Utils
{
// Pure helpers. No display, PMIC, capture state or shared scratch strings.
float       toDisplaySpeed(float mps, SpeedUnit unit);
float       toMps(float speed, SpeedUnit unit);
bool        overLimit(float mps, const Settings& settings);
bool        formatSpeed(char* out, size_t capacity, float speed, bool leadingZeroes);
const char* unitLabel(SpeedUnit unit);
uint32_t    crc32(const uint8_t* data, size_t length);
} // namespace barker::Utils
