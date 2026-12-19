# proj-barker-tip-speed-radar

Experimental radar for measuring battlebots weapon tip speeds

As the speed of an object increases, the Doppler shift would result in the IF signal presenting higher frequency components.

Uses an inexpensive HB100 radar module and a ESP32 (prototyped using a M5Stack Core2). The HB100 sits on a PCB that contains a pre-amplifier circuit. The PCB is attached to the M5Stack. The ESP32 samples the amplified IF signal and performs a FFT to find the highest frequency detected.