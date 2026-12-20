The screen is 320 x 240, landscape, black background. Both of the mockups below are actual size.

# Main Dashboard

![Main dashboard with IMU compensation turned on](mock-gfx/mock.png)

I want to be able to point this thing at a spinning weapon, hold the radar button, let go, and *then* look at the screen. Up until then I'm probably looking at the laser dot.

So when I let go, leave the plots and both numbers exactly where they were. If I want to take another reading I can just hold the button again. If I want to start over, that's what the trash can is for.

I put `888.8` in both spots in the mockup to see how much room we have for numbers. The solid red strip is to show where the signal strength plot goes. When we first turn the thing on both plots should be empty.

## The 3 buttons

The bottom 40 pixels of the screen are reserved for icons. Each icon sits above the corresponding button at the bottom of the device.

| Left | Middle | Right |
| --- | --- | --- |
| ![Trash can](mock-gfx/trash.png) | ![Radar](mock-gfx/radar.png) | ![Angle](mock-gfx/angle.png) |
| Press to delete all captured data | Hold to activate the radar and take readings | Tap to toggle IMU angle compensation |

If there's no working IMU, leave the right spot blank on the dashboard. No angle button, no flash or click if I tap there, and no artificial horizon. Keep the other two icons where they are. I still need the Save button on the configuration screen.

The 3 buttons are centered at X=53, 160 and 266. These are the centers of the icons. If we're measuring from the top left corner of each graphic, here's where they go.

| Button | Dashboard | Configuration | Size | Top left |
| --- | --- | --- | --- | --- |
| Left | Trash | Discard | 60 x 40 | X=23 Y=200 |
| Middle | Radar | Blank | 80 x 40 | X=120 Y=200 |
| Right | Angle | Save | 60 x 40 | X=236 Y=200 |

I have the icons a little off in the mockups, particularly on the configuration screen. The trash can should stay put and the save icon should go exactly where the angle icon was. We're still using the same 2 outside buttons.

There's a grey line across the screen just above the icons at Y=200. The whole bottom bar stays 320 pixels wide even when the artificial horizon is showing.

As soon as I press a button, draw a box around its icon. White for the trash can and the angle button, green for the center radar button. Leave the box there the whole time I'm holding the button. Even if I just barely tap it I want to see it flash for at least 100 ms.

I'd also like to feel a little click when I press a button. Just once when I press it. I don't want the thing vibrating the whole time I'm holding the radar button.

Pressing the trash can clears both plots, the latest speed and the maximum speed right away. Leave my speed limit, units and laser mode alone. If I keep holding the button for 5 seconds I also get into the configuration screen.

## How much room do we have?

With IMU compensation off we have the whole 320 pixels for the plots and numbers. With it on we have 270 pixels. The other 50 on the right are for the artificial horizon. Tapping the angle button clears both plots, MAX, the latest speed and any selection, whichever way I'm switching.

I'm calling the dividing lines in the mockup Y=40, 160, 189 and 200. If you're counting pixels starting at 0, the lines themselves are on rows 39, 159, 188 and 199 respectively.

| Rows | What's there |
| --- | --- |
| 0 to 158 | Speed plot, including the dashed speed limit line |
| 159 | White line, 0 speed |
| 160 to 187 | MAX, the two speeds and the units |
| 188 | Grey line |
| 189 to 198 | Signal strength plot |
| 199 | Grey line |
| 200 to 239 | Buttons |

## Speed plot

Time goes from left to right. The latest sample is always at the right edge of the plot, X=319 or X=269 depending on whether the horizon is showing. Each time we get another sample everything moves left by 1 pixel. One column per measurement attempt, regardless of elapsed time.

If I've only taken 20 samples, I should see 20 columns all the way over on the right and a whole lot of black on the left. With the horizon showing, the right edge of the plot is X=269. Just show the latest 270 samples. Don't squish the plot to make it fit.

The plot only scrolls while I'm holding the radar button. I don't want it slowly filling up with zeroes while I'm looking at the results.

Each sample is a vertical line growing upwards from the white line at Y=160. At Y=40 there's a dark red dashed line representing whatever speed limit I've configured. That line stays put even if I change the limit. We always have 120 pixels to get up to the limit and another 40 pixels to show how much we went over by.

