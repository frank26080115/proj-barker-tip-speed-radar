#pragma once

#include "barker_types.h"

namespace barker::ArtificialHorizon
{
// Pass the current attitude even when the operator has selected a past reading.
void draw(Canvas& canvas, const Attitude& live);
} // namespace barker::ArtificialHorizon
