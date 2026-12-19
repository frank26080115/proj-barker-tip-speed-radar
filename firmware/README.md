# Barker Tip Speed Radar firmware

This PlatformIO project targets the M5Stack Core2 with Arduino. It uses the same pioarduino platform, M5Unified board library, and M5GFX graphics library versions as The-Fly, with the platform's stock Arduino SDK packages.

Open `firmware` as the PlatformIO project folder, or run these commands from that directory:

```sh
pio run
pio run --target upload
pio device monitor
```

After boot, the Core2 should display `Barker Tip Speed Radar` and print a startup message at 115200 baud.
