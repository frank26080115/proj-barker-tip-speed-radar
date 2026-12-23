The screen is 320 x 240, landscape, black background. The mockup below is actual size.

# Main Dashboard

![Microwave tachometer dashboard](mock-gfx/mock-2.png)

After playing with the [radar simulator](../../tools/radar_sim/docs/bessel-report.md) I'm a lot less confident that I can pick out which part of the Doppler spectrum is the tip of the weapon. I can see a whole bunch of peaks that are very evenly spaced though. What if we just made a microwave tachometer?

Say the peaks are 200 Hz apart. If that's a tooth going by 200 times a second, how fast is the weapon spinning? Well, how many teeth does it have?

If I've got a 2 tooth bar that's 100 revolutions per second, or 6000 RPM. To get the tip speed I also need to know how big a circle the tips sweep out. If the diameter is 150 mm, the tip is doing 47.1 m/s.

I still want to point this thing at the weapon, hold the radar button, let go, and *then* look at the screen. Up until then I'm probably looking at the laser dot. Leave both plots and both numbers there for me to look at. If I want another reading I can just hold the button again.

I put `888.8` in both spots and `123.4 in` beside the ruler to see how much room we have. The solid red strip is where the signal strength plot goes. When we first turn it on both plots should be empty and both speed readings should be dashes.

## The 3 buttons

The bottom 40 pixels are still for the 3 buttons. I'd like to be able to read the tooth count and the diameter at a glance. If I walk over to the next robot and the last guy had a 12 inch bar on his, that's a pretty important thing to know before I tell somebody how fast their 6 inch bar is going.

| Left | Middle | Right |
| --- | --- | --- |
| Tooth and `1x` | ![Radar](mock-gfx/radar.png) | Diameter and ruler |
| Tap to cycle through `1x`, `2x`, `3x`, `4x` and back to `1x` | Hold to take readings, let go to stop | Tap to enter the weapon diameter |

The buttons on the device are centered at X=53, 160 and 266. The radar graphic is still 80 x 40 at X=120 Y=200. On the left the tooth goes first and the count goes beside it. On the right the ruler goes all the way over on the right edge. Put the number to the left of it with the units centered underneath, in `Font0`.

The picture and the text beside it are all one button. I don't want to have to hit the ruler. Draw a white box around the whole thing as soon as I press either outside button. Green for the radar button. Leave the box there as long as I'm holding it, with at least 100 ms of flash even for a really quick tap.

Give me one good strong click when I press any of the 3 buttons. Holding the radar button shouldn't keep the thing vibrating and holding the tooth button shouldn't cycle through all 4 choices.

If I change the tooth count or save a different diameter, I'd clear both plots and put dashes in both spots. I don't want the last robot's MAX showing up beside this one's speed. If all I've done is open the diameter screen to have a look and come back out, leave everything alone.

## How much room do we have?

Tilting the radar doesn't change how many times a second a tooth goes by. We don't need the IMU compensation or the artificial horizon from the [old dashboard](gui-design.md). We get the whole 320 pixels for both plots and the numbers all the time.

I'm calling the dividing lines Y=40, 160, 189 and 200. If we're counting pixels starting at 0, the lines themselves are on rows 39, 159, 188 and 199.

| Rows | What's there |
| --- | --- |
| 0 to 158 | Speed plot, with the battery, laser mode and speed limit drawn over it |
| 159 | White line, 0 speed |
| 160 to 187 | MAX, the two speeds and the units |
| 188 | Grey line |
| 189 to 198 | Signal strength plot |
| 199 | Grey line |
| 200 to 239 | Buttons |

## Speed plot

The latest reading goes at X=319. Each time we try to take a reading, move both plots left by 1 pixel. One column per measurement attempt, regardless of elapsed time. If I've taken 20 readings I should see 20 columns all the way over on the right and a whole lot of black on the left.

When I let go of the radar button, leave 2 blank columns between that run and the next one. Don't count those as readings. If I spend a minute looking at the screen I still only want those 2 blank columns.

