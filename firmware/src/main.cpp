// Keep the Core2 startup demo running until the application stubs are implemented.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include <Arduino.h>
#include <M5Unified.h>

#include "barker_common.h"
#include "battery.h"
#include "capture.h"
#include "feedback.h"
#include "gui.h"
#include "imu.h"
#include "laser.h"
#include "nvm.h"

// -----------------------------------------------------------------------------
// Globals
// -----------------------------------------------------------------------------

namespace barker
{
Settings settings      = cfg::kDefaultSettings;
Screen   currentScreen = Screen::Dashboard;
} // namespace barker

// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

void setup()
{
    Serial.begin(barker::cfg::kUsbBaud);

    // TODO: When integrating, hold both power gates low from boot. Disable the
    // stock IMU probe before M5.begin and reserve I2S0 for ADC DMA. Bring up
    // the speaker explicitly on I2S1 when implementing the warning tones.
    auto config         = M5.config();
    config.internal_mic = false;
    config.internal_spk = false;
    M5.begin(config);

    auto& display = M5.Display;
    display.setRotation(1);
    display.fillScreen(TFT_BLACK);
    display.setTextColor(TFT_WHITE);
    display.setTextSize(2);
    display.setTextDatum(middle_center);
    display.drawString("Barker Tip Speed Radar", display.width() / 2, display.height() / 2);

    // Application serial output stays silent until the operator requests a dump.

    // TODO: Replace the splash demo with barker::initApplication() once ready.
}

void loop()
{
    M5.update();
    // TODO: Replace this demo delay with pollApplication(esp_timer_get_time()).
    // Use the existing Arduino loop task for core 1. Only radar needs another task.
    delay(20);
}

namespace barker
{
[[maybe_unused]] static void pollUsb();

bool initApplication()
{
    // Initialize the laser in its off state. Load saved settings over the defaults.
    // Bring up IMU, feedback, capture and GUI. Keep startup errors off USB.
    // Do not start a measurement or enable the laser during initialization.
    return false;
}

void pollApplication(TimeUs nowUs)
{
    // After M5.update(), take one input snapshot and handle its edges first.
    // Poll IMU, battery and laser even when there are no radar results. Then let
    // Capture drain its queue, service Feedback, and draw at most one GUI frame.
    // Call pollUsb even while idle. Yield between passes without delaying release.
}

static void pollUsb()
{
    // Consume cfg::kDumpToggleKey without waiting for Enter. Start silent on every boot.
    // Use Radar::setDumpEnabled and acquireDump. Retain the transmit cursor across
    // calls and respect availableForWrite(). On cancel or completion releaseDump().
    // Stream two ASCII hex digits per byte. Encode explicit little-endian fields,
    // never struct padding or pointers. See docs/fw-design.md for the payload.
    // Check RX even when TX is full. Never wait for USB before handling button release.
}
} // namespace barker
