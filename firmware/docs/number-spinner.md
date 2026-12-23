# Number spinner

I want to use the same control anywhere I need to enter a number. If I'm changing the speed limit from 250.0 to 150.0 I should be able to do that with one tap.

| Speed limit | Weapon diameter |
| :---: | :---: |
| ![Speed limit with one decimal place](mock-gfx/mock-config.png) | ![Diameter with two decimal places](mock-gfx/mock-measure.png) |

The spinner is just the number and the little triangles above and below it. The screen it's on takes care of the title, units, Save and Discard.

## Behaviour

Draw each digit individually. Keep the leading zeroes so there's always somewhere to put my finger. The decimal point stays put and doesn't get any arrows. If there are no decimal places, leave the point out altogether.

Tap the up arrow to add 1 to that digit, or the down arrow to subtract 1. Give me the width of the whole digit to tap. Those triangles are pretty small.

Say I'm starting with `123.4` in the first picture.

 * Tap above the 2 and I get `133.4`.
 * Tap below the 4 and I get `133.3`.
 * Drag the last digit up until I get to `133.9`. Keep dragging and it's still `133.9`.

**Each digit stops at 0 and 9.** No rollover, no carry and no borrowing from the digit beside it.

## Dragging

If I want to go from 1 to 8 I'd much rather drag the digit up than tap the arrow 7 times. Move it one step for each bit of vertical travel and show the new number as I go. Holding my finger still should leave the number alone.

Pick the digit when my finger first touches the number. If I start on the 2 in `123.4` and drift sideways over the 3, I'm still changing the 2. Even if I end up over the units or the Save button, lifting my finger just ends the drag.

Ignore a little bit of finger movement so I can tap without accidentally dragging. Once I've hit 9, let me drag back down to 8 right away. I don't want to have to undo all the extra distance I dragged past 9.

## Decimal places and limits

The value in memory is always an integer. The decimal point is just a drawing instruction. The caller supplies the value and both limits in the same units and divides by 10 for each decimal place when it needs the actual measurement.

| Digits before the point | Decimal places | Integer | What I see |
| --- | --- | --- | --- |
| 3 | 1 | 850 | `085.0` |
| 2 | 2 | 1234 | `12.34` |
| 4 | 0 | 1234 | `1234` |

The minimum and maximum are inclusive. If changing a digit would put the number outside that range, leave the digit alone.

Sometimes I need a wider range while editing. Say I'm going from `100.0` to `085.0` and I change the 1 to a 0 first. For a moment I'll have `000.0`. That's fine. Give the spinner a range of 0 to 9999 and have the speed limit screen check for at least 500 when I hit Save.

## Configurables

 * Font, number colour, arrow colour and background colour. I want to be able to do both colour schemes shown above.
 * Number of digits before the decimal point and number of decimal places.
 * Minimum and maximum integer values allowed while editing.
 * Draw position and digit spacing. Keep the columns a fixed width so the arrows stay put when a 1 becomes an 8.
