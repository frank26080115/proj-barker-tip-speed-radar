#pragma once

#include <stdint.h>

// Barker daughterboard on the original ESP32 Core2. See electrical/barker.sch, JP1.
// Pin numbers here are ESP32 GPIO numbers. Keep the JP1 pad references for probing.
namespace barker::hw
{
// U2 output -> JP1.2 GPIO35_ADC. JP1.4 GPIO36_ADC is unused.
constexpr int kRadarIfPin      = 35;
constexpr int kRadarAdcUnit    = 1; // ADC1, use ADC_UNIT_1 in the driver (enum is zero based).
constexpr int kRadarAdcChannel = 7; // ADC_CHANNEL_7

// JP1.22 GPIO19 -> R10 -> Q2 -> Q1 -> FB1 -> HB100.
// JP1.8 GPIO25_DAC -> R12 -> Q3 -> R14 -> LASERPWR.1 (switched return).
// Both gates have pull-downs. Keep them low until explicitly requested.
// GPIO25 is also the Core2 RGB LED alias. Do not send LED data on this pin.
constexpr int  kRadarEnablePin  = 19;
constexpr bool kRadarEnableHigh = true;
constexpr int  kLaserEnablePin  = 25;
constexpr bool kLaserEnableHigh = true;

// Stock MPU6886 or either revision of U3 on the internal Core2 I2C bus.
// JP1.17 and JP1.18. CS high selects I2C, AD0 low selects the 7-bit address below.
constexpr int     kInternalSdaPin   = 21;
constexpr int     kInternalSclPin   = 22;
constexpr uint8_t kIcm45686Address  = 0x68;
constexpr uint8_t kLsm6ds3trAddress = 0x6A;
constexpr uint8_t kStockImuAddress  = 0x68;
// Beam exits the back of the unit. Check sign with the display facing up.
constexpr float kBeamZ = -1.0f;

// ADC DMA occupies I2S0. Explicitly select I2S_NUM_1 before starting the speaker.
constexpr int kSpeakerI2sPort = 1;

// Display, touch, vibration, speaker and PMIC stay under Core2 board support.
// The three buttons are touch regions. GPIO34 is not a button or a power enable.
} // namespace barker::hw
