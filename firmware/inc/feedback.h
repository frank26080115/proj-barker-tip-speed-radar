#pragma once

#include "barker_types.h"

namespace barker::Feedback
{
void init();
void poll(TimeUs nowUs);
void onPress(Button button, TimeUs nowUs);
void beginCapture();
void onReading(TimeUs midpointUs, bool valid, bool overLimit);
} // namespace barker::Feedback
