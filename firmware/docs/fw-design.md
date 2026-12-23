# Core and Thread Allocation

I'd start with one thread on each core. The items below are jobs for those two threads.

## Core 1 - UI and controls

 * drawing UI
 * reading buttons and touchscreen (including the 5 second hold)
 * haptic feedback on button presses and audible overspeed warning
 * reading battery
 * reading IMU and figuring out the angle
 * switching the radar and aiming laser on and off
 * compensate for the angle at the time of the reading, if enabled
 * keep track of both plots, latest speed and MAX, and clear them on delete
 * load and save the speed limit, units and laser mode
 * output USB debugging messages

Keep everything on the I2C bus together on this core. This is also the only place that touches the plots, so I can hit delete without having to worry about the other core updating MAX at the same time.

Keep the IMU angle with the speed sample it belongs to. The horizon needs the latest angle all the time, but I don't want a second history buffer that can get out of sync with the plot.

## Core 0 - Radar

 * sampling radar IF signal and discarding incomplete blocks if we lose samples
 * perform FFT and calculate detected speed
 * calculate signal strength and decide if we have a valid speed reading

Keep the raw samples and FFT workspace on this core. It doesn't need to know anything about the screen, the IMU, the speed limit or what units I've picked.

## What counts as one sample?

One press of the radar button is a capture. A capture can contain lots of speed samples. One speed sample is one whole buffer of consecutive ADC readings and one FFT on that buffer. That's one column on the plot.

I'd rather wait a little longer for a reading I can trust. Finish one sample before starting the next. Gaps **between** buffers are fine and don't add empty columns. A gap **inside** a buffer ruins it. Throw it away, count the loss and leave a gap on the plot. Never splice the two sides together.

Allow at most **1 second** from starting the buffer to having a speed and confidence decision ready. Include ADC acquisition, FFT and peak selection. If we run out of time, mark it invalid and start fresh if the button is still down. Power-up settling happens once per capture. USB transfer time is extra.

Use **4,096 readings at 30 kS/s**. That's 136.53 ms just to fill the buffer and about 0.234 MPH per FFT bin. See the [ADC sampling study](adc-sampling-study.md).

We're not dumb enough to measure while the weapon is accelerating. The operator is a judge or referee who's also trained in separating stuck robots and putting out LiPo fires. We're interested in the speed once the weapon has spun up.

Measure acquisition, FFT and total processing time separately.

## Which part of the blade did we just measure?

Honestly I don't know yet. There's no guarantee this project is a good idea but it's sooooooo funny I can't not make it.

The strongest peak could be the hub. The highest frequency could be noise or a harmonic. I'd start by looking for the highest credible Doppler peak, then check that assumption against recorded data. Keep the confidence checks separate from the signal strength bar.

## Signal strength

Take the RMS of the IF signal over those same 4,096 readings. Subtract the average first so we aren't measuring the DC bias. Do this before applying the FFT window. We can repeat the calculation from the raw counts in the USB stream.

I'd use two sine waves as references. For an ideal sine the RMS is the peak amplitude divided by the square root of 2.

| Strength | Doppler test tone | Peak amplitude | RMS in ADC counts |
| --- | --- | ---: | ---: |
| 0% | 50 MPH, about 1,569 Hz | 4 LSB | 2.828 |
| 150% | 250 MPH, about 7,847 Hz | 2,047.5 LSB | 1,447.801 |

The big sine wave just fits between 0 and 4095. The little one swings 4 counts either side of its average. The frequencies are for testing. A given RMS gets the same strength at any speed.

Tune the two peak amplitudes in [barker_conf.h](../inc/barker_conf.h). Call the corresponding RMS values L and H. Start with a logarithmic scale. Below L give it 0%, above H give it 150%. In between use `150 * log(rms / L) / log(H / L)`. If we change the curve later it still has to hit both endpoints.

Keep the percentage up to 150% in the sample. We only have 10 pixels, so the plot fills up at 100% (about 181 RMS counts with this curve). Give it one pixel per complete 10%, up to 10 pixels. Keep the unrounded RMS for calibration.

300 MPH is the design target. Don't throw away a valid peak just because it works out to 301 MPH. Calculate radial speed from the actual sample rate, FFT length and carrier frequency. The usable range depends on the IF circuit and aliasing too. I might not have a safe way to get real data at those speeds. Use synthetic ADC buffers to test the calculation above 300 MPH and keep that separate from validating the radar on a real blade.

## USB debugging

