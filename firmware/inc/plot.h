#pragma once

#include "barker_types.h"

namespace barker::Plot
{
// Core 1. Both plots and the numeric row must use the same visible width.
void    draw(Canvas& canvas, const History& history, const Settings& settings, bool compensated);
int16_t slotAt(const History& history, int16_t x, bool compensated);
} // namespace barker::Plot
