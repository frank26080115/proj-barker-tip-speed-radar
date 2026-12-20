#pragma once

// Shared C++ project headers. Each module header should also compile on its own.
// Keep Arduino, M5Unified, DSP and peripheral drivers local to the files that need them.
// The C sources (MahonyAHRS and sprites) retain their own C-compatible headers.
#include <stddef.h>
#include <stdint.h>

#include "barker_conf.h"
#include "barker_consts.h"
#include "barker_defs.h"
#include "barker_globals.h"
#include "barker_hardware.h"
#include "barker_types.h"
#include "misc_utils.h"