Core 1 runs the [USB command line and radar IF stream](usb-debugging.md). Keep polling it while the radar is idle. The radar button still controls acquisition. Turn off the MOSFET on release before servicing any more USB output.

## What goes between the two?

 * Core 1 to Core 0, a task notification to start or stop taking readings. Give each new press of the radar button a capture number.
 * Core 0 to Core 1, a midpoint marker during acquisition with the capture number, sample number and midpoint timestamp.
 * Core 0 to Core 1, a queue of readings. Each one has the capture number, sample number, time at the middle of the ADC block, uncorrected speed, signal strength and whether the reading was valid.

At the midpoint marker, core 1 latches the live IMU reading for that capture and sample number. Both cores use the same clock. Check the timestamp against the actual midpoint. When the FFT result arrives, use that very same angle and store it in the sample. If we missed the marker or the angle is stale, leave a gap when compensation is enabled. Don't substitute whatever angle I'm holding it at by the time the FFT finishes.

Queue readings by value. For verbose dumps only, pass a separate read-only view of the completed buffers and acknowledge it when sent or cancelled. Never let a pending dump delay the end of capture marker.

If I hit delete, ignore any readings still coming in for the old capture. Same goes for changing IMU modes.

If the queue fills up, drop the oldest queued reading and let the gap in the sample numbers show up as a gap in both plots. Keep a count of how often this happens. We could very well have just thrown away the fastest reading, so I'd like to know about it when testing.

## Task Scheduling

Both core threads should just have big loops calling the various modules' `task()`, `poll()` or `pump()` functions. Each one paces itself and keeps track of what it's doing between calls.

For example, the 5 second hold on the trash can obviously can't sit there waiting 5 seconds. Remember when the button went down and go do everything else.

Same goes for the box around each button. Show it immediately on press (white for trash and angle, green for radar). Clear it once the button is up and the box has been visible for at least 100 ms. Don't delay the button action or keep the radar sampling for the sake of the flash.

While the artificial horizon is on screen, keep reading the IMU and updating the horizon and angle readout independently of the radar. An empty radar queue or a latched selection on the plot shouldn't freeze the horizon.

 * On core 1, check the buttons and take care of any pending readings before drawing the screen. If 3 readings came in while we were drawing, put all 3 in the plot and check all 3 against MAX. We only need to draw the screen once.
 * On core 0, when the radar is off we can sleep until we're asked to start. Check for stop during acquisition and between samples, including while waiting for a dump acknowledgement.

# Functional

## Button feedback and overspeed warning

We're testing combat robots. It's going to be loud enough that I might not even hear the overspeed warning. That's why I'm not planning to spend much time on mute/unmute. Leave the beep enabled and skip the mute button for now. I still want to be able to spot an overspeed on the plot even if I never heard a thing.

Give the user a short vibration as soon as a button press is accepted. Once per press, even if I hold the button down for 5 seconds.

On core 1, compare each new confident speed reading against the limit after applying angle compensation if enabled. Use the same comparison for the yellow and red bar and the red speed text. Check MAX and the speed on the right independently so MAX stays red even after the weapon slows down. If the speed is over the limit, sound a short, distinct double beep. Don't wait for a new MAX.

I'd give it a full second of confident readings at or below the limit before allowing another warning. Losing the signal doesn't count. Starting a new capture also enables the warning again. I don't care if dumping data over USB throws off the timing during debugging.

Force the speaker onto I2S1. I2S0 is reserved for ADC DMA. Neither the vibration nor the beeps should hold up reading the buttons, updating the horizon or taking measurements.

## Taking a measurement

Hold the radar button (center button) to start sampling. Release it to stop. Each time we power up the radar I'd like to give it a chance to settle before we start accepting readings. We'll have to measure how long that takes. I don't want the highest speed we ever see to be from turning the thing on.

On release, timestamp the stop request and switch off radar power immediately. Use that timestamp to reject any window spanning the power cut. Discard any ADC block that was still filling at release. Keep complete blocks even if we're still doing the FFT. I'd have core 0 tell core 1 when it's done by putting an end of capture marker after the last complete reading in the same queue. Give it the same capture number and make sure it gets through even if the queue was full.

At that point insert 2 zero samples into both plots and stop scrolling. This is just so I can see where one run ended and the next one started. Don't let those 2 zeroes change the latest speed readout.

## History and MAX

The screen is 320 pixels wide so we just need a history of 320 samples. One column per measurement attempt, regardless of elapsed time. Keep the speed, measured angle, correction flag, signal strength and validity together for each sample. With the artificial horizon showing we only see the latest 270. Leave the buffer length alone.

