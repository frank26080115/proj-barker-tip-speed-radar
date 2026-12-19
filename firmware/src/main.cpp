#include <Arduino.h>
#include <M5Unified.h>

void setup()
{
    Serial.begin(115200);

    auto config = M5.config();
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

    Serial.println("Barker Tip Speed Radar firmware started");
}

void loop()
{
    M5.update();
    delay(20);
}
