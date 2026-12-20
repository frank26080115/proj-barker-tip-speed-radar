#pragma once

// Fixed dimensions and unit definitions. Experiment settings belong in barker_conf.h.

namespace barker::constants
{
constexpr int kDisplayWidth    = 320;
constexpr int kDisplayHeight   = 240;
constexpr int kHistoryCapacity = kDisplayWidth; // The horizon just obscures the oldest 50 columns.
constexpr int kLimitDigits     = 4;             // 050.0 through 999.9
constexpr int kMinLimitTenths  = 500;           // Same digits in either unit.
constexpr int kMaxLimitTenths  = 9999;

constexpr int    kUsPerSecond      = 1000000;
constexpr int    kUsPerMs          = 1000;
constexpr double kLightSpeedMps    = 299792458.0;
constexpr double kMpsPerMph        = 0.44704;
constexpr double kKmhPerMps        = 3.6;
constexpr double kKmhPerMph        = 1.609344;
constexpr double kRadiansPerDegree = 0.017453292519943295;
constexpr double kDegreesPerRadian = 57.29577951308232;
} // namespace barker::constants
