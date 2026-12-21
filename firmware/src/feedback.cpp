// Core 1 only. All deadlines are independent of the button outline and ADC cadence.
// Keep audio enabled. At a combat event the more useful warning may be the red MAX.

#include "feedback.h"
#include "barker_common.h"
#include <M5Unified.h>
#include <esp_timer.h>

namespace barker::Feedback
{
static TimeUs vibrationUntil;
static TimeUs nextTone;
static int    tonesLeft;
static bool   armed;
static TimeUs belowSince = -1;

// -----------------------------------------------------------------------------
// Main flow
// -----------------------------------------------------------------------------

void init()
{
    M5.Power.setVibration(0);
    // Use the board profile's pins and amplifier enable callback. I2S0 on
    // this ESP32 is occupied by the continuous ADC even with the mic disabled.
    auto speaker     = M5.Speaker.config();
    speaker.i2s_port = static_cast<i2s_port_t>(hw::kSpeakerI2sPort);
    M5.Speaker.config(speaker);
    M5.Speaker.begin();
}

void poll(TimeUs nowUs)
{
    if (vibrationUntil && nowUs >= vibrationUntil)
    {
        M5.Power.setVibration(0);
        vibrationUntil = 0;
    }
    if (tonesLeft && nowUs >= nextTone)
    {
        // The speaker driver ends the tone itself. Only schedule the start of
        // the second note here, so the UI needn't wait for the silent interval.
        M5.Speaker.tone(cfg::kBeepHz, cfg::kBeepMs, 0);
        --tonesLeft;
        nextTone = nowUs + (cfg::kBeepMs + cfg::kBeepGapMs) * constants::kUsPerMs;
    }
}

// -----------------------------------------------------------------------------
// Warning state
// -----------------------------------------------------------------------------

void beginCapture()
{
    armed      = true;
    belowSince = -1;
}

void onReading(TimeUs midpointUs, bool valid, bool overLimit)
{
    // Use sample times. Several queued readings may reach the UI in one pass.
    // A gap resets the run of good readings. It never rearms a warning by itself.
    if (!valid || overLimit)
    {
        belowSince = -1;
        if (valid && armed)
        {
            armed     = false;
            tonesLeft = 2;
            nextTone  = 0;
        }
        return;
    }
    if (belowSince < 0)
    {
        belowSince = midpointUs;
    }
    if (midpointUs - belowSince >= cfg::kWarningRearmMs * constants::kUsPerMs)
    {
        armed = true;
    }
}

void onPress(Button, TimeUs nowUs)
{
    vibrate(nowUs, cfg::kHapticMs);
}

void vibrate(TimeUs nowUs, uint32_t durationMs)
{
    // The CLI's 500 ms test and the normal click share the PMIC output. A click
    // during the test mustn't turn the motor off early.
    if (!vibrationUntil)
    {
        M5.Power.setVibration(255);
    }
    // Give the motor the full pulse even if input handling took part of this frame.
    const TimeUs started  = esp_timer_get_time();
    const TimeUs deadline = (started > nowUs ? started : nowUs) + TimeUs(durationMs) * constants::kUsPerMs;
    if (deadline > vibrationUntil)
    {
        vibrationUntil = deadline;
    }
}
} // namespace barker::Feedback
