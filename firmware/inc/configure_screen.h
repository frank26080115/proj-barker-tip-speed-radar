#pragma once

#include "barker_types.h"

namespace barker::ConfigureScreen
{
enum class Action : uint8_t
{
    Editing,
    Discard,
    Save
};

// Core 1. Edit a private copy until the user explicitly accepts it.
void            open(const Settings& saved);
Action          poll(const Input& input);
const Settings& draft();
void            draw(Canvas& canvas);
} // namespace barker::ConfigureScreen
