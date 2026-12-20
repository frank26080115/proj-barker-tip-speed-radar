// Only the dashboard can ask for the aiming beam. Keep its gate independent
// of the radar settling delay, the ADC task, button flash timers and USB traffic.

#include "laser.h"
#include "barker_common.h"
#include <Arduino.h>

namespace barker::Laser
{
static TimeUs blinkStartUs = -1;
static bool   lit;

static void drive(bool on);

// -----------------------------------------------------------------------------
// Main flow
// -----------------------------------------------------------------------------

void init()
{
    // The board has a physical pull-down. Start with the gate inactive, even
    // when the last saved preference was Continuous.
    pinMode(hw::kLaserEnablePin, OUTPUT);
    digitalWrite(hw::kLaserEnablePin, !hw::kLaserEnableHigh);
    blinkStartUs = -1;
    lit          = false;
}

void poll(TimeUs nowUs, LaserMode mode, Screen screen, bool radarHeld, bool compensated)
{
    // Aiming with the horizon works before pressing the radar button. Entering
    // the editor always kills the beam, even when changing the on-screen icon.
    if (screen != Screen::Dashboard || (!radarHeld && !compensated) || mode == LaserMode::Off)
    {
        off();
        return;
    }

    if (mode == LaserMode::Continuous)
    {
        blinkStartUs = -1;
        drive(true);
        return;
    }

    // Every new aiming interval begins lit. Derive the phase from elapsed time
    // so an occasional slow frame doesn't accumulate blink drift.
    constexpr TimeUs period = (cfg::kLaserOnMs + cfg::kLaserOffMs) * constants::kUsPerMs;
    if (blinkStartUs < 0)
    {
        blinkStartUs = nowUs;
    }
    drive((nowUs - blinkStartUs) % period < cfg::kLaserOnMs * constants::kUsPerMs);
}

void off()
{
    blinkStartUs = -1;
    drive(false);
}

static void drive(bool on)
{
    if (lit == on)
    {
        return;
    }
    lit = on;
    digitalWrite(hw::kLaserEnablePin, on == hw::kLaserEnableHigh);
}
} // namespace barker::Laser
