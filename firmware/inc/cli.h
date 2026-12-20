#pragma once

#include "barker_types.h"

namespace barker::Cli
{
bool init();
void poll();
void onReading(const RadarEvent& event, float speedMps, bool valid);
} // namespace barker::Cli
