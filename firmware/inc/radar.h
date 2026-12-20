#pragma once

#include "barker_types.h"

namespace barker::Radar
{
// Core 1 control surface. Core 0 owns ADC1, DMA and all transform state.
// init will create the result queue before launching the pinned worker.
bool init();
// Reserve one nonzero ID until receive() returns its matching End or Fault.
bool requestStart(CaptureId id);
// Post the release timestamp before turning off the MOSFET. No synchronous wait.
bool requestStop(CaptureId id, TimeUs releasedUs);
bool receive(RadarEvent& event); // Nonblocking. The caller owns the returned copy.

// Core 1 USB service. A view becomes available only after receive(Reading).
// Match by capture and index. The arrays remain valid until releaseDump(),
// which is required even when a stop command cancels a partially sent record.
void setDumpEnabled(bool enabled);
bool acquireDump(SampleDump& view);
void releaseDump();

// Stateless math only. Capture calls this on core 1 with the angle stored with the sample.
// Upward or level aim keeps radial speed. Downward aim assumes horizontal blade motion.
// Return false if the corrected speed would be unreliable.
bool compensate(float radialMps, float elevationDeg, float& tipMps);
} // namespace barker::Radar
