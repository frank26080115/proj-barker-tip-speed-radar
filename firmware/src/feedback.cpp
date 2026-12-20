// Core 1 only. Vibration and speaker timing must never stall touch or attitude updates.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "feedback.h"
#include "barker_common.h"

namespace barker::Feedback
{
// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

void init()
{
    // Start silent with vibration off. Set speaker config.i2s_port to I2S_NUM_1
    // (hw::kSpeakerI2sPort) before starting it. Reserve I2S0 exclusively for ADC DMA.
    // No mute setting in the first version.
}

void poll(TimeUs nowUs)
{
    // Service independent deadlines for motor off and beep / silence / beep / idle.
    // If the speaker is unavailable the plot and red numbers must still work.
}

void onPress(Button button, TimeUs nowUs)
{
    // One short click on an accepted press edge. The button outline has its own timer.
}

void beginCapture()
{
    // Arm immediately for this run, regardless of how the previous one ended.
}

void onReading(TimeUs midpointUs, bool valid, bool overLimit)
{
    // First confident overspeed starts the double beep, even below a previous MAX.
    // Rearm after one continuous second of good readings at or below the limit.
    // Invalid readings break that interval. Ignore USB pacing during debugging.
    // A redraw, a selection or a separator cannot trigger sound.
}
} // namespace barker::Feedback