The time covered depends on how long each sample takes and whether we're dumping data over USB. If I let go for a minute and then start again I still only want those 2 zeroes between runs.

Keep MAX separately. If the fastest confident reading was 400 samples ago it'll be gone from the plot but I still want to know what it was. A reading we aren't confident in takes up its usual space in time but can't set MAX.

See the [GUI design](gui-design.md) for how the screen is drawn.

## Looking at a particular sample

While not sampling, the user may touch the plot region. The selected column stays blue. Show the selected speed in blue unless it was over the limit, in which case show it in red. I should be able to slide my finger along the plot, lift it and still see the reading I picked. Leave MAX alone. If I pick a gap, show dashes. Starting sampling again clears this latched selection.

## IMU Compensated Mode

At boot, check the internal I2C bus for the stock Core2 MPU6886, the LSM6DS3TR-C or the ICM-45686. Check the chip ID before writing anything. Both the MPU6886 and the ICM can be at 0x68.

Only offer angle compensation once we have a valid attitude. If there's no IMU, the radar still works. Leave the angle button out entirely, ignore that button on the dashboard and use the full plot width. The right button still means Save in configuration. If readings go stale, turn compensation off and require a fresh tap after recovery.

Tap the angle button to toggle compensation. When it's on, show the artificial horizon.

What we care about is how far above or below horizontal the radar is pointing. Use gravity to figure out which way is down, even if I'm holding the radar sideways.

For example, if I aim straight ahead at the horizon and rotate the whole device 90 degrees like I'm taking a portrait photo, I'm still aiming straight ahead. The correction should still be zero.

We're normally pointing down at a horizontal weapon. With compensation enabled and the beam below horizontal, divide the radial speed by the cosine of the measured elevation. The ground turns yellow below -22 degrees and orange below -30 degrees. These are visual warnings. The 45 degree scale is just where we run out of screen. Reject an unusable angle rather than dividing by zero.

If I'm pointing up, leave the speed alone. That's my super user shortcut to get an uncompensated reading without touching a button. Level also needs no correction. Keep the horizon on and leave the selected mode and history alone.

Compare the resulting speed against MAX and the speed limit. If I tilt the radar afterwards to look at the screen, only the artificial horizon should move.

Tapping the angle button to swap modes will reset all captured data, including MAX and the selected sample.

## Battery icon

Check USB VBUS on the PMIC. I still want the lightning bolt when the battery is full and the charger has stopped charging.

Use the battery voltage in millivolts. See [barker_conf.h](../inc/barker_conf.h) for the thresholds. Each threshold includes the exact voltage shown in the header.

* With VBUS present, use `batt-chg-full` at or above `kBatteryFullMv` and `batt-chg-half` below it. If we can detect USB but can't read the battery voltage, use `batt-chg-full`.
* With VBUS absent, check from highest to lowest. Use `batt-full` at `kBatteryFullMv`, `batt-66` at `kBattery66Mv` and `batt-low` at `kBatteryLowMv`. Below all three, use `batt-dead`.

## Laser

On the dashboard we want the laser when I'm holding the radar button or when IMU compensation is on so I can aim before taking a reading. If neither is true, or I'm in the configuration screen, the laser is off.

When we do want the laser, use the saved mode.

 * Continuous, leave it on.
 * Blink, I'd start with 250 ms on, 83 ms off. Start with the on part so I see the dot right away.
 * Off, leave it off even while sampling. The radar and IMU still work as usual.

Core 1 takes care of the blinking. Don't wait around for the next blink and don't interrupt sampling when the laser goes off.

## Configuration

Use the [number spinner](number-spinner.md) for numeric entry. Pass the speed limit in tenths, so 250.0 MPH goes in as 2500. Let the spinner edit 0 through 9999 and only accept 500 through 9999 as a saved speed limit.

The user can pick a speed limit from 50.0 to 999.9 in steps of 0.1, in either MPH or KM/H. Check the minimum on Save and when loading settings. Let me edit individual digits in any order. Changing units leaves all four digits alone.

Default to 250.0 MPH and continuous laser mode if we haven't saved anything yet.

Each new press on the laser graphic advances the selection one step, continuous to blink to off and back to continuous. Wait for me to lift my finger before accepting another press. Holding it down shouldn't cycle through all 3 modes.

Only save when I hit the save button. If I hit the trash can in the configuration screen, discard all my changes including the laser mode. Either way we come back to an empty plot since I already hit delete to get here.
