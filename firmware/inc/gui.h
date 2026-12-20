#pragma once

#include "barker_types.h"

namespace barker::Gui
{
// One input pass per M5.update(). Painting can run at a slower cadence.
bool  init();
Input readInput(TimeUs nowUs);
void  handleInput(const Input& input, TimeUs nowUs);
void  draw(TimeUs nowUs);
} // namespace barker::Gui
