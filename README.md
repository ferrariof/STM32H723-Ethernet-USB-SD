<<<<<<< HEAD
---

STM32H723VETx + LAN8720A RMII core + USB. Target: 2 layers, 45 x 40 mm, GND flood on L2, every signal on L1.

---

3V3 is the U3 (AP2112K) output.

Both 25MHz crystals are populated;

---

Rev2 adds SD card but 4 layers

\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_\_28 Pin 2x14 2.54mm expansion
=======
 ****** 
 
 STM32H723VETx + LAN8720A RMII core + USB. 
 2 layers, 45 x 40 mm, 
 GND flood on L2.
 ******
CLOCKS: X1 25 MHz drives the PHY, which outputs REF_CLK.
RMII series, clocks, test points pull-up (R12) at the PHY.
X2 25 MHz drives MCU PH0/PH1 and PLL1.
 Both crystals are populated;
USB Power or via expansion
****
Rev2 adds SD card but 4 layers
>>>>>>> a9462d51e6ff63f05dc37d2bacdec95deb0e72db
