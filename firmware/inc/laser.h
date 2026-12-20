#pragma once

#include "barker_types.h"

namespace barker::Laser
{
// Core 1 owns the laser gate. Poll on each UI pass, including when the dashboard is hidden.
void init();
void poll(TimeUs nowUs, LaserMode mode, Screen screen, bool radarHeld, bool compensated);
void off();
} // namespace barker::Laser