Each reading is a vertical line growing upwards from the white line at Y=160. The dark red dashed line at Y=40 is the speed limit. Just above the left end of it write `Lim=250` like in the mockup. If I've set it to 250.5 I want to see the .5 too. **Tap the number to configure the speed limit.** Give me the whole label to tap. Leave the rest of the dashed line available for picking a sample.

The line stays put. We have 120 pixels to get up to the limit and another 40 to show how much we went over by. Say the limit is 240 MPH. Each pixel is worth 2 MPH. A reading of 120 MPH comes halfway up to the dashed line. A reading of 260 MPH sticks out 10 pixels above it.

 * Up to and including the limit, the whole bar is green.
 * Over the limit, the portion below the line is yellow and the portion above it is bright red.
 * If we go off the top of the screen that's ok. The numbers below the plot will still tell us how fast it went.

At 240.1 MPH I still want at least 1 red pixel. That's also why the whole bottom part of that bar turns yellow. Good luck spotting 1 red pixel in a sea of green.

Give me a quick double beep the first time we get a confident reading over the limit. Once is plenty if it stays over. Give it a full second of good readings at or below the limit before beeping again. Losing the signal doesn't count. A new press of the radar button gets a fresh warning.

We're testing combat robots. It's going to be loud enough that I might not hear it anyways. That's why I don't want to spend much time on mute/unmute. Leave the beep on and skip the mute button.

## Signal strength

The 10 pixel high strip between the grey lines is a second plot. The bars grow upwards from the bottom. At 10% signal I should see a 1 pixel tall red line, at 50% a 5 pixel tall yellow line and at 100% a 10 pixel tall green line. We can measure up to 150% but anything from 100% up looks the same here.

If I see a suspiciously fast reading I want to look straight down from it and see how strong the IF signal was **for that particular reading**. Keep the columns lined up. If we lose the signal altogether, leave a gap in both plots.

We could have a perfectly good strong signal and still be picking up the motor. If we can't tell which set of peaks belongs to the weapon, show me the signal strength, leave a gap in the speed plot and put dashes where the speed would go. Don't let that reading set MAX or make the thing beep.

## The numbers

On the very very left is the little vertical MAX graphic ![MAX](mock-gfx/max.png). It's 9 x 28 pixels and fits exactly between the white line and the grey line. Beside it, left justified, is the highest confident reading I've had since I last reset MAX. Even if it's scrolled off the plot I still want to know what it was. On the far right, right justified, is the latest reading.

**Tap MAX or the number beside it to reset just MAX.** Leave the plots and the reading on the right alone. Show dashes beside MAX until we get another good reading. If the old record is still sitting there on the plot, don't go and find it again.

Use `Font4` for both numbers. It's 26 pixels tall so we have a pixel to spare above and below. Show `87.6` instead of `087.6`. I'd use whole numbers for RPM so we have room for `14230`. One decimal place for the others. There's a difference between measuring 0 and having no reading yet.

Each number is white up to and including the limit and turns red when it's over. If the limit is 250 MPH and the weapon hits 253.4 MPH and then slows down to 230.0 MPH, I should see a red 253.4 beside MAX and a white 230.0 on the right.

## Changing units

Put `SPEED` at X=160, centered, with the units directly underneath. I think `Font0` is about right for both lines. Leave them there as the numbers on either side change width.

Tap either line to go from `MPH` to `KM/H` to `RPM` to `RPS` to `m/s` to `ft/s` and back to `MPH`. One step per tap.

I want to be able to take a reading in MPH, let go, tap twice and see what RPM that was. Change both numbers and the number on the dashed line to match. The heights and colours of the bars should stay exactly the same. If it was over the limit in MPH it's still over the limit in RPM.

## Looking at a particular sample

Once I've let go of the radar button I can touch the speed plot and slide my finger along it. Turn the selected column blue and show me that reading on the right in blue. If it was over the limit, red wins for the number. If I pick a gap, show dashes.

Leave it selected when I lift my finger. I should be able to change units and still be looking at the same sample. Leave MAX alone and don't beep again. The next time I press the radar button we're back to showing the latest reading.

