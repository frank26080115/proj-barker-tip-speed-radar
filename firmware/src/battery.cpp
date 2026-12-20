// Cache the PMIC reading on core 1. Redrawing the battery should never issue I2C traffic.

#include "battery.h"
#include "barker_common.h"
#include "sprites.h"
#include <M5Unified.h>

namespace barker::Battery
{
static TimeUs  nextPoll;
static PngIcon cached{};

void poll(TimeUs nowUs)
{
    if (nowUs < nextPoll)
    {
        return;
    }
    nextPoll = nowUs + cfg::kBatteryPollMs * constants::kUsPerMs;

    // Both Core2 PMIC versions use bit 5 of status register 0 for VBUS.
    // Read with status reporting so a failed transaction doesn't look like an
    // unplug. The charge controller can stop charging while USB stays attached.
    uint8_t status;
    if (!M5.In_I2C.readRegister(0x34, 0x00, &status, 1, 400000))
    {
        return;
    }
    const bool usb = (status & 0x20) != 0;
    const int  mv  = M5.Power.getBatteryVoltage();
    if (usb)
    {
        cached = (mv > 0 && mv < cfg::kBatteryFullMv) ? PngIcon{sprite_batt_chg_half,
                                                                SPRITE_BATT_CHG_HALF_BYTES,
                                                                SPRITE_BATT_CHG_HALF_WIDTH,
                                                                SPRITE_BATT_CHG_HALF_HEIGHT}
                                                      : PngIcon{sprite_batt_chg_full,
                                                                SPRITE_BATT_CHG_FULL_BYTES,
                                                                SPRITE_BATT_CHG_FULL_WIDTH,
                                                                SPRITE_BATT_CHG_FULL_HEIGHT};
    }
    else if (mv >= cfg::kBatteryFullMv)
    {
        cached = {sprite_batt_full, SPRITE_BATT_FULL_BYTES, SPRITE_BATT_FULL_WIDTH, SPRITE_BATT_FULL_HEIGHT};
    }
    else if (mv >= cfg::kBattery66Mv)
    {
        cached = {sprite_batt_66, SPRITE_BATT_66_BYTES, SPRITE_BATT_66_WIDTH, SPRITE_BATT_66_HEIGHT};
    }
    else if (mv >= cfg::kBatteryLowMv)
    {
        cached = {sprite_batt_low, SPRITE_BATT_LOW_BYTES, SPRITE_BATT_LOW_WIDTH, SPRITE_BATT_LOW_HEIGHT};
    }
    else if (mv > 0)
    {
        cached = {sprite_batt_dead, SPRITE_BATT_DEAD_BYTES, SPRITE_BATT_DEAD_WIDTH, SPRITE_BATT_DEAD_HEIGHT};
    }
    // With no VBUS, an unavailable voltage keeps the previous icon.
}

PngIcon icon()
{
    return cached;
}
} // namespace barker::Battery
