#pragma once

#include "barker_types.h"

namespace barker
{
// Defined in version.cpp for the version display.
extern const char kFirmwareVersion[];

// Defined in main.cpp. Only core 1 accesses these. The configuration editor owns a separate draft.
// Keep ADC state, the queue handles and the capture history private to their respective modules.
extern Settings settings;
extern Screen   currentScreen;

// Application entry points for the Arduino loop task. The startup demo stays active during scaffolding.
bool initApplication();
void pollApplication(TimeUs nowUs);
} // namespace barker
