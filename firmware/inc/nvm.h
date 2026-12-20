#pragma once

#include "barker_types.h"

namespace barker::Nvm
{
// Core 1 only. Leave the caller's settings untouched if the stored record is unusable.
bool load(Settings& destination);
bool save(const Settings& candidate);
} // namespace barker::Nvm
