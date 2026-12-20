#pragma once

#include "barker_types.h"

namespace barker::ConfigureScreen
{
enum class Action : uint8_t
{
    Editing, // No action this pass.
    Changed, // One accepted touch. The GUI provides the haptic click.
    Invalid, // Save pressed with an out-of-range limit. Remain in the editor.
    Discard,
    Save
};

// Core 1. The GUI owns the bottom controls and persists draft() only on Save.
void            open(const Settings& saved);
Action          poll(const Input& input);
const Settings& draft();
void            draw(Canvas& canvas);
} // namespace barker::ConfigureScreen
