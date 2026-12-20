// U3 is the ICM-45686 on the replacement board. Use the six-axis Mahony path.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "imu.h"
#include "barker_common.h"
#include "MahonyAHRS.h"

namespace barker::Imu
{
// -----------------------------------------------------------------------------
// Private types
// -----------------------------------------------------------------------------

// One paired sensor reading. Keep conversion from register counts inside the driver.
struct MotionSample
{
    TimeUs measuredUs;
    float  ax, ay, az; // Acceleration in g
    float  gx, gy, gz; // Angular rate in rad/s
};

// -----------------------------------------------------------------------------
// Private state
// -----------------------------------------------------------------------------

// Keep the current timestamped attitude and previous sensor timestamp here.
// Capture takes a snapshot at each ADC midpoint. No separate IMU history ring.
// Only this module should read or modify the Mahony globals.

// -----------------------------------------------------------------------------
// Function Prototypes
// -----------------------------------------------------------------------------

[[maybe_unused]] static bool     readSample(MotionSample& sample);
[[maybe_unused]] static Attitude updateAttitude(const MotionSample& sample, float dtSeconds);

// -----------------------------------------------------------------------------
// Main Flow
// -----------------------------------------------------------------------------

bool init()
{
    // Use the existing Core2 internal I2C bus. Verify WHO_AM_I at hw::kIcm45686Address.
    // Configure accelerometer and gyro ranges, output rates and filters as a pair.
    // Start with cfg::kMahonyTwoKp and kMahonyTwoKi. Seed MahonyAHRSreset from
    // stationary gravity so powering up at an angle doesn't make that angle level.
    return false;
}

void poll(TimeUs nowUs)
{
    // Process each fresh sample once, even when the radar is idle. Calculate elapsed
    // time between sensor readings and update the live attitude.
    // Reject unusable time intervals and invalidate stale data after a bus failure.
}

// -----------------------------------------------------------------------------
// Live attitude
// -----------------------------------------------------------------------------

Attitude latest()
{
    // The horizon follows the device even while a past speed is selected.
    return {};
}

// -----------------------------------------------------------------------------
// Sensor and attitude calculation
// -----------------------------------------------------------------------------

static bool readSample(MotionSample& sample)
{
    // Check data ready without blocking the UI. Read both sensors together and
    // remove gyro bias. Use the configured full-scale ranges for both conversions.
    return false;
}

static Attitude updateAttitude(const MotionSample& sample, float dtSeconds)
{
    // Use MahonyAHRSupdateIMU(gx, gy, gz, ax, ay, az, dtSeconds). No magnetometer is fitted.
    // Use q0..q3 to express the HB100 pointing axis in the gravity frame. Elevation
    // is positive up, zero at horizontal. Verify the board normal and sign on the bench.
    // Rolling the unit around that axis must leave the speed correction unchanged.
    return {};
}
} // namespace barker::Imu
