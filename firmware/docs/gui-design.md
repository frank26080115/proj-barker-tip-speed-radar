The screen is 320 x 240

# Main Dashboard

We will use a full screen buffer, full screen refreshes.

The bottom of the screen is a 40 pixel high section that shows icons, each corresponding to the 3 buttons at the bottom of the device. From left to right:

 * trash can, delete data (resets all captured data)
 * radar, hold to activate radar and sample data
 * angle, toggles IMU mode

(the button sprites are either 60x40 or 80x40)

above these icons, at Y=200, is a grey line spanning the whole screen width, acting as a divider, always

the region above this grey line at Y=200 is optionally divided. In not-using-IMU mode, it has one big area for plots and data. In the using-IMU-compensation mode, it is divided into a left area with the same plots and data but just showing less of it, but the right side is for a artificial horizon representing the IMU angle.

The artificial horizon area is a rectangular region 50 pixels wide, 200 high, placed at X=270 Y=0. This will overlap with the grey line, that's ok. There is always to be a horizontal line centered at Y=100 as the zero degree line, this line should be red. dark-green is "ground" (below horizon), blue is "sky". 100 pixels equates to 45 degrees.

I propose the drawing algorithm simply: draw the blue rectangle, draws vertical brown lines across all X, then draw the red line, then draw red text over the red line indicating a numerical degree reading

At Y=189 should be another horizontal divider line, grey. The region between Y=189 and Y=200 is a strip of space 10 pixels high. This region is reserved for a graphical plot representation of signal strength. The X coordinate along this strip is the t (time) coordinate, and it vertically maps to the samples that will be shown in a plot above. The plot shall be vertical bars growing from the bottom, 100% signal would be a 10 pixel tall green vertical line, 10% signal would be a 1 pixel tall red vertical line, etc

At Y=160, there is a white horizontal line, this is the bottom of the speed plot, representing 0 speed.

between Y=160 and Y=189, we have a region for text. On the very very left, it will show "MAX" vertically, I have a graphic sprite for this. Beside that, left-justified, we will use `Font4` (I think this is a 26 pixel tall font, we have 29 pix of room) to display the registered maximum detected speed. On the right side of this region, right justified, we will also use `Font4` to show the speed of the latest sample. In between these two, centered, we will show two lines, "SPEED" and the unit, like "MPH". The X coordinates involved here depends on if the artificial horizon is being shown or not.

between Y=0 and Y=160 is our speed plot. at Y=40 there is to be a dark red dashed line spanning the entire screen. This dark red line is where the speed limit is. I propose the plot be drawn as vertical lines starting from the bottom, and the line is usually green, but if the sample is over the speed limit, the segment below the limit is yellow and the segment above the limit is red. If the sample is over the speed limit, at least one red pixel must exist

the left edge of the plot will be the oldest sample while the right edge of the plot will be the latest sample. One X pixel is one sample regardless of sample rate

the top left corner of the screen will always show one of the battery icons, this will go over the plot