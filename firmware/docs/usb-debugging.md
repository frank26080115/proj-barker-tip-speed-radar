# USB debugging

Use **921600 baud, 8N1**. The application starts quiet. Send a lowercase command followed by Enter (CR, LF or CRLF). There's no prompt or echo. The commands take no arguments.

| Command | What happens |
| --- | --- |
| `start` | Stream each complete radar sample until I say stop. I still have to hold the radar button to take readings. |
| `stop` | Stop streaming. Leave the radar button and the plots alone. |
| `imu` | Print one live reading in degrees, e.g. `IMU roll=1.20 pitch=-15.30 yaw=4.56`. Yaw is relative and can drift. |
| `beep` | Run the speaker for 500 ms. |
| `shake` | Run the vibration motor for 500 ms. |
| `version` | Print the firmware version string on its own line. |
| `reboot` | Restart the ESP32. Streaming starts disabled again. |

If the IMU hasn't produced a valid reading yet, print `IMU unavailable`. The two motor and speaker tests shouldn't hold up the buttons or the horizon.

## One line per sample

I'm going to read this with a script. Keep the following format, including the last semicolon and a newline. The dots here stand in for the rest of each array.

```text
RADARIF[t]:123.4;unit;XXXXYYYYZZZZ....;AAAABBBBCCCC....;
```

* `t` is decimal `millis()` when we start sending the record. It wraps at 32 bits.
* The speed is the final reading for that sample, with one decimal place. Use `nan` if we couldn't get a valid speed. I still want to see the data that fooled us. The unit is `MPH` or `KM/H`.
* The first array is the raw ADC buffer in acquisition order, before subtracting the average or applying the window.
* The second array has one magnitude per FFT bin starting at DC. Include the mirrored half too. Keep all 4,096 bins.

Each word is four uppercase hex digits, most significant digit first, including leading zeroes. No spaces, commas or `0x`. With 4,096 readings, each array is 16,384 characters long. The two arrays alone take about 356 ms to send.

For the 16-bit FFT result use `round(16 * abs(X[k]) / N)`, saturated at 65535. Here `X` is the unnormalized complex FFT of the DC-removed, windowed ADC counts. Divide the decoded integer by 16 to get the normalized magnitude in ADC counts. Keep the same scale across samples so we can compare runs. Phase is available by recomputing the FFT from the raw data.

## While we're dumping data

Publish the reading first. Match the final speed to the raw buffer by capture and sample number. Keep both arrays intact until the CLI finishes with them. Send small chunks as space permits and keep checking for incoming commands. Defer text replies until the current line ends.

Releasing the radar button cuts radar power immediately. The dump can finish with the radar off. If I send `stop` halfway through a line, end it with a newline and release the buffers. The receiving script should discard incomplete records and look for the next `RADARIF[` at the start of a line.

See the [firmware design](fw-design.md) for sampling and power control.