For example, if the limit is 240 MPH, each pixel is worth 2 MPH. A reading of 120 MPH comes halfway up to the dashed line. A reading of 260 MPH sticks out 10 pixels above it.

 * Up to and including the limit, the whole vertical bar is green.
 * Over the limit, the portion below the limit is yellow and the portion above it is bright red.
 * If we go off the top of the screen, that's ok. The numbers below the plot will still tell us how fast it went.

I want at least one red pixel if we're over the limit. In the above example 240.1 MPH is only 0.05 pixels over the line. I still want to see it. This is also why I want the entire bottom portion of that particular bar to turn yellow. Good luck spotting one red pixel in a sea of green.

If I'm watching the laser dot I might miss the whole thing anyways. Give me a quick double beep the first time we get a confident reading over the limit. If the weapon stays over the limit, once is plenty. If it slows down for a second and goes over again, beep again.

I should be able to go back and look at that red bar afterwards without setting off the warning again.

## Signal strength

There's a little 10 pixel high strip between the two grey lines at Y=189 and Y=200. This is basically a second plot with the same column for each sample as the speed plot. It shows how strong the IF signal was. Even a good strong signal could be coming from the wrong part of the weapon.

The bars grow upwards from the bottom of the strip. 10% signal is a 1 pixel tall red line, 100% signal is a 10 pixel tall green line. At 50% I'd expect a 5 pixel tall yellow line. We can measure up to 150%, but anything from 100% up gets the same full green bar.

The important part here is that if I see a suspiciously fast reading, I can look straight down from it and see how good the signal was **for that particular reading**. Even if it happened 3 seconds ago. So if we lose the signal for a few samples, leave the gap in both plots.

## The numbers

On the very very left is the little vertical MAX graphic ![MAX](mock-gfx/max.png). It's 9 x 28 pixels so it fits exactly between the white line and the grey line.

Beside that, left justified, is the maximum speed we've seen since the last time I hit delete. Even if that sample has scrolled off the left side of the screen, it's still the maximum. On the far right, right justified, is the speed of the latest sample.

Use `Font4` for both numbers, one decimal place. It's 26 pixels tall so we have a pixel to spare above and below. Show `87.6` instead of `087.6`. I'd use dashes for a reading we don't have yet. There's a difference between measuring 0 MPH and not measuring anything.

Each number is white up to and including the speed limit and turns red when it's over. Say the limit is 250 MPH and the weapon hits 253.4 MPH, then slows down to 230.0 MPH. I should see a red 253.4 beside MAX and a white 230.0 on the right.

When I'm looking at an earlier reading, keep the selected column blue. The speed on the right is normally blue too, but red wins if that reading was over the limit.

In between the two numbers, centered in the space available, is `SPEED` and directly below that either `MPH` or `KM/H`. I think `Font0` is about right for these two lines. Leave them in the same place as the speeds change from 1 to 2 to 3 digits. They only need to move when we gain or lose the 50 pixels on the right.

## Artificial horizon

This occupies the rectangle starting at X=270 Y=0, 50 pixels wide and 200 pixels high. It covers the right ends of the grey and white lines. That's ok. The dashed speed limit line also stops here.

The red horizontal line halfway down at Y=100 is fixed. This is our zero degree reference. Blue is sky and dark green is ground. I've only shown the blue background in the mockup. When I'm holding the radar level the top half should be blue and the bottom half should be green, with the two meeting right at the red line.

I propose we use 100 pixels for 45 degrees. Point the radar up 22.5 degrees and I should see 150 pixels of sky and 50 pixels of ground. Point it down 22.5 degrees and I should see 50 pixels of sky and 150 pixels of yellow ground. At 45 degrees we're all out of screen, but we can still show the angle numerically.

Most of the time I'm pointing down, so the ground takes up most of the display. Leave it dark green down to -22°. Below -22° turn the whole ground yellow. Below -30° turn it orange. Leave the sky blue.

Just above the red line, centered in the 50 pixels, show the angle in red with one decimal place and the degree symbol, like `12.3°` or `-12.3°`. Positive is pointing up.