If I start dragging on the plot and slide over the speed limit or the laser graphic, keep dragging. I don't want to end up in a settings screen halfway through looking at a run.

## Battery

![Full](mock-gfx/batt-full.png) ![Partly full](mock-gfx/batt-66.png) ![Low](mock-gfx/batt-low.png) ![Almost dead](mock-gfx/batt-dead.png) ![Charging](mock-gfx/batt-chg-half.png) ![Charged](mock-gfx/batt-chg-full.png)

One of these is always at X=0 Y=0. They're all 30 x 12. Let the plot go behind the battery and the laser graphic. I don't want to give up a whole bunch of samples to make room for them.

Keep the lightning bolt on as long as USB is plugged in, even after the battery finishes charging. If we can't tell how full the battery is while plugged in, show the full battery with the lightning bolt. See [Battery icon](fw-design.md#battery-icon) for how we pick each graphic.

## Laser mode

| Continuous | Blink | Off |
| :---: | :---: | :---: |
| ![Solid beam](mock-gfx/laser-mode-on.png) | ![Dashed beam](mock-gfx/laser-mode-blink.png) | ![Red X](mock-gfx/laser-mode-off.png) |

Show one of these 40 x 12 graphics beside the battery, at about X=44 Y=0. Tap it to go from continuous to blink to off and back to continuous. If I see the solid line and want the laser off I tap it twice. Leave the little red X there so I know where to tap to turn it back on.

I'd give it a bit of extra room underneath for my finger. The gaps in the dashed line count too. Change the picture right away and remember which one I picked.

The picture tells me what the laser will do when I hold the radar button. Let go and the laser goes out. In blink mode start with the dot on. In off mode I can still take readings as usual.

# Configuration Screens

| Tap the limit on the plot | Tap the diameter or ruler |
| :---: | :---: |
| ![Speed limit](mock-gfx/mock-config.png) | ![Weapon diameter](mock-gfx/mock-measure.png) |

## Changing the number

Both screens use the same [number spinner](number-spinner.md). Tap a triangle to change one digit by 1 or drag the digit up and down. The digits stop at 0 and 9.

I want to see the leading zeroes here. If the limit is 85 MPH, show `085.0` so I can still get at the hundreds digit.

## Speed limit

I can save anything from `050.0` through `999.9` in either MPH or KM/H. Let me change the digits in any order and check the minimum when I hit Save. I'd start at 250.0 MPH.

Even if I'm looking at RPM on the dashboard, bring up the limit in the units I used to set it. The event's speed limit is the same for everybody. The RPM it takes to get there depends on whose weapon I'm measuring.

If I change the limit, I'd like to see the same run drawn against the new limit. Leave MAX and the reading I picked alone, redraw the bars and update the colours. Don't beep at me for an old reading.

## Weapon diameter

I want the diameter of the circle swept out by the very outside tip. If it's a single tooth sticking out 3 inches from the center of the shaft, I still need to put in 6 inches. Measuring from that tooth to the back of the disk could give me a completely different answer.

If I put in `06.00` and pick `in`, show `6.00` over `in` beside the ruler when I get back to the dashboard. If I put in `152.4` and pick `mm`, show `152.4` over `mm`. Those two should give me exactly the same tip speed. Don't let me save a diameter of zero.

## Units

Below the number put the 2 choices side by side in white. Tap either one and the thin green box moves to surround the one I tapped. **Leave the digits alone here.** If I just finished putting in 250.0 and then tap KM/H, I want 250.0 KM/H. I'm probably going to change the number first and pick the units second.

## Getting back to the dashboard

At the bottom we have 2 buttons this time. The middle is blank.

| Left, X=23 Y=200 | Right, X=236 Y=200 |
| :---: | :---: |
| ![Discard](mock-gfx/trash.png) | ![Save](mock-gfx/save.png) |
| Throw away my changes | Save this setting |

Both graphics are 60 x 40. Leave the radar and laser off while I'm in either screen. Wait for me to lift my finger before accepting a new press. In particular the button I just used to get into the diameter screen is now the Save button.

Either button takes me straight back to the dashboard. Remember the settings the next time I turn the thing on too.
