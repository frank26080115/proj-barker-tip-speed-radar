#pragma once

#include "barker_types.h"

namespace barker::Battery
{
// Poll the PMIC on core 1. The draw pass only reads the cached icon.
void    poll(TimeUs nowUs);
PngIcon icon();
} // namespace barker::Battery
