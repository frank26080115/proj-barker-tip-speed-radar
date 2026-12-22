this is a re-adaptation of `firmware\docs\gui-design.md`

through simulation studies, we are less confident that we can obtain a tip speed directly using the doppler effect, and instead, we can use the harmonics detected to become a microwave-tachometer instead.

this means the GUI needs to be revised:

- no need for IMU compensation
- user inputs weapon teeth count
- user inputs weapon diameter

a revised mockup image is at `firmware\docs\mock-gfx\mock-2.png`

we are making the whole screen more interactive:

- the laser mode is now shown beside the battery status, and can be tapped to toggle between the three modes (continuous, blinking, off)
- the text "speed MPH" can be tapped to toggle between units (MPH, KM/H, RRM, RPS, m/s, ft/s)
- tapping the maximum registered reading resets it
- the speed limit red dotted line will have the configured limit written on it, and tapping that number brings up the speed limit setting screen
- the bottom left button is now a tooth icon, and will have the tooth count shown beside it. using that button cycles between 1x 2x 3x 4x.
- the bottom right button is now a measurement icon, and the text there will say, in small text, the weapon diameter, top line is a number, bottom line is a unit. Tapping it brings up a number input dialog
