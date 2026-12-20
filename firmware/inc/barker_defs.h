#pragma once

#include <stdint.h>

// Keep graphics dependencies out of the sampling and storage interfaces.
namespace m5gfx
{
class M5Canvas;
}

namespace barker
{
using Canvas      = m5gfx::M5Canvas;
using TimeUs      = int64_t;  // Same monotonic clock on both cores, microseconds since boot.
using CaptureId   = uint32_t; // One press of the radar button, zero reserved for idle.
using SampleIndex = uint32_t; // One ADC block per step, reset at the beginning of a run.
using Color565    = uint16_t;
} // namespace barker
