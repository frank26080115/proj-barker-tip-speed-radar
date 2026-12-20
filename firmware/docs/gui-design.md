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

The 3 buttons are centered at X=53, 160 and 266. These are the centers of the icons. If we're measuring from the top left corner of each graphic, here's where they go.

| Button | Dashboard | Configuration | Size | Top left |
| --- | --- | --- | --- | --- |
| Left | Trash | Discard | 60 x 40 | X=23 Y=200 |
| Middle | Radar | Blank | 80 x 40 | X=120 Y=200 |
| Right | Angle | Save | 60 x 40 | X=236 Y=200 |

I have the icons a little off in the mockups, particularly on the configuration screen. The trash can should stay put and the save icon should go exactly where the angle icon was. We're still using the same 2 outside buttons.

There's a grey line across the screen just above the icons at Y=200. The whole bottom bar stays 320 pixels wide even when the artificial horizon is showing.

Pressing the trash can clears both plots, the latest speed and the maximum speed right away. Leave my speed limit and units alone. If I keep holding the button for 5 seconds I also get into the configuration screen.

## How much room do we have?

With IMU compensation off we have the whole 320 pixels for the plots and numbers. With it on we have 270 pixels. The other 50 on the right are for the artificial horizon. Basically if I can see the horizon, I'm using angle compensation.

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

Time goes from left to right. The latest sample is always at the right edge of the plot, X=319 or X=269 depending on whether the horizon is showing. Each time we get another sample everything moves left by 1 pixel. One X pixel is one sample regardless of sample rate.

So if I've only taken 20 samples, I should see 20 columns all the way over on the right and a whole lot of black on the left. If I turn on the artificial horizon I should still see those same 20 columns, just 50 pixels further left. If the plot was full we lose sight of the oldest 50 samples. Don't squish the plot to make it fit.

The plot only scrolls while I'm holding the radar button. I don't want it slowly filling up with zeroes while I'm looking at the results.

Each sample is a vertical line growing upwards from the white line at Y=160. At Y=40 there's a dark red dashed line representing whatever speed limit I've configured. That line stays put even if I change the limit. We always have 120 pixels to get up to the limit and another 40 pixels to show how much we went over by.

For example, if the limit is 240 MPH, each pixel is worth 2 MPH. A reading of 120 MPH comes halfway up to the dashed line. A reading of 260 MPH sticks out 10 pixels above it.

 * Up to and including the limit, the whole vertical bar is green.
 * Over the limit, the portion below the limit is yellow and the portion above it is bright red.
 * If we go off the top of the screen, that's ok. The numbers below the plot will still tell us how fast it went.

I want at least one red pixel if we're over the limit. In the above example 240.1 MPH is only 0.05 pixels over the line. I still want to see it. This is also why I want the entire bottom portion of that particular bar to turn yellow. Good luck spotting one red pixel in a sea of green.

## Signal strength

There's a little 10 pixel high strip between the two grey lines at Y=189 and Y=200. This is basically a second plot with exactly the same time scale as the speed plot.

The bars grow upwards from the bottom of the strip. 10% signal is a 1 pixel tall red line, 100% signal is a 10 pixel tall green line. At 50% I'd expect a 5 pixel tall yellow line.

The important part here is that if I see a suspiciously fast reading, I can look straight down from it and see how good the signal was **for that particular reading**. Even if it happened 3 seconds ago. So if we lose the signal for a few samples, leave the gap in both plots.

## The numbers

On the very very left is the little vertical MAX graphic ![MAX](mock-gfx/max.png). It's 9 x 28 pixels so it fits exactly between the white line and the grey line.

Beside that, left justified, is the maximum speed we've seen since the last time I hit delete. Even if that sample has scrolled off the left side of the screen, it's still the maximum. On the far right, right justified, is the speed of the latest sample.

