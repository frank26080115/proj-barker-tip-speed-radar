#pragma once

namespace barker::Disp
{
// Initialize after M5.begin() and display rotation. Both calls belong on core 1.
bool init();
void poll();
} // namespace barker::Disp
