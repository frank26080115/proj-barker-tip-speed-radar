#pragma once

#include "barker_types.h"

namespace barker::Radar
{
// Core 1 control surface. Core 0 owns ADC1, DMA and all transform state.
// init will create the result queue before launching the pinned worker.
bool init();
bool requestStart(CaptureId id);
bool requestStop(CaptureId id, TimeUs releasedUs);
bool receive(RadarEvent& event); // Nonblocking. The caller owns the returned copy.

// Core 1 USB service. Match the view to its RadarEvent by capture and index.
void setDumpEnabled(bool enabled);
bool acquireDump(SampleDump& view);
void releaseDump();

// Stateless math only. Capture calls this on core 1 with the angle stored with the sample.
// Return false if the corrected speed would be unreliable.
bool compensate(float radialMps, float elevationDeg, float& tipMps);
} // namespace barker::Radar
