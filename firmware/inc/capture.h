#pragma once

#include "barker_types.h"

// Core 1 owns the power switch, run lifecycle and all stored measurements.
namespace barker::Capture
{
bool init();
void poll(TimeUs nowUs);
void setHeld(bool held, TimeUs nowUs);
void clear();
void setCompensation(bool enabled);
void select(int16_t slot);

CapturePhase   phase();
bool           compensated();
const History& history();
} // namespace barker::Capture
