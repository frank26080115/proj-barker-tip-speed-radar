# Barker Tip Speed Radar firmware

Open this directory as a PlatformIO project. The default environment is `m5stack-core2`, using Arduino, M5Unified, M5GFX and the ESP-DSP library from the stock SDK. Run these commands from `firmware`.

```sh
pio run
pio run --target upload
pio device monitor
```

The dashboard opens with empty plots. The USB console runs at **921600 baud** and stays quiet until you send a [command](docs/usb-debugging.md). Type `version` and press Enter to check the connection.

## Trying it on a stock Core2

* Tap the angle button to show the live horizon. The right button is hidden until a valid IMU reading arrives. Hold the display facing you and point the back of the unit down. The angle should go negative. The `imu` command prints roll, pitch and relative yaw.
* Hold the center button to collect readings. The green outline follows the press. Release to stop. For a USB capture, send `start`, hold the center button, then send `stop`. The input is still the real ADC on GPIO35. With no preamp attached it can pick up noise. Expect dashes and `nan` on rejected readings. Any apparent speed on a floating pin is meaningless.
* Tap the trash can to clear history. Keeping it down for five seconds opens settings. Lift your finger, edit the digits, units or laser icon, then use the right button to save or the left to discard. Reboot to check persistence. Changing units leaves the digits alone.
* Try `beep` and `shake` to exercise the speaker and vibration motor. Unplug USB to check that the battery icon loses its lightning bolt.

## With the Barker daughterboard

The [hardware mappings](inc/barker_hardware.h) match the schematic. GPIO19 switches the HB100 supply. GPIO25 operates the laser switch. The laser defaults to continuous while the center button is held or the horizon is visible. Select Off in settings before testing if you want the beam disabled.

Check the IF bias, clipping, settling time and peak selection against real recordings before relying on measured speeds. The [sampling study](docs/adc-sampling-study.md) has reference frequencies for checking the ADC and FFT. The [tuning header](inc/barker_conf.h) contains the initial thresholds. The highest credible Doppler peak still needs to be checked against an independent tip speed measurement.

See the [firmware design](docs/fw-design.md) and [GUI design](docs/gui-design.md) for timing, controls and how measurements are interpreted.