Use `Font4` for both numbers, white, one decimal place. It's 26 pixels tall so we have a pixel to spare above and below. Show `87.6` instead of `087.6`. I'd use dashes for a reading we don't have yet. There's a difference between measuring 0 MPH and not measuring anything.

In between the two numbers, centered in the space available, is `SPEED` and directly below that either `MPH` or `KM/H`. I think `Font0` is about right for these two lines. Leave them in the same place as the speeds change from 1 to 2 to 3 digits. They only need to move when we gain or lose the 50 pixels on the right.

## Artificial horizon

This occupies the rectangle starting at X=270 Y=0, 50 pixels wide and 200 pixels high. It covers the right ends of the grey and white lines. That's ok. The dashed speed limit line also stops here.

The red horizontal line halfway down at Y=100 is fixed. This is our zero degree reference. Blue is sky and dark green is ground. I've only shown the blue background in the mockup. When I'm holding the radar level the top half should be blue and the bottom half should be green, with the two meeting right at the red line.

I propose we use 100 pixels for 45 degrees. Point the radar up 22.5 degrees and I should see 150 pixels of sky and 50 pixels of ground. Point it down 22.5 degrees and I should see the opposite. At 45 degrees we're all out of screen, but we can still show the angle numerically.

Just above the red line, centered in the 50 pixels, show the angle in red with one decimal place and the degree symbol, like `12.3°` or `-12.3°`. Positive is pointing up.

I'd like the horizon to work even when I'm not holding the radar button so I can use it to aim. With compensation on, the plot, MAX and latest speed should all use the angle at the time each sample was taken. If I tilt the thing up towards my face afterwards to read the numbers, the horizon should move and the speeds should stay put.

## Battery

![Full](mock-gfx/batt-full.png) ![Partly full](mock-gfx/batt-66.png) ![Low](mock-gfx/batt-low.png) ![Almost dead](mock-gfx/batt-dead.png) ![Charging](mock-gfx/batt-chg-half.png) ![Charged](mock-gfx/batt-chg-full.png)

One of these is always in the top left corner of the dashboard at X=0 Y=0. They're all 30 x 12. Let the plot go behind the battery. I don't want to give up 30 samples just to make room for it. The two with the lightning bolt are for when we're plugged in.

# Configuration Screen

![Configure Speed Limit with 123.4 MPH selected](mock-gfx/mock-config.png)

Hold the left button for 5 seconds. As soon as the screen changes I need to be able to let go of that button without immediately exiting the screen I just spent 5 seconds trying to get into. Wait for a positive release and a whole new press.

Across the top, centered, it says "Configure Speed Limit".

## Changing the number

The big white number in the middle is the current speed limit. Here I actually do want the leading zeroes. If I set the limit to 85 MPH I want to see `085.0` because I still need a place to put the plus and minus signs for the hundreds digit.

Each digit has its own plus sign above it and minus sign below it. The decimal point stays put and has neither. In the mockup the centers of the 4 columns are roughly X=67, 112, 155 and 242.

Say the number is `123.4` like in the picture. Tap the plus above the 2 and I get `133.4`. Tap the minus below the 4 and I get `133.3`. I propose each digit just rolls around from 9 to 0 and vice versa, so I can change one digit without messing up the other 3.

The minus sign itself is only about 5 pixels high and I'm doing this with my finger. I'd give it the whole width of the digit and the space between the number and the units. Same idea for the plus signs up top.

## Units

Below that we have `MPH` and `KM/H`, both white, side by side. Tap either one and the thin green box moves to surround the one I tapped. I'd like switching units to keep the same physical speed limit. For example, 250.0 MPH becomes 402.3 KM/H. If I tap MPH again I should be right back at 250.0.

## Getting back to the dashboard

At the bottom we have 2 buttons this time. The middle is blank.

 * ![Discard](mock-gfx/trash.png) Left, throw away my changes and go back to the dashboard.
 * ![Save](mock-gfx/save.png) Right, save the speed limit and units and go back to the dashboard. These are the settings I want the next time I turn the device on too.
