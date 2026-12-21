#pragma once

#include "barker_types.h"

// Starting points for the first board. These are build-time choices unless saved by the operator.
namespace barker::cfg
{
constexpr Settings kDefaultSettings{2500, SpeedUnit::Mph, LaserMode::Continuous};

// -----------------------------------------------------------------------------
// Scheduling and radar
// -----------------------------------------------------------------------------

constexpr int kUiCore              = 1;
constexpr int kRadarCore           = 0;
constexpr int kReadingQueueDepth   = 16;
constexpr int kRunSeparatorColumns = 2;

// See docs/adc-sampling-study.md. One channel, no overlap. Nominal block time is 136.53 ms.
constexpr int      kSampleTimeoutMs  = 1000;   // Acquisition through peak decision, excluding USB.
constexpr uint32_t kUsbBaud          = 921600; // Match monitor_speed in platformio.ini.
constexpr int      kSampleRateHz     = 30000;
constexpr int      kFftSize          = 4096;
constexpr int      kAdcAttenuationDb = 0;
constexpr double   kCarrierHz        = 10.525e9;
constexpr float    kDesignTargetMph  = 300.0f; // Validation target only. Never clip the result to this.

// Provisional. Measure startup transients, clipping, noise floor and false peaks on the bench.
// SNR is relative to the local noise floor. Keep confidence independent of the user's speed limit.
constexpr int   kRadarSettleMs     = 250;
constexpr float kMinDopplerHz      = 100.0f;
constexpr float kMinPeakSnrDb      = 10.0f;
constexpr float kMinPeakCounts     = 4.0f;   // Sine peak amplitude in ADC counts.
constexpr float kMinPeakFraction   = 0.04f;  // Relative to the strongest in-band FFT bin.
constexpr float kMinBiasCounts     = 512.0f; // Expect a biased IF signal away from either rail.
constexpr float kMaxClippedPercent = 2.0f;   // Reject overloads even when a harmonic looks convincing.
constexpr float kSpeedScale        = 1.0f;

// Tune these two IF sine amplitudes in peak ADC counts. Divide by sqrt(2) for RMS.
constexpr float kSignalZeroPeakCounts = 4.0f;           // 50 MPH reference, 8 counts peak to peak.
constexpr float kSignal150PeakCounts  = 4095.0f / 2.0f; // 250 MPH, full 12-bit span.

// -----------------------------------------------------------------------------
// IMU
// -----------------------------------------------------------------------------

// Request fresh data at this cadence. Use actual elapsed time in the filter.
// These are the doubled gains used by the supplied MahonyAHRS.c.
constexpr int   kImuPollHz        = 100;
constexpr int   kMaxAttitudeAgeMs = 50; // Maximum timestamp error at the ADC midpoint.
constexpr float kMahonyTwoKp      = 2.0f;
constexpr float kMahonyTwoKi      = 0.0f;
constexpr float kElevationTrimDeg = 0.0f;

// -----------------------------------------------------------------------------
// User feedback
// -----------------------------------------------------------------------------

constexpr int kConfigureHoldMs = 5000;
constexpr int kButtonFlashMs   = 100;
constexpr int kHapticMs        = 100;
constexpr int kBeepHz          = 2000;
constexpr int kBeepMs          = 80;
constexpr int kBeepGapMs       = 80;
constexpr int kWarningRearmMs  = 1000;
constexpr int kLaserOnMs       = 250;
constexpr int kLaserOffMs      = 83;

// Battery icon lower bounds in millivolts, inclusive. Check highest first.
constexpr int kBatteryPollMs = 1000;
constexpr int kBatteryFullMv = 4000; // Shared by batt-full and batt-chg-full.
constexpr int kBattery66Mv   = 3700;
constexpr int kBatteryLowMv  = 3200; // Below this, use batt-dead on battery power.

// -----------------------------------------------------------------------------
// Dashboard
// -----------------------------------------------------------------------------

// All coordinates are zero-based. The divider just above the button row is pixel 199.
constexpr int   kFramePeriodMs        = 33;
constexpr int   kLimitLineY           = 39;
constexpr int   kBaselineY            = 159;
constexpr int   kReadoutY             = 160;
constexpr int   kSignalDividerY       = 188;
constexpr int   kSignalHeight         = 10;
constexpr int   kButtonDividerY       = 199;
constexpr int   kButtonY              = 200;
constexpr int   kLeftCenterX          = 53;
constexpr int   kMiddleCenterX        = 160;
constexpr int   kRightCenterX         = 266;
constexpr int   kHorizonWidth         = 50;
constexpr int   kHorizonCenterY       = 100;
constexpr float kHorizonHalfRangeDeg  = 45.0f; // Drawing scale only.
constexpr float kGroundYellowBelowDeg = -22.0f;
constexpr float kGroundOrangeBelowDeg = -30.0f;

// -----------------------------------------------------------------------------
// Configuration screen
// -----------------------------------------------------------------------------

constexpr int kDigitCentersX[constants::kLimitDigits] = {67, 112, 155, 242};
constexpr int kConfigTitleY                           = 17;
constexpr int kDigitTouchHalfWidth                    = 22;
constexpr int kPlusY                                  = 52;
constexpr int kDigitY                                 = 72;
constexpr int kMinusY                                 = 137;
constexpr int kUnitY                                  = 149;
constexpr int kUnitHeight                             = 40;
constexpr int kMphCenterX                             = 92;
constexpr int kMphWidth                               = 76;
constexpr int kKmhCenterX                             = 214;
constexpr int kKmhWidth                               = 100;
constexpr int kLaserIconX                             = 299;
constexpr int kLaserIconY                             = 44;
constexpr int kLaserTouchLeft                         = 280;
constexpr int kLaserIconHeight                        = 140;

// -----------------------------------------------------------------------------
// RGB565 colors
// -----------------------------------------------------------------------------

constexpr Color565 kBackground = 0x0000;
constexpr Color565 kWhite      = 0xFFFF;
constexpr Color565 kDivider    = 0x8C51;
constexpr Color565 kLimitLine  = 0x8000;
constexpr Color565 kGreen      = 0x07E0;
constexpr Color565 kYellow     = 0xFFE0;
constexpr Color565 kOrange     = 0xFD20;
constexpr Color565 kRed        = 0xF800;
constexpr Color565 kSelected   = 0x001F;
constexpr Color565 kSky        = 0x03FF;
constexpr Color565 kGround     = 0x0320;
} // namespace barker::cfg
