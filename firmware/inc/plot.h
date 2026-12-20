#pragma once

#include "barker_types.h"

namespace barker::Plot
{
// Paint both plots and the numeric row. GUI adds the battery and live horizon.
void draw(Canvas& canvas, const History& history, const Settings& settings, bool compensated);
// Return the physical ring slot under the finger, or -1 outside filled history.
// A recorded gap has a slot so the operator can deliberately inspect it.
int16_t slotAt(const History& history, int16_t x, bool compensated);
} // namespace barker::Plot
