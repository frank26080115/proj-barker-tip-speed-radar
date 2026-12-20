#pragma once

#include "barker_types.h"

namespace barker::ArtificialHorizon
{
// Paint the right 50 x 200 pixels of the shared full-screen canvas. Pass the
// current attitude even when the operator has selected a past reading.
void draw(Canvas& canvas, const Attitude& live);
} // namespace barker::ArtificialHorizon
