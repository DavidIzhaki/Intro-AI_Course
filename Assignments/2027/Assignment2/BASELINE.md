# Assignment 2: the 60 course problems and their baselines

The results of four solutions we wrote, measured on seeds 0 to 29 exactly as `ex2_check.py` measures:
a value is the average total reward over the 30 runs, a run cut at the time limit (0.5 x horizon + 20 s) counts 0, and 9 cut runs make the result 0 (TIMEOUT). The best value of each row is in bold.
You pass a problem when your result is at least its baseline. The same baselines are in `BASELINE` in `ex2_check.py`; `python ex2_check.py --list` prints them.

| problem | map | horizon | level | reward type | time limit (s) | sol1 | sol2 | sol3 | sol4 | best | baseline |
|---|---|--:|---|---|--:|--:|--:|--:|--:|--:|--:|
| `p1_h50_easy` | p1 | 50 | easy | balanced | 45 | 30.5 | 31.7 | 32.1 | **32.8** | 32.8 | 21.3 |
| `p1_h400_hard` | p1 | 400 | hard | goal | 220 | 197.1 | 190.4 | 201.5 | **234.3** | 234.3 | 152.3 |
| `p1_h500_tough` | p1 | 500 | tough | reset | 270 | **1123.0** | **1123.0** | 1122.3 | **1123.0** | 1123.0 | 730.0 |
| `p3_h50_easy` | p3 | 50 | easy | goal | 45 | 288.7 | **288.9** | 260.4 | 288.5 | 288.9 | 187.8 |
| `p3_h100_tough` | p3 | 100 | tough | goal | 70 | 302.9 | 268.6 | **323.9** | 310.1 | 323.9 | 210.5 |
| `p3_h200_tough` | p3 | 200 | tough | balanced | 120 | 94.4 | 99.2 | **105.5** | 102.1 | 105.5 | 68.6 |
| `p3_h500_medium` | p3 | 500 | medium | reset | 270 | 1448.4 | 1488.5 | **1509.5** | 1442.8 | 1509.5 | 981.2 |
| `x1_h200_hard` | x1 | 200 | hard | reset | 120 | 110.8 | **111.0** | 108.3 | 110.8 | 111.0 | 72.2 |
| `x1_h400_easy` | x1 | 400 | easy | balanced | 220 | **285.7** | 279.2 | 275.9 | 283.5 | 285.7 | 185.7 |
| `x1_h500_tough` | x1 | 500 | tough | goal | 270 | **115.0** | 93.0 | 99.7 | 114.7 | 115.0 | 74.7 |
| `x2_h100_tough` | x2 | 100 | tough | balanced | 70 | 45.3 | 40.8 | 46.5 | **53.5** | 53.5 | 34.8 |
| `x2_h200_medium` | x2 | 200 | medium | goal | 120 | 311.5 | 314.6 | **315.2** | 296.9 | 315.2 | 204.9 |
| `x2_h400_tough` | x2 | 400 | tough | balanced | 220 | 188.1 | 209.0 | **215.2** | 203.7 | 215.2 | 139.9 |
| `x2_h500_hard` | x2 | 500 | hard | balanced | 270 | 107.1 | 106.1 | **132.3** | 124.2 | 132.3 | 86.0 |
| `x3_h50_medium` | x3 | 50 | medium | reset | 45 | 81.6 | 85.0 | **111.3** | 81.6 | 111.3 | 72.3 |
| `x3_h100_tough` | x3 | 100 | tough | goal | 70 | 217.9 | 189.4 | 197.5 | **238.3** | 238.3 | 154.9 |
| `x3_h300_easy` | x3 | 300 | easy | balanced | 170 | 159.8 | 156.9 | **160.4** | 159.9 | 160.4 | 104.2 |
| `x4_h50_easy` | x4 | 50 | easy | reset | 45 | 53.8 | 50.7 | 54.8 | **56.2** | 56.2 | 36.5 |
| `x4_h100_medium` | x4 | 100 | medium | goal | 70 | 63.7 | 62.0 | 54.9 | **69.3** | 69.3 | 45.0 |
| `x4_h300_hard` | x4 | 300 | hard | goal | 170 | 37.6 | 37.4 | 49.9 | **56.1** | 56.1 | 36.4 |
| `x4_h500_hard` | x4 | 500 | hard | reset | 270 | 170.0 | 170.0 | **174.6** | 165.4 | 174.6 | 113.5 |
| `x5_h50_tough` | x5 | 50 | tough | reset | 45 | 91.8 | 93.3 | 98.6 | **101.5** | 101.5 | 66.0 |
| `x5_h300_medium` | x5 | 300 | medium | balanced | 170 | 194.0 | 175.9 | **194.8** | 186.5 | 194.8 | 126.6 |
| `x5_h400_easy` | x5 | 400 | easy | goal | 220 | 731.3 | 669.6 | 701.7 | **737.1** | 737.1 | 479.1 |
| `x5_h500_hard` | x5 | 500 | hard | balanced | 270 | 147.2 | 157.7 | **163.0** | 150.2 | 163.0 | 106.0 |
| `x6_h100_medium` | x6 | 100 | medium | balanced | 70 | **55.2** | **55.2** | 54.8 | **55.2** | 55.2 | 35.9 |
| `x6_h200_easy` | x6 | 200 | easy | goal | 120 | 661.7 | **663.4** | 632.9 | 586.7 | 663.4 | 431.2 |
| `x6_h300_tough` | x6 | 300 | tough | reset | 170 | 972.0 | 972.0 | **975.2** | 972.0 | 975.2 | 633.9 |
| `x7_h200_hard` | x7 | 200 | hard | reset | 120 | 131.3 | 131.3 | **145.4** | 128.0 | 145.4 | 94.5 |
| `x7_h300_hard` | x7 | 300 | hard | goal | 170 | 64.9 | 58.5 | **80.4** | 51.1 | 80.4 | 45 |
| `x7_h400_medium` | x7 | 400 | medium | goal | 220 | 265.3 | 287.0 | **294.5** | 291.4 | 294.5 | 191.4 |
| `x7_h500_medium` | x7 | 500 | medium | balanced | 270 | 257.0 | **262.7** | 241.4 | 261.2 | 262.7 | 170.8 |
| `x8_h50_tough` | x8 | 50 | tough | reset | 45 | **67.3** | **67.3** | **67.3** | **67.3** | 67.3 | 43.8 |
| `x8_h100_medium` | x8 | 100 | medium | reset | 70 | **170.7** | **170.7** | 165.7 | **170.7** | 170.7 | 110.9 |
| `x8_h200_hard` | x8 | 200 | hard | balanced | 120 | 61.5 | 62.8 | **76.5** | 62.2 | 76.5 | 49.7 |
| `x8_h400_easy` | x8 | 400 | easy | goal | 220 | 247.1 | 242.6 | **257.6** | 247.6 | 257.6 | 167.4 |
| `y1_h50_medium` | y1 | 50 | medium | reset | 45 | **225.9** | **225.9** | TIMEOUT | **225.9** | 225.9 | 146.8 |
| `y1_h100_easy` | y1 | 100 | easy | reset | 70 | **489.2** | **489.2** | TIMEOUT | **489.2** | 489.2 | 318.0 |
| `y1_h300_easy` | y1 | 300 | easy | balanced | 170 | **281.4** | **281.4** | TIMEOUT | **281.4** | 281.4 | 182.9 |
| `y1_h500_easy` | y1 | 500 | easy | goal | 270 | 1308.6 | TIMEOUT | TIMEOUT | **1360.1** | 1360.1 | 884.1 |
| `y2_h50_hard` | y2 | 50 | hard | reset | 45 | 54.7 | 53.5 | 52.9 | **56.0** | 56.0 | 36.4 |
| `y2_h100_hard` | y2 | 100 | hard | balanced | 70 | 60.1 | **60.3** | 56.6 | 58.5 | 60.3 | 39.2 |
| `y2_h300_tough` | y2 | 300 | tough | balanced | 170 | 261.0 | **270.5** | 253.8 | 265.1 | 270.5 | 175.8 |
| `y2_h500_tough` | y2 | 500 | tough | goal | 270 | **437.2** | 415.7 | 406.5 | 419.1 | 437.2 | 284.2 |
| `y3_h300_easy` | y3 | 300 | easy | reset | 170 | 86.9 | 86.9 | **88.5** | 86.9 | 88.5 | 57.5 |
| `y3_h400_medium` | y3 | 400 | medium | reset | 220 | 45.7 | 45.7 | **49.0** | 45.3 | 49.0 | 31.9 |
| `y4_h200_easy` | y4 | 200 | easy | goal | 120 | 214.0 | **214.1** | TIMEOUT | 207.7 | 214.1 | 139.1 |
| `y4_h400_medium` | y4 | 400 | medium | balanced | 220 | 63.6 | 63.6 | 68.1 | **72.6** | 72.6 | 47.2 |
| `y4_h400_hard` | y4 | 400 | hard | reset | 220 | **121.0** | **121.0** | 114.3 | 117.6 | 121.0 | 78.7 |
| `y5_h50_hard` | y5 | 50 | hard | reset | 45 | 40.2 | 40.2 | **47.6** | 43.7 | 47.6 | 31.0 |
| `y5_h100_easy` | y5 | 100 | easy | balanced | 70 | **71.7** | **71.7** | 69.3 | 68.8 | 71.7 | 46.6 |
| `y5_h100_medium` | y5 | 100 | medium | goal | 70 | **83.8** | 68.0 | 71.3 | 80.3 | 83.8 | 54.4 |
| `y5_h200_tough` | y5 | 200 | tough | goal | 120 | 111.5 | 105.4 | **112.3** | 101.8 | 112.3 | 73.0 |
| `y6_h50_tough` | y6 | 50 | tough | reset | 45 | **88.9** | TIMEOUT | TIMEOUT | TIMEOUT | 88.9 | 57.8 |
| `y6_h300_medium` | y6 | 300 | medium | balanced | 170 | **233.9** | TIMEOUT | TIMEOUT | 223.1 | 233.9 | 152.0 |
| `y6_h400_hard` | y6 | 400 | hard | goal | 220 | 140.2 | **150.5** | TIMEOUT | 146.8 | 150.5 | 97.8 |
| `y7_h200_medium` | y7 | 200 | medium | reset | 120 | **733.1** | **733.1** | 726.5 | **733.1** | 733.1 | 476.5 |
| `y7_h200_tough` | y7 | 200 | tough | balanced | 120 | 59.6 | 59.4 | **62.8** | 60.6 | 62.8 | 40.8 |
| `y7_h300_hard` | y7 | 300 | hard | balanced | 170 | **70.1** | 66.7 | 67.3 | 69.3 | 70.1 | 45.5 |
| `y7_h500_easy` | y7 | 500 | easy | goal | 270 | 1158.2 | 1158.8 | 1117.6 | **1159.2** | 1159.2 | 753.5 |
| **problems at or above the baseline** | | | | | | **60 / 60** | **57 / 60** | **52 / 60** | **58 / 60** | | |
