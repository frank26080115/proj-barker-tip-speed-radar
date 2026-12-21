// Stock Core2 and both Barker daughterboards share the same six-axis Mahony filter.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "imu.h"
#include "barker_common.h"
#include "MahonyAHRS.h"
#include <M5Unified.h>
#include <cmath>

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

enum class Sensor
{
    None,
    Stock,
    Lsm,
    Icm
};
static Sensor   sensor;
static uint8_t  address;
static Attitude live{};
static TimeUs   nextPoll;

static bool     identify(uint8_t addr, uint8_t reg, uint8_t id);
static bool     configure(uint8_t reg, uint8_t value);
static bool     readSample(MotionSample& sample);
static Attitude updateAttitude(const MotionSample& sample, float dtSeconds);

// -----------------------------------------------------------------------------
// Main flow
// -----------------------------------------------------------------------------

bool init()
{
    sensor   = Sensor::None;
    live     = {};
    nextPoll = 0;
    twoKp    = cfg::kMahonyTwoKp;
    twoKi    = cfg::kMahonyTwoKi;

    // ICM-45686 and MPU6886 can both acknowledge 0x68. Identify before writing.
    for (int pin = 0; pin <= 1; ++pin)
    {
        address = hw::kIcm45686Address + pin;
        if (identify(address, 0x72, 0xE9))
        {
            // ACCEL_CONFIG0, GYRO_CONFIG0: +/-2 g, +/-250 dps, 200 Hz.
            // Enable low-noise mode last. Leave the default little-endian output.
            if (configure(0x1B, 0x48) && configure(0x1C, 0x48) && configure(0x10, 0x0F))
            {
                sensor = Sensor::Icm;
            }
            return sensor == Sensor::Icm;
        }
        address = hw::kLsm6ds3trAddress + pin;
        if (identify(address, 0x0F, 0x6A))
        {
            // LSM6DS3TR-C: BDU, auto increment, +/-2 g, +/-250 dps at 104 Hz.
            if (configure(0x12, 0x44) && configure(0x10, 0x40) && configure(0x11, 0x40))
            {
                sensor = Sensor::Lsm;
            }
            return sensor == Sensor::Lsm;
        }
    }
    // Stock modules vary. Let the board driver probe its supported chips instead
    // of requiring an MPU6886 ID before it can even look for a BMI270.
    if (M5.Imu.begin(&M5.In_I2C, M5.getBoard()))
    {
        sensor = Sensor::Stock;
    }

    return sensor != Sensor::None;
}

void poll(TimeUs nowUs)
{
    if (nowUs < nextPoll)
    {
        return;
    }
    if (sensor == Sensor::None)
    {
        // Allow for power-up delays without continually scanning an empty bus.
        static unsigned retries = 0;
        if (retries >= 2 || nowUs < (retries + 1) * constants::kUsPerSecond)
        {
            return;
        }
        ++retries;
        init();
        return;
    }
    nextPoll = nowUs + constants::kUsPerSecond / cfg::kImuPollHz;
    if (nowUs - live.measuredUs > cfg::kMaxAttitudeAgeMs * constants::kUsPerMs)
    {
        live.valid = false;
    }

    MotionSample sample{};
    sample.measuredUs = nowUs;
    if (!readSample(sample))
    {
        return;
    }
    const float norm = sample.ax * sample.ax + sample.ay * sample.ay + sample.az * sample.az;
    if (!std::isfinite(norm) || norm < 0.01f)
    {
        return;
    }
    const float dt = live.valid ? float(nowUs - live.measuredUs) / constants::kUsPerSecond : 0;
    live           = updateAttitude(sample, dt);
}

bool available()
{
    return live.valid;
}

Attitude latest()
{
    return live;
}

// -----------------------------------------------------------------------------
// Sensor and attitude calculation
// -----------------------------------------------------------------------------

