#pragma once

#include "barker_types.h"

namespace barker::Imu
{
// Core 1 only. Feed the live horizon independently of the measurement stream.
bool     init();
bool     available();
void     poll(TimeUs nowUs);
Attitude latest();
} // namespace barker::Imu
