 ****** 
 
 STM32H723VETx + LAN8720A RMII core + USB. 
 Target: 2 layers, 45 x 40 mm, GND flood on L2, every signal on L1. 

 ******
3V3 is the U3 (AP2112K) output.

CLOCKS: X1 25 MHz drives the PHY, which outputs REF_CLK on pin 11 for the MAC (REGOFF low, MODE = 111 on
RMII series, clocks, test points pull-up (R12) at the PHY. R3
X2 25 MHz drives MCU PH0/PH1 and PLL1. Both crystals are populated;


****
Rwv2 adds SD card but 4 layers
