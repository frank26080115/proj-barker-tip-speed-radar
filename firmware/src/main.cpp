// Barker tip speed radar. The Arduino loop on core 1 owns all user interactions
// and I2C devices. Only Radar starts a second application task (on core 0).

#include <Arduino.h>
#include <M5Unified.h>
#include <esp_timer.h>

#include "barker_common.h"
#include "battery.h"
#include "capture.h"
#include "cli.h"
#include "disp.h"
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
Settings    settings      = cfg::kDefaultSettings;
Screen      currentScreen = Screen::Dashboard;
static bool ready;
} // namespace barker

// -----------------------------------------------------------------------------
// Main flow
// -----------------------------------------------------------------------------

void setup()
{
    // Keep both gates inactive before enabling the expansion supply. GPIO25
    // also has an RGB alias on the stock bottom. Never drive it as an LED bus.
    barker::Laser::init();
    pinMode(barker::hw::kRadarEnablePin, OUTPUT);
    digitalWrite(barker::hw::kRadarEnablePin, !barker::hw::kRadarEnableHigh);

    Serial.setTxBufferSize(2048);
    Serial.begin(barker::cfg::kUsbBaud);
    auto config         = M5.config();
    config.internal_imu = false; // Probe shared addresses by identity before choosing a driver.
    config.internal_mic = false; // ADC DMA needs I2S0.
    config.internal_spk = true;
    config.output_power = true;
    M5.begin(config);
    M5.Display.setRotation(1);
    // A single pixel means a different measurement. M5Unified normally keeps
    // reporting the original touch until the finger moves several pixels.
    M5.Touch.setFlickThresh(0);
    M5.Display.fillScreen(TFT_BLACK);
    barker::ready = barker::initApplication();
    if (!barker::ready)
    {
        // No blind aiming or capture if the screen couldn't be initialized.
        M5.Display.setTextColor(TFT_RED);
        M5.Display.setTextDatum(middle_center);
        M5.Display.drawString("Display buffer unavailable", 160, 120, &fonts::Font2);
    }
}

void loop()
{
    M5.update();
    barker::pollApplication(esp_timer_get_time());
    delay(1); // Yield the core. Longer sleeps affect release latency and USB throughput.
}

namespace barker
{
bool initApplication()
{
    Nvm::load(settings); // First boot or bad record leaves the compiled defaults in place.
    Feedback::init();
    Imu::init(); // Optional. The dashboard hides the angle control until we have a reading.
    Cli::init();
    if (!Disp::init() || !Gui::init())
    {
        return false;
    }
    Capture::init(); // Report ADC or FFT failures on the dashboard. Keep the editor and USB alive.
    return true;
}

void pollApplication(TimeUs nowUs)
{
    Imu::poll(nowUs);
    if (ready)
    {
        // Interpret each edge once. Stop the radar before drawing or touching
        // the serial port, even if that port is still sending the previous run.
        const auto input = Gui::readInput(nowUs);
        Gui::handleInput(input, nowUs);
        Capture::poll(nowUs);
        Laser::poll(nowUs, settings.laserMode, currentScreen, Capture::held(), Capture::compensated());
        Battery::poll(nowUs);
    }
    Feedback::poll(nowUs);
    Cli::poll();
    if (ready)
    {
        Disp::poll();
        Gui::draw(nowUs);
    }
}
} // namespace barker