Whenever the artificial horizon is visible it should follow me around in real time, including the angle readout. Even if I've stopped sampling and I'm looking at a speed reading from 10 seconds ago, I still want to know where I'm pointing the radar right now.

If I point up, skip compensation for that reading. This gives me a quick way to get the raw speed. Leave the horizon showing and don't clear anything. Point down again and we're back to compensating. Each reading keeps the angle we measured at the time. If I tilt the thing up towards my face afterwards to read the numbers, the horizon should move and the speeds should stay put.

## Battery

![Full](mock-gfx/batt-full.png) ![Partly full](mock-gfx/batt-66.png) ![Low](mock-gfx/batt-low.png) ![Almost dead](mock-gfx/batt-dead.png) ![Charging](mock-gfx/batt-chg-half.png) ![Charged](mock-gfx/batt-chg-full.png)

One of these is always in the top left corner of the dashboard at X=0 Y=0. They're all 30 x 12. Let the plot go behind the battery. I don't want to give up 30 samples just to make room for it.

Keep the lightning bolt on as long as USB is plugged in, even after the battery finishes charging. If we can't tell how full the battery is while plugged in, show the full battery with the lightning bolt. See [Battery icon](fw-design.md#battery-icon) for how we pick each graphic.

# Configuration Screen

![Configure Speed Limit with 123.4 MPH and continuous laser selected](mock-gfx/mock-config.png)

Hold the left button for 5 seconds. As soon as the screen changes I need to be able to let go of that button without immediately exiting the screen I just spent 5 seconds trying to get into. Wait for a positive release and a whole new press.

Across the top, centered, it says "Configure Speed Limit".

## Changing the number

The big white number in the middle is the current speed limit. I can save anything from `050.0` through `999.9` in either unit. Here I actually do want the leading zeroes. If I set the limit to 85 MPH I want to see `085.0` because I still need a place to put the plus and minus signs for the hundreds digit.

Each digit has its own plus sign above it and minus sign below it. The decimal point stays put and has neither. In the mockup the centers of the 4 columns are roughly X=67, 112, 155 and 242.

Say the number is `123.4` like in the picture. Tap the plus above the 2 and I get `133.4`. Tap the minus below the 4 and I get `133.3`. I propose each digit just rolls around from 9 to 0 and vice versa, so I can change one digit without messing up the other 3.

The minus sign itself is only about 5 pixels high and I'm doing this with my finger. I'd give it the whole width of the digit and the space between the number and the units. Same idea for the plus signs up top.

## Units

Below that we have `MPH` and `KM/H`, both white, side by side. Tap either one and the thin green box moves to surround the one I tapped. Leave the digits alone. If I set it to 250.0 and then tap KM/H, I want 250.0 KM/H. I'm probably going to change the number first and pick the units second.

## Laser mode

That long red line on the far right of the configuration screen is actually a button. Tap it anywhere along its length to go from continuous to blink to off and then back to continuous.

| Continuous | Blink | Off |
| :---: | :---: | :---: |
| ![Solid beam](mock-gfx/laser-mode-on.png) | ![Dashed beam](mock-gfx/laser-mode-blink.png) | ![Red X and short dashed line](mock-gfx/laser-mode-off.png) |

Only one of these is shown at a time. The picture tells me what I've currently picked. So if I see the solid line like in the mockup and I want the laser off, I tap it twice. Even with the laser off I still need to see the little red X so I know where to tap to turn it back on.

The graphics are 16 x 140 pixels at about X=299 Y=44. I'd give it the whole strip from X=280 to the right edge over that height. I don't want to have to hit a 2 pixel wide line with my finger. The blank part between the X and the dashes counts too.

Tapping it changes the picture right away. Leave the actual laser off while I'm looking at the configuration screen.

## Getting back to the dashboard

At the bottom we have 2 buttons this time. The middle is blank.

 * ![Discard](mock-gfx/trash.png) Left, throw away my changes and go back to the dashboard.
 * ![Save](mock-gfx/save.png) Right, save the speed limit, units and laser mode and go back to the dashboard. These are the settings I want the next time I turn the device on too.
