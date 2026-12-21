# Core2 ADC sampling and FFT sizing

The [firmware design](fw-design.md) uses **one ADC1 channel at 30 kS/s and one 4,096-point FFT per speed sample**. A buffer fills in **136.53 ms**. Bins are **7.324 Hz** apart, or **0.234 mph** radially. Ideal half-bin rounding is **±0.117 mph** for one steady tone. Actual tip speed accuracy is unverified. The original 1,024-point option below meets the initial spacing goal with a shorter observation.

The original ESP32 in the M5Stack Core2 has a **2 MS/s digital ADC ceiling**. The stock ESP-IDF 5.3 SDK headers allow a continuous-mode request from **20 kS/s to 2 MS/s**. The sustained rate depends on whether the firmware drains DMA without gaps under the actual display and application load. [ESP32 datasheet, ADC characteristics](https://www.espressif.com/sites/default/files/documentation/esp32_datasheet_en.pdf#page=43) · [ESP-IDF 5.3 ESP32 ADC limits](https://github.com/espressif/esp-idf/blob/v5.3/components/soc/esp32/include/soc/soc_caps.h)

## Sampling rate and analog bandwidth

- Use ESP-IDF `adc_continuous_*` from the existing Arduino build to get individual hardware-timed conversions. On the classic ESP32 this path uses ADC1 and the I2S0 DMA FIFO. Use GPIO35 (ADC1 channel 7) for IF and force speaker output onto I2S1. The configured rate is for the conversion stream. With one pattern entry, the whole stream is available to the radar channel. [ESP-IDF continuous ADC driver](https://docs.espressif.com/projects/esp-idf/en/v5.3/esp32/api-reference/peripherals/adc_continuous.html) · [ESP32 ADC HAL](https://github.com/espressif/esp-idf/blob/v5.3/components/hal/adc_hal.c)
- The HB100 produces about **31.36 Hz per mph** or **19.49 Hz per km/h** of radial speed at its nominal 10.525 GHz carrier. **300 mph corresponds to 9,408 Hz** at full radial alignment. At 30 kS/s, Nyquist is 15 kHz, with **5.59 kHz** between the top of the target band and Nyquist. Verify that the amplifier passes 9.408 kHz and adequately attenuates out-of-band energy that could alias into the measurement band. [HB100 application note](../../docs/3rd-party/HB100-Microwave-Sensor-Application-Note.pdf)
- Reserve 2 MS/s for a throughput test if needed. It produces **4 MB/s** of sample payload after packing each conversion into a `uint16_t`, compared with **40 kB/s** at 20 kS/s. That excludes driver buffering, copies, and FFT work. If a higher acquisition rate is useful for filtering, low-pass before decimation and use the resulting rate in the FFT calculations.

## FFT buffer options

For a **firmware bench check**, use the carrier and speed of light from the code. The sizing tables use the rounded 31.36 Hz/mph approximation. The firmware uses `2 * 10.525e9 * 0.44704 / 299792458` = 31.38902 Hz/mph before any calibration. With compensation off and the default speed scale, expect 299.7 MPH for the 9,408 Hz test tone below. For exactly 300.0 MPH use 9,416.71 Hz. The difference matters when checking tenths of a mile per hour.

Assumptions are one real-valued channel, a contiguous window of `N` samples, sample rate `Fs`, and one FFT per window. Fill time is `N / Fs`, bin spacing is `Fs / N`, and radial speed spacing is bin spacing divided by 31.36 for mph or 19.49 for km/h. The half-bin column gives the ideal rounding component for an isolated steady tone when the nearest bin is selected. Actual error depends on the signal and estimator.

With a 1,024-point FFT, the sample rate must be below **32,112.64 samples/s** to keep bins strictly below 1 mph. A 512-point FFT would need less than 16.06 kS/s, below the stock continuous ADC driver's minimum request and below the Nyquist requirement for 300 mph.

| Sample rate and FFT size | Fill time | Radial speed per bin | Margin from 300 mph to Nyquist |
| --- | ---: | ---: | ---: |
| 20 kS/s, 1,024 points | 51.20 ms | 0.623 mph | 0.592 kHz |
| 30 kS/s, 1,024 points | 34.13 ms | 0.934 mph | 5.592 kHz |
| **30 kS/s, 4,096 points** | **136.53 ms** | **0.234 mph** | **5.592 kHz** |
| 32 kS/s, 1,024 points | 32.00 ms | 0.996 mph | 6.592 kHz |
| 40 kS/s, 2,048 points | 51.20 ms | 0.623 mph | 10.592 kHz |

At 1,024 points, 32 kS/s is closer to the requested spacing but leaves only about 0.35% margin in effective sample rate before crossing 1 mph/bin. Use the measured rate when converting bin positions to speed. The following table keeps the original 20 kS/s as a reference for how capture time, resolution, and RAM scale.

| Samples | Fill at 20 kS/s | Bin spacing | Radial speed per bin | Ideal half-bin rounding | Raw `uint16_t` | Example FFT working set |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 512 | 25.6 ms | 39.06 Hz | 1.246 mph | ±0.623 mph | 1 KiB | 7 KiB |
| 1,024 | 51.2 ms | 19.53 Hz | 0.623 mph | ±0.311 mph | 2 KiB | 14 KiB |
| 2,048 | 102.4 ms | 9.77 Hz | 0.311 mph | ±0.156 mph | 4 KiB | 28 KiB |
| 4,096 | 204.8 ms | 4.88 Hz | 0.156 mph | ±0.078 mph | 8 KiB | 56 KiB |
| 8,192 | 409.6 ms | 2.44 Hz | 0.078 mph | ±0.039 mph | 16 KiB | 112 KiB |
| 16,384 | 819.2 ms | 1.22 Hz | 0.039 mph | ±0.019 mph | 32 KiB | 224 KiB |
| 32,768 | 1,638.4 ms | 0.61 Hz | 0.019 mph | ±0.010 mph | 64 KiB | 448 KiB |

The working-set example includes the raw samples (`2N` bytes), an in-place complex float32 FFT buffer (`8N`), and a radix-2 coefficient table of `N` floats (`4N`). It assumes window weights are computed as needed and the peak search needs no separate magnitude array. Add `2N` for a second raw buffer if capture overlaps processing. DMA frames, the driver pool, the read buffer, task stacks, and any FFT-library-specific overhead are additional. A real or fixed-point FFT may save RAM. Verify the chosen library's supported lengths and allocations before using the larger rows. [ESP-DSP FFT API](https://docs.espressif.com/projects/esp-dsp/en/latest/esp32/esp-dsp-apis.html#fft)

At **2 MS/s**, 2,048 samples fill in **1.024 ms** but give **31.14 mph/bin**. A **262,144-sample** window takes **131.072 ms** and gives **0.243 mph/bin**, with **512 KiB** of raw samples and **3.5 MiB** in the illustrative complex-float layout. This is a sizing comparison. It would need PSRAM, a transform implementation that supports that length, and measured throughput.

## ESP-DSP transform size in the stock SDK

The installed Core2 Arduino SDK ships both `dsps_fft2r.h` and `libespressif__esp-dsp.a`. The board's `esp32/dio_qspi/include/sdkconfig.h` defines **`CONFIG_DSP_MAX_FFT_SIZE 4096`**. For the radix-2 float32 API, use a power-of-two length up to that configured limit. The **1,024-, 2,048-, and 4,096-point** options fit the current SDK. The **8,192-point and larger** rows are analytical comparisons for this build. A different SDK build or FFT implementation would be needed to use those lengths. [ESP-DSP radix-2 API](https://docs.espressif.com/projects/esp-dsp/en/latest/esp32/esp-dsp-apis.html#fft) · [ESP-DSP size configuration](https://github.com/espressif/esp-dsp/blob/master/Kconfig)

To verify a candidate size in firmware, include `sdkconfig.h` and `dsps_fft2r.h`. Add compile-time checks that `N` is a power of two and `N <= CONFIG_DSP_MAX_FFT_SIZE`. On boot, check that `dsps_fft2r_init_fc32(nullptr, N)` returns `ESP_OK`. An oversized coefficient table returns `ESP_ERR_DSP_PARAM_OUTOFRANGE`. For a quick functional check, fill `2 * N` interleaved floats with the real samples and zero imaginary parts, run `dsps_fft2r_fc32(data, N)` and `dsps_bit_rev_fc32(data, N)`, then check the peak in the positive-frequency half. With a synthetic 9,408 Hz tone, `N = 4096`, and `Fs = 30000`, the expected peak bin is **1,285** before interpolation (1,284.51 fractional). A simulated 10,976 Hz return represents about 350 mph and should peak at bin 1,499. Use synthetic buffers to check the calculation beyond 300 mph without spinning a weapon that fast. Running that test with a signal generator through the IF chain separately verifies the actual sampling rate and analog response. [ESP-DSP FFT example](https://docs.espressif.com/projects/esp-dsp/en/latest/esp32/esp-dsp-examples.html)

A temporary 1,024-point probe compiled and linked successfully with the existing PlatformIO Core2 environment and confirmed the 4,096-point configuration at compile time. Runtime and analog checks are pending.

## Accuracy and useful observation time

- **Bin spacing measures the FFT grid.** A Hann window reduces leakage but spreads a tone across neighboring bins. Interpolation can improve frequency estimates for a clean, isolated peak. Zero-padding makes the grid denser without extending the observation or improving the ability to separate nearby returns. For a brief tip return, the time the return stays visible can be shorter than the buffer fill time. A longer window can smear changing radial speed or blend returns. Compare 1,024-, 2,048-, and 4,096-sample windows on the same capture.
- **The HB100 measures radial velocity.** A return at 15° to the line of sight reads about 3.4% low if treated as full speed, roughly 10.2 mph for a true 300 mph. With a rotating target, geometry and which reflector produced a peak can dominate the half-bin number. Search the useful IF band and require a peak above the local noise floor. Check that the highest accepted frequency tracks the intended return before interpreting it as tip speed. [HB100 application note](../../docs/3rd-party/HB100-Microwave-Sensor-Application-Note.pdf)
- **Measure absolute accuracy.** Feed known tones through the analog chain to check sample-rate scale, bandwidth, clipping, and peak error across the IF band. Measure effective `Fs` over a long, overflow-free capture or infer it from a calibrated tone. Validate the end-to-end speed estimate against a reference such as an optical tachometer and known rotor radius at a controlled viewing angle. Report bias and spread from those runs. ADC amplitude quantization, analog noise and drift, and false peaks affect what can be measured reliably.

## Internal RAM and PSRAM

The Core2 is specified with **520 KB of on-chip SRAM** and **8 MB of physical PSRAM**. On the original ESP32, the directly mapped external RAM window is up to **4 MiB**. The actual allocatable totals and largest contiguous blocks are smaller and depend on the runtime configuration. Check both after M5 initialization and after enabling any display buffers or other features. `heap_caps_get_free_size()` and `heap_caps_get_largest_free_block()` can report separate internal, DMA-capable, and PSRAM budgets. [Core2 specifications](https://docs.m5stack.com/en/core/Core2) · [Espressif PSRAM mapping FAQ](https://docs.espressif.com/projects/esp-faq/en/latest/software-framework/storage/psram.html) · [ESP-IDF heap capabilities](https://docs.espressif.com/projects/esp-idf/en/v5.3/esp32/api-reference/system/mem_alloc.html)

| Configuration | Placement and practical starting point |
| --- | --- |
| Internal RAM only | Keep the DMA path, sample blocks, and FFT workspace internal. For 4,096 points budget **56 KiB** for one 8 KiB raw block, 32 KiB complex transform and 16 KiB coefficients. A stored float Hann window adds 16 KiB. Allow extra for the driver and other allocations. |
| With PSRAM | Keep DMA frames and ISR-accessed storage in internal RAM. Read frames into a small internal staging buffer, then unpack and copy from a task into a PSRAM capture buffer. Start with the FFT workspace internal and use PSRAM for longer histories or queued blocks. A larger FFT can use PSRAM for compatible working arrays, with an on-board timing check under the intended display load. |

**PSRAM works as a downstream buffer at any rate the CPU can sustain.** The classic ESP32's hardware ADC DMA requires internal DMA-capable memory. PSRAM is cached and can be inaccessible when flash cache is disabled, so leave it out of the ADC ISR path. A deeper PSRAM capture buffer can absorb slower downstream processing after frames are copied, but it cannot recover samples lost when the internal driver pool overflows. Count `on_pool_ovf` events and track read errors. Discard windows that span a gap. [ESP-IDF external RAM restrictions](https://docs.espressif.com/projects/esp-idf/en/v5.3/esp32/api-guides/external-ram.html#restrictions) · [ESP-IDF continuous ADC data handling](https://docs.espressif.com/projects/esp-idf/en/v5.3/esp32/api-reference/peripherals/adc_continuous.html)

Measure acquisition, unpacking and FFT timing with the LCD active. The one-second deadline includes peak selection and excludes USB. Gaps between samples allow one set of buffers to be reused. Keep the original counts and complex bins intact until any ASCII hex dump finishes or is cancelled.

## Appendix A - How many times does the weapon go around during one FFT capture?

At **250 MPH**, a 12" weapon goes around almost **16 times** while we're filling one ADC buffer. Even a 48" weapon gets almost 4 revolutions in.

Assume steady RPM. Diameter here means twice the distance from the shaft center to the tip we're measuring. That also works for a single-tooth weapon. Each revolution takes the tip through `π × diameter` inches, and 1 MPH is 17.6 inches per second.

```text
Revolutions per second  = tip speed in MPH × 17.6 / (π × diameter in inches)
Revolutions per capture = revolutions per second × 4096 / 30000
```

Only the **136.53 ms** spent collecting ADC readings counts here. The weapon keeps spinning while we do the FFT or dump the buffer over USB, but we don't get to see any of that motion in this sample.

### Revolutions per capture

| Tip speed | 6" | 12" | 18" | 24" | 30" | 48" |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 50 MPH | 6.37 | 3.19 | 2.12 | 1.59 | 1.27 | 0.80 |
| 100 MPH | 12.75 | 6.37 | 4.25 | 3.19 | 2.55 | 1.59 |
| 150 MPH | 19.12 | 9.56 | 6.37 | 4.78 | 3.82 | 2.39 |
| 200 MPH | 25.50 | 12.75 | 8.50 | 6.37 | 5.10 | 3.19 |
| **250 MPH** | **31.87** | **15.94** | **10.62** | **7.97** | **6.37** | **3.98** |
| 300 MPH | 38.24 | 19.12 | 12.75 | 9.56 | 7.65 | 4.78 |

### At 250 MPH

| Diameter | RPM | Time per revolution | Revolutions per capture |
| ---: | ---: | ---: | ---: |
| 4" | 21,008 | 2.86 ms | 47.81 |
| 6" | 14,006 | 4.28 ms | 31.87 |
| 8" | 10,504 | 5.71 ms | 23.90 |
| 12" | 7,003 | 8.57 ms | 15.94 |
| 18" | 4,669 | 12.85 ms | 10.62 |
| 24" | 3,501 | 17.14 ms | 7.97 |
| 30" | 2,801 | 21.42 ms | 6.37 |
| 36" | 2,334 | 25.70 ms | 5.31 |
| 48" | 1,751 | 34.27 ms | 3.98 |

### What should we look for in the FFT?

Take the 12" weapon at 250 MPH. We get about 257 ADC readings per revolution. If it's a symmetrical bar with two tips, a tip passes any given point on the circle about 32 times during one capture.

Even at perfectly steady RPM, the velocity of each tip along the radar beam keeps changing. When the tip moves directly towards or away from us, we'd expect about 7,847 Hz of Doppler shift. A quarter turn later it's moving across the beam and the radial speed is zero. We only get a fraction of those 257 readings near maximum radial speed.

That's a good reason to try the 4,096-point window. We get repeated chances to see the tip at a favorable angle. At the other extreme, a 48" weapon at 50 MPH only makes 0.80 revolutions. Which part of the rotation we catch can matter.

Once we have real recordings, I'd compare the highest credible peak with the **upper edge of the Doppler spectrum** against an independently measured tip speed. Reflections from different radii, blade passes and harmonics could make those estimates disagree. The USB dump gives us enough data to try both on the exact same capture.