static bool readSample(MotionSample& sample)
{
    constexpr float radians = constants::kRadiansPerDegree;
    if (sensor == Sensor::Stock)
    {
        if ((M5.Imu.update() & 3) != 3)
        {
            // The MPU6886 driver disables interrupts but gates reads on DATA_RDY.
            // At 100 Hz we can read its free-running 250 Hz output directly.
            // Keep the driver's +/-8 g and +/-2000 dps scales. Skip temperature.
            uint8_t raw[14];
            if (M5.Imu.getType() != m5::imu_t::imu_mpu6886 ||
                !M5.In_I2C.readRegister(hw::kStockImuAddress, 0x3B, raw, sizeof(raw), 400000))
            {
                return false;
            }
            const auto      axis = [&](int i) { return int16_t((raw[i] << 8) | raw[i + 1]); };
            constexpr float gyro = radians * 2000.0f / 32768;
            sample.ax            = axis(0) / 4096.0f;
            sample.ay            = axis(2) / 4096.0f;
            sample.az            = axis(4) / 4096.0f;
            sample.gx            = axis(8) * gyro;
            sample.gy            = axis(10) * gyro;
            sample.gz            = axis(12) * gyro;
            return true;
        }
        const auto& data = M5.Imu.getImuData();
        sample.ax        = data.accel.x;
        sample.ay        = data.accel.y;
        sample.az        = data.accel.z;
        sample.gx        = data.gyro.x * radians;
        sample.gy        = data.gyro.y * radians;
        sample.gz        = data.gyro.z * radians;
        return true;
    }

    const bool icm = sensor == Sensor::Icm;
    uint8_t    bytes[12];
    if (!M5.In_I2C.readRegister(address, icm ? 0x00 : 0x22, bytes, sizeof(bytes), 400000))
    {
        return false;
    }
    // ICM puts acceleration first. ST puts angular rate first.
    const auto  axis = [&](int offset) { return int16_t(bytes[offset] | (bytes[offset + 1] << 8)); };
    const int   a = icm ? 0 : 6, g = 6 - a;
    const float accel = icm ? 1.0f / 16384 : 0.000061f;
    const float gyro  = radians * (icm ? 250.0f / 32768 : 0.00875f);
    sample.ax         = axis(a) * accel;
    sample.ay         = axis(a + 2) * accel;
    sample.az         = axis(a + 4) * accel;
    sample.gx         = axis(g) * gyro;
    sample.gy         = axis(g + 2) * gyro;
    sample.gz         = axis(g + 4) * gyro;
    return true;
}

static Attitude updateAttitude(const MotionSample& s, float dt)
{
    if (dt <= 0)
    {
        // Start at the measured tilt, even when booting with the unit on its side.
        const float roll  = 0.5f * atan2f(s.ay, s.az);
        const float pitch = 0.5f * atan2f(-s.ax, hypotf(s.ay, s.az));
        MahonyAHRSreset(cosf(roll) * cosf(pitch),
                        sinf(roll) * cosf(pitch),
                        cosf(roll) * sinf(pitch),
                        -sinf(roll) * sinf(pitch));
    }
    else
    {
        MahonyAHRSupdateIMU(s.gx, s.gy, s.gz, s.ax, s.ay, s.az, dt);
    }

    const float     w = q0, x = q1, y = q2, z = q3;
    const float     upX = 2 * (x * z - w * y), upY = 2 * (w * x + y * z), upZ = 1 - 2 * (x * x + y * y);
    constexpr float deg = constants::kDegreesPerRadian;
    Attitude        result{};
    result.measuredUs = s.measuredUs;
    result.rollDeg    = deg * atan2f(upY, upZ);
    result.pitchDeg   = deg * atan2f(-upX, hypotf(upY, upZ));
    result.yawDeg     = deg * atan2f(2 * (w * z + x * y), 1 - 2 * (y * y + z * z));
    // The beam is normal to the PCB. Rotating about it cannot change elevation.
    result.elevationDeg = deg * atan2f(hw::kBeamZ * upZ, hypotf(upX, upY)) + cfg::kElevationTrimDeg;
    result.valid        = std::isfinite(result.elevationDeg);
    return result;
}

static bool identify(uint8_t addr, uint8_t reg, uint8_t id)
{
    uint8_t value;
    return M5.In_I2C.readRegister(addr, reg, &value, 1, 400000) && value == id;
}

static bool configure(uint8_t reg, uint8_t value)
{
    return M5.In_I2C.writeRegister8(address, reg, value, 400000);
}
} // namespace barker::Imu
