// Keep the Core2 startup demo running until the application stubs are implemented.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include <Arduino.h>
#include <M5Unified.h>

#include "barker_common.h"
#include "battery.h"
#include "capture.h"
#include "cli.h"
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

    // TODO: When integrating capture and laser control, hold both gates low from boot.
    auto config         = M5.config();
    config.internal_imu = false; // Probe shared addresses by identity before selecting a driver.
    config.internal_mic = false;
    config.internal_spk = true;
    M5.begin(config);

    // Use the Core2 speaker pins and reserve I2S0 for ADC DMA.
    auto speaker     = M5.Speaker.config();
    speaker.i2s_port = static_cast<i2s_port_t>(barker::hw::kSpeakerI2sPort);
    M5.Speaker.config(speaker);

    auto& display = M5.Display;
    display.setRotation(1);
    display.fillScreen(TFT_BLACK);
    display.setTextColor(TFT_WHITE);
    display.setTextSize(2);
    display.setTextDatum(middle_center);
    display.drawString("Barker Tip Speed Radar",
                       (display.width() - barker::cfg::kHorizonWidth) / 2,
                       display.height() / 2);

    barker::Imu::init(); // Optional. All other functions work without it.
    barker::Cli::init();

    // TODO: Replace the splash demo with barker::initApplication() once ready.
}

void loop()
{
    M5.update();
    const auto nowUs = esp_timer_get_time();
    barker::Imu::poll(nowUs);
    barker::Gui::handleInput(barker::Gui::readInput(nowUs), nowUs);
    barker::Gui::draw(nowUs);
    // TODO: Replace this demo delay with pollApplication(esp_timer_get_time()).
    // Use the existing Arduino loop task for core 1. Only radar needs another task.
    barker::Cli::poll();
    delay(1);
}

namespace barker
{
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
    // Keep Cli::poll in loop even while idle. Yield between passes without delaying release.
}

} // namespace barker
