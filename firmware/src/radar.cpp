// HB100 IF acquisition and Doppler processing. See docs/adc-sampling-study.md.

// -----------------------------------------------------------------------------
// Includes
// -----------------------------------------------------------------------------

#include "radar.h"
#include "barker_common.h"

#include <algorithm>
#include <cmath>
#include "dsps_fft2r.h"
#include "esp_adc/adc_continuous.h"
#include "esp_attr.h"
#include "esp_heap_caps.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "soc/i2s_struct.h"

namespace barker::Radar
{
// -----------------------------------------------------------------------------
// Configuration and private types
// -----------------------------------------------------------------------------

constexpr int    kN            = cfg::kFftSize;
constexpr int    kFrameSamples = 128; // About 4.3 ms at 30 kS/s. Halfway lands on a DMA boundary.
constexpr TimeUs kBudgetUs     = cfg::kSampleTimeoutMs * constants::kUsPerMs;
static_assert(kN >= 2 * kFrameSamples && kN % (2 * kFrameSamples) == 0);
static_assert((kN & (kN - 1)) == 0 && kN <= CONFIG_DSP_MAX_FFT_SIZE);
static_assert(hw::kRadarAdcUnit == 1 && cfg::kAdcAttenuationDb == 0);
static_assert(sizeof(adc_digi_output_data_t) == 2, "Expected classic ESP32 type 1 results");

enum class BlockStatus
{
    Complete,
    Gap,
    Cancelled,
    Fault
};
enum class DumpState
{
    Free,
    AwaitReading,
    Available,
    Borrowed
};

// One intact copy of the ADC data survives the in-place complex transform.
// Only the worker writes these arrays and only when nobody is streaming them.
struct alignas(16) Workspace
{
    float    bins[2 * kN];
    float    window[kN];
    uint16_t raw[kN];
};

// -----------------------------------------------------------------------------
// Private state
// -----------------------------------------------------------------------------

static TaskHandle_t            worker;
static QueueHandle_t           events, startup;
static adc_continuous_handle_t adc;
static Workspace*              data;
static uint32_t                droppedReadings;

// A notification wakes the worker. The short critical sections below protect only
// this mailbox, so a release arriving before the worker wakes cannot overwrite Start.
// Don't hold this lock across an ADC read, a queue operation, a transform or USB.
static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
static CaptureId    activeId;
static bool         startPending;
static TimeUs       cutPowerUs;
static bool         dumpEnabled;
static DumpState    dumpState;
static SampleDump   dump;

// The ADC ISR and its reader are both on core 0. Reset the frame counters only
// while stopped. The driver calls our ISR before unblocking the reader.
static volatile uint32_t frames, overflows;
static volatile TimeUs   halfUs, lastUs;

// -----------------------------------------------------------------------------
// Function Prototypes
// -----------------------------------------------------------------------------

static void        task(void*);
static bool        initHardware();
static void        run(CaptureId id);
static bool        waitForWindow();
static TimeUs      releaseTime();
static void        publish(RadarEvent event);
static BlockStatus acquire(RadarEvent& event, SampleDump& view, TimeUs start);
static BlockStatus readBlock(RadarEvent& event, TimeUs start);
static bool        frameDone(adc_continuous_handle_t, const adc_continuous_evt_data_t*, void*);
static bool        poolOverflow(adc_continuous_handle_t, const adc_continuous_evt_data_t*, void*);
static float       sampleRateHz();
static bool        analyzeBlock(RadarEvent& event, SampleDump& view);
static float       findTipBin(float rate);
static float       binPower(int bin);
static bool        weakHarmonic(int bin, float power);
static uint8_t     strengthPercent(float rmsCounts);

// -----------------------------------------------------------------------------
// Main flow
// -----------------------------------------------------------------------------

bool init()
{
    if (worker)
    {
        return true;
    }
    // Budget room for both a midpoint marker and a result per sample.
    events  = xQueueCreate(2 * cfg::kReadingQueueDepth, sizeof(RadarEvent));
    startup = xQueueCreate(1, sizeof(bool));
    bool ok = false;
    if (events && startup &&
        xTaskCreatePinnedToCore(task, "Radar", 5120, nullptr, 3, &worker, cfg::kRadarCore) == pdPASS)
    {
        // One boot-time handshake. The worker must allocate its ADC interrupt on
        // its own core and finish checking the DSP setup before we enable capture.
        xQueueReceive(startup, &ok, portMAX_DELAY);
    }
    if (startup)
    {
        vQueueDelete(startup);
    }
    startup = nullptr;
    if (!ok)
    {
        if (events)
        {
            vQueueDelete(events);
        }
        events = nullptr;
        worker = nullptr;
    }
    return ok;
}

static void task(void*)
{
    const bool ready = initHardware();
    xQueueSend(startup, &ready, portMAX_DELAY);
    if (!ready)
    {
        vTaskDelete(nullptr);
        return;
    }
    for (;;)
    {
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
        portENTER_CRITICAL(&mux);
        const CaptureId id = startPending ? activeId : 0;
        startPending       = false;
        portEXIT_CRITICAL(&mux);
        if (id)
        {
            run(id);
        }
    }
}

static void run(CaptureId id)
{
    RadarEvent next{};
    next.capture = id;
    while (waitForWindow())
    {
        const TimeUs start  = esp_timer_get_time();
        RadarEvent   result = next;
        SampleDump   view{};
        const auto   status = acquire(result, view, start);
        if (status == BlockStatus::Fault)
        {
            next.kind = RadarEventKind::Fault;
            publish(next);
            return;
        }
        if (status == BlockStatus::Cancelled)
        {
            break;
        }

        result.kind = RadarEventKind::Reading;
        if (status == BlockStatus::Complete)
        {
            // A complete window is still useful after button release. Analyze it
            // and publish the result before worrying about the optional USB dump.
            if (!analyzeBlock(result, view))
            {
                next.kind = RadarEventKind::Fault;
                publish(next);
                return;
            }
            view.totalUs = esp_timer_get_time() - start;
            if (view.totalUs > kBudgetUs)
            {
                result.valid = false;
            }
            portENTER_CRITICAL(&mux);
            if (dumpEnabled)
            {
                dump      = view;
                dumpState = DumpState::AwaitReading;
            }
            portEXIT_CRITICAL(&mux);
        }
        // Timeout or discontinuity spends exactly one index as an invalid sample.
        // A cancelled partial tail spends none. Processing and USB gaps cost nothing.
        publish(result);
        ++next.index;
    }
    next.kind = RadarEventKind::End;
    publish(next);
}

static bool initHardware()
{
    adc_unit_t    unit;
    adc_channel_t channel;
    if (adc_continuous_io_to_channel(hw::kRadarIfPin, &unit, &channel) != ESP_OK || unit != ADC_UNIT_1 ||
        channel != hw::kRadarAdcChannel)
    {
        return false;
    }

    // Keep the DMA buffers internal. The driver copies completed frames to our task.
    adc_continuous_handle_cfg_t buffers{};
    buffers.conv_frame_size    = kFrameSamples * sizeof(adc_digi_output_data_t);
    buffers.max_store_buf_size = buffers.conv_frame_size * 16;
    if (adc_continuous_new_handle(&buffers, &adc) != ESP_OK)
    {
        return false;
    }

    adc_digi_pattern_config_t pattern{};
    pattern.atten     = ADC_ATTEN_DB_0;
    pattern.channel   = channel;
    pattern.unit      = unit;
    pattern.bit_width = ADC_BITWIDTH_12;
    adc_continuous_config_t config{};
    config.sample_freq_hz = cfg::kSampleRateHz;
    config.conv_mode      = ADC_CONV_SINGLE_UNIT_1;
    config.format         = ADC_DIGI_OUTPUT_FORMAT_TYPE1;
    config.pattern_num    = 1;
    config.adc_pattern    = &pattern;
    adc_continuous_evt_cbs_t callbacks{};
    callbacks.on_conv_done = frameDone;
    callbacks.on_pool_ovf  = poolOverflow;
    if (adc_continuous_config(adc, &config) != ESP_OK ||
        adc_continuous_register_event_callbacks(adc, &callbacks, nullptr) != ESP_OK)
    {
        adc_continuous_deinit(adc);
        return false;
    }

    // About 56 KiB plus the ESP-DSP twiddle table. Prefer internal RAM, but
    // the workspace never touches DMA or an ISR and can fall back to PSRAM.
    data =
        static_cast<Workspace*>(heap_caps_aligned_alloc(16, sizeof(Workspace), MALLOC_CAP_8BIT | MALLOC_CAP_INTERNAL));
    if (!data)
    {
        data = static_cast<Workspace*>(
            heap_caps_aligned_alloc(16, sizeof(Workspace), MALLOC_CAP_8BIT | MALLOC_CAP_SPIRAM));
    }
    if (!data || dsps_fft2r_init_fc32(nullptr, kN) != ESP_OK)
    {
        heap_caps_free(data);
        adc_continuous_deinit(adc);
        return false;
    }
    for (int i = 0; i < kN; ++i)
    {
        data->window[i] = 0.5f - 0.5f * cosf(6.28318530718f * i / (kN - 1));
    }
    return true;
}

// -----------------------------------------------------------------------------
// Core 1 controls and event delivery
// -----------------------------------------------------------------------------

bool requestStart(CaptureId id)
{
    if (!worker || !id)
    {
        return false;
    }
    portENTER_CRITICAL(&mux);
    const bool accepted = activeId == 0;
    if (accepted)
    {
        activeId     = id;
        startPending = true;
        cutPowerUs   = 0;
    }
    portEXIT_CRITICAL(&mux);
    if (accepted)
    {
        xTaskNotifyGive(worker);
    }
    return accepted;
}

bool requestStop(CaptureId id, TimeUs releasedUs)
{
    if (!worker || !id)
    {
        return false;
    }
    portENTER_CRITICAL(&mux);
    const bool accepted = activeId == id;
    if (accepted && !cutPowerUs)
    {
        cutPowerUs = releasedUs > 0 ? releasedUs : 1;
    }
    portEXIT_CRITICAL(&mux);
    if (accepted)
    {
        xTaskNotifyGive(worker);
    }
    return accepted;
}

bool receive(RadarEvent& event)
{
    if (!events || xQueueReceive(events, &event, 0) != pdTRUE)
    {
        return false;
    }
    portENTER_CRITICAL(&mux);
    if (event.kind == RadarEventKind::Reading && dumpState == DumpState::AwaitReading &&
        dump.capture == event.capture && dump.index == event.index)
    {
        // Capture calls Cli::onReading with the corrected result before polling USB.
        // Never let a fast CLI acquire a buffer before the matching queue item.
        dumpState = DumpState::Available;
    }
    if ((event.kind == RadarEventKind::End || event.kind == RadarEventKind::Fault) && event.capture == activeId)
    {
        activeId = 0;
    }
    portEXIT_CRITICAL(&mux);
    return true;
}

static void publish(RadarEvent event)
{
    // One producer, one outstanding capture. A new start requires receipt of the
    // previous terminal event, so an older End or Fault can never be evicted here.
    event.adcOverflows = overflows;
    for (;;)
    {
        event.droppedReadings = droppedReadings;
        if (xQueueSend(events, &event, 0) == pdTRUE)
        {
            return;
        }
        RadarEvent old;
        if (xQueueReceive(events, &old, 0) == pdTRUE && old.kind == RadarEventKind::Reading)
        {
            ++droppedReadings;
        }
    }
}

// -----------------------------------------------------------------------------
// Optional USB diagnostics
// -----------------------------------------------------------------------------

void setDumpEnabled(bool enabled)
{
    portENTER_CRITICAL(&mux);
    dumpEnabled = enabled;
    // The caller must still release an already borrowed view on cancellation.
    if (!enabled && dumpState != DumpState::Borrowed)
    {
        dumpState = DumpState::Free;
    }
    portEXIT_CRITICAL(&mux);
    if (worker)
    {
        xTaskNotifyGive(worker);
    }
}

bool acquireDump(SampleDump& view)
{
    portENTER_CRITICAL(&mux);
    const bool available = dumpEnabled && dumpState == DumpState::Available;
    if (available)
    {
        view      = dump;
        dumpState = DumpState::Borrowed;
    }
    portEXIT_CRITICAL(&mux);
    return available;
}

void releaseDump()
{
    portENTER_CRITICAL(&mux);
    if (dumpState == DumpState::Borrowed)
    {
        dumpState = DumpState::Free;
    }
    portEXIT_CRITICAL(&mux);
    if (worker)
    {
        xTaskNotifyGive(worker);
    }
}

static bool waitForWindow()
{
    for (;;)
    {
        portENTER_CRITICAL(&mux);
        const bool stop = cutPowerUs != 0;
        const bool free = dumpState == DumpState::Free;
        portEXIT_CRITICAL(&mux);
        // End may be published while a dump is still being transmitted. Even
        // the next capture has to wait before overwriting those same arrays.
        if (stop)
        {
            return false;
        }
        if (free)
        {
            return true;
        }
        ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
    }
}

static TimeUs releaseTime()
{
    portENTER_CRITICAL(&mux);
    const TimeUs time = cutPowerUs;
    portEXIT_CRITICAL(&mux);
    return time;
}

// -----------------------------------------------------------------------------
// ADC acquisition on core 0
// -----------------------------------------------------------------------------

static BlockStatus acquire(RadarEvent& event, SampleDump& view, TimeUs start)
{
    // Treat each FFT as an independent measurement. A stopped ADC can still
    // have unread data in its driver pool, especially after someone let go.
    if (adc_continuous_flush_pool(adc) != ESP_OK)
    {
        return BlockStatus::Fault;
    }
    frames                = 0;
    halfUs                = 0;
    lastUs                = 0;
    const uint32_t losses = overflows;
    if (adc_continuous_start(adc) != ESP_OK)
    {
        return BlockStatus::Fault;
    }
    view.sampleRateHz = sampleRateHz();
    const auto status = readBlock(event, start);
    if (adc_continuous_stop(adc) != ESP_OK || status == BlockStatus::Fault)
    {
        return BlockStatus::Fault;
    }

    const TimeUs stop = releaseTime();
    if (stop && (!lastUs || lastUs > stop))
    {
        return BlockStatus::Cancelled;
    }
    if (losses != overflows || !lastUs || !halfUs)
    {
        return BlockStatus::Gap;
    }
    view.acquisitionUs = lastUs - start;
    view.capture       = event.capture;
    view.index         = event.index;
    view.count         = kN;
    view.raw           = data->raw;
    view.bins          = data->bins;
    return status;
}

static BlockStatus readBlock(RadarEvent& event, TimeUs start)
{
    alignas(4) adc_digi_output_data_t frame[kFrameSamples];
    int                               count = 0;
    while (count < kN)
    {
        // If DMA already has a full block when Stop arrives, finish draining it.
        if (releaseTime() && !lastUs)
        {
            return BlockStatus::Cancelled;
        }
        if (esp_timer_get_time() - start >= kBudgetUs)
        {
            return BlockStatus::Gap;
        }

        uint32_t bytes = 0;
        auto     err   = adc_continuous_read(adc, reinterpret_cast<uint8_t*>(frame), sizeof(frame), &bytes, 5);
        if (err == ESP_ERR_TIMEOUT)
        {
            continue;
        }
        if (err == ESP_ERR_INVALID_STATE)
        {
            return BlockStatus::Gap;
        }
        if (err != ESP_OK || !bytes || bytes % sizeof(frame[0]) != 0)
        {
            return BlockStatus::Fault;
        }
        for (size_t i = 0; i < bytes / sizeof(frame[0]) && count < kN; ++i)
        {
            if (frame[i].type1.channel != hw::kRadarAdcChannel)
            {
                return BlockStatus::Gap;
            }
            data->raw[count++] = frame[i].type1.data;
        }
        if (count >= kN / 2 && !event.midpointUs)
        {
            event.kind       = RadarEventKind::Midpoint;
            event.midpointUs = halfUs;
            publish(event);
        }
    }
    return BlockStatus::Complete;
}

// Timestamp DMA completion at the frame boundaries. Time spent waiting for the
// worker, running the FFT or transmitting over USB must never shift the IMU sample.
static bool IRAM_ATTR frameDone(adc_continuous_handle_t, const adc_continuous_evt_data_t*, void*)
{
    const uint32_t n = frames + 1;
    frames           = n;
    if (n == kN / (2 * kFrameSamples))
    {
        halfUs = esp_timer_get_time();
    }
    if (n == kN / kFrameSamples)
    {
        lastUs = esp_timer_get_time();
    }
    return false;
}

static bool IRAM_ATTR poolOverflow(adc_continuous_handle_t, const adc_continuous_evt_data_t*, void*)
{
    overflows = overflows + 1;
    return false;
}

static float sampleRateHz()
{
    // Classic ESP32, IDF 5.3 adc_hal_digi_sample_freq_config: PLL_D2 (160 MHz)
    // divided by fractional MCLK divider, RX BCLK divider and two clocks/sample.
    // Read back the programmed dividers while I2S0 is running. Timing the task
    // would mix scheduler jitter into the scale factor for every measurement.
    const float base    = I2S0.clkm_conf.clkm_div_num;
    const float a       = I2S0.clkm_conf.clkm_div_a;
    const float b       = I2S0.clkm_conf.clkm_div_b;
    const float bclk    = I2S0.sample_rate_conf.rx_bck_div_num;
    const float divider = base + (a > 0 ? b / a : 0);
    return divider > 0 && bclk > 0 ? 160000000.0f / (2 * bclk * divider) : 0;
}

// -----------------------------------------------------------------------------
// Signal processing
// -----------------------------------------------------------------------------

static bool analyzeBlock(RadarEvent& event, SampleDump& view)
{
    // We're not dumb enough to measure while the weapon is accelerating. The
    // judge or referee is also trained in separating stuck robots and putting
    // out LiPo fires. Treat each complete window as a steady-speed observation.
    uint32_t sum     = 0;
    int      clipped = 0;
    for (uint16_t value : data->raw)
    {
        sum += value;
        if (value == 0 || value == 4095)
        {
            ++clipped;
        }
    }
    const float mean    = float(sum) / kN;
    float       squares = 0;
    for (int i = 0; i < kN; ++i)
    {
        const float ac = data->raw[i] - mean;
        // Compute RMS before applying the window. This measures IF amplitude
        // regardless of which peak wins, or even if we fail to identify a peak.
        squares += ac * ac;
        data->bins[2 * i]     = ac * data->window[i];
        data->bins[2 * i + 1] = 0;
    }
    event.ifRmsCounts     = sqrtf(squares / kN);
    event.strengthPercent = strengthPercent(event.ifRmsCounts);

    // Keep all N complex bins in frequency order, including DC and the mirrored
    // half. Even rejected readings should be available for a USB investigation.
    const TimeUs before = esp_timer_get_time();
    if (dsps_fft2r_fc32(data->bins, kN) != ESP_OK || dsps_bit_rev_fc32(data->bins, kN) != ESP_OK)
    {
        return false;
    }
    view.fftUs = esp_timer_get_time() - before;

    // Stock Core2 boards can have a floating input. Require a plausible preamp
    // bias and avoid trusting clipping harmonics, independently of FFT confidence.
    if (view.sampleRateHz <= 0 || mean < cfg::kMinBiasCounts || mean > 4095 - cfg::kMinBiasCounts ||
        100.0f * clipped > cfg::kMaxClippedPercent * kN)
    {
        return true;
    }

    const float bin = findTipBin(view.sampleRateHz);
    if (bin > 0)
    {
        // fD = 2 * v * carrier / c. The 300 MPH design target is not a ceiling.
        const float dopplerHz = bin * view.sampleRateHz / kN;
        event.radialMps       = dopplerHz * cfg::kSpeedScale * (constants::kLightSpeedMps / (2 * cfg::kCarrierHz));
        event.valid           = true;
    }
    return true;
}

static float findTipBin(float rate)
{
    // Experimental. The strongest reflection may come from the hub. Start at
    // the fast end and look for the highest credible local maximum. Ignore DC
    // and leave one neighbor either side for sub-bin frequency interpolation.
    constexpr int last  = kN / 2 - 1;
    const int     first = std::max(2, int(ceilf(cfg::kMinDopplerHz * kN / rate)));
    if (first > last)
    {
        return 0;
    }

    float maximum = 0, total = 0;
    for (int k = first; k <= last; ++k)
    {
        const float p = binPower(k);
        maximum       = fmaxf(maximum, p);
        total += p;
    }

    // A Hann-windowed real sine puts about amplitude * (N-1)/4 into the
    // positive peak. Reject tiny peaks and sidelobes of a much stronger tone.
    const float minBin    = cfg::kMinPeakCounts * (kN - 1) / 4;
    float       threshold = fmaxf(minBin * minBin, maximum * cfg::kMinPeakFraction * cfg::kMinPeakFraction);

    // Searching 2,000 bins gives random noise many chances to exceed a purely
    // local threshold. Add a broadband floor with individual contributions
    // limited so one real tone doesn't drown out every weaker candidate.
    const int   count      = last - first + 1;
    const float cap        = 4 * total / count;
    float       background = 0;
    for (int k = first; k <= last; ++k)
    {
        background += fminf(binPower(k), cap);
    }
    threshold            = fmaxf(threshold, 24 * background / count);
    const float minRatio = powf(10.0f, cfg::kMinPeakSnrDb / 10.0f);

    for (int k = last; k >= first; --k)
    {
        const float p = binPower(k);
        if (p <= 0 || p < threshold)
        {
            continue;
        }
        const float left = binPower(k - 1), right = binPower(k + 1);
        if (p < left || p <= right)
        {
            continue;
        }

        // Skip the main lobe when estimating the noise floor beside this peak.
        float noise     = 0;
        int   neighbors = 0;
        for (int offset = 3; offset <= 14; ++offset)
        {
            if (k - offset >= first)
            {
                noise += binPower(k - offset);
                ++neighbors;
            }
            if (k + offset <= last)
            {
                noise += binPower(k + offset);
                ++neighbors;
            }
        }
        if (!neighbors || p * neighbors < minRatio * noise || weakHarmonic(k, p))
        {
            continue;
        }

        // Three-bin Hann interpolation. Stronger right neighbor means the true
        // frequency is a little above bin k. Avoid rounding before angle correction.
        const float l = sqrtf(left), r = sqrtf(right);
        return k + 2 * (r - l) / (l + 2 * sqrtf(p) + r);
    }
    return 0;
}

static float binPower(int bin)
{
    const float* x = data->bins + 2 * bin;
    return x[0] * x[0] + x[1] * x[1];
}

static bool weakHarmonic(int bin, float power)
{
    // A weak line very near a multiple of a dominant peak is suspicious.
    // Check this assumption against actual blades once we have recorded data.
    for (int harmonic = 2; harmonic <= 4; ++harmonic)
    {
        const int base = (bin + harmonic / 2) / harmonic;
        if (base > 1 && binPower(base) > 16 * power)
        {
            return true;
        }
    }
    return false;
}

static uint8_t strengthPercent(float rmsCounts)
{
    constexpr float low  = cfg::kSignalZeroPeakCounts / 1.41421356237f;
    constexpr float high = cfg::kSignal150PeakCounts / 1.41421356237f;
    static_assert(low > 0 && high > low);
    if (!(rmsCounts > low))
    {
        return 0;
    }
    if (rmsCounts >= high)
    {
        return 150;
    }
    return static_cast<uint8_t>(150.0f * logf(rmsCounts / low) / logf(high / low));
}

// -----------------------------------------------------------------------------
// Angle correction on core 1
// -----------------------------------------------------------------------------

bool compensate(float radialMps, float elevationDeg, float& tipMps)
{
    // Horizontal blade velocity, aligned with the horizontal projection of the
    // beam. We can't infer an azimuth error from gravity. Upward aim bypasses
    // correction deliberately. The horizon's +/-45 degree scale is visual only.
    if (!std::isfinite(radialMps) || radialMps < 0 || !std::isfinite(elevationDeg) || elevationDeg <= -90.0f ||
        elevationDeg > 90.0f)
    {
        return false;
    }
    const float cosine = elevationDeg < 0 ? cosf(elevationDeg * constants::kRadiansPerDegree) : 1.0f;
    if (cosine < 0.01f)
    {
        return false;
    }
    tipMps = radialMps / cosine;
    return std::isfinite(tipMps);
}
} // namespace barker::Radar
