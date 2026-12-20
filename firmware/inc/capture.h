#pragma once

#include "barker_types.h"

// Core 1 owns the power switch, run lifecycle and all stored measurements.
namespace barker::Capture
{
bool init();
void poll(TimeUs nowUs);
void setHeld(bool held, TimeUs nowUs);
void clear(TimeUs nowUs);
void setCompensation(bool enabled, TimeUs nowUs);
void select(int16_t slot);

CapturePhase   phase();
bool           compensated();
bool           held();
bool           faulted();
uint32_t       revision();
const History& history();
} // namespace barker::Capture
