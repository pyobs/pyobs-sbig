# SBIG STL-6303, serial number 050800532

This report describes what was measured on one SBIG STL-6303 (monochrome, cooled CCD, mechanical shutter) with
pyobs-sbig on 28 December 2026: bias and read noise, readout time, dark signal, stability and cooling. It is the main
camera of the 50 cm telescope in Göttingen (`kb03`, module `sbig6303e`). Notes that apply to every unit of the model
(spec sheet, driver, recommended settings) are in the [model notes](../README.md).

Each statement is marked as **measured** (own data, linked below), **inferred** (a conclusion from the data that was not
checked separately) or **from the spec sheet** or **from the driver**. All numbers are for this unit.

**The gain was not measured.** All values in electrons use the gain of the spec sheet (1.4 e-/ADU at 1x1, 2.3 e-/ADU
binned).

## Summary

- **Read noise** is 9.1 ADU at 1x1, about 12.8 e- (measured). The spec sheet says 13.5 e-.
- **Bias level** is 1040.5 ADU at 1x1 and 7 °C. A 0 s frame can be used as bias (measured).
- **Readout** takes 16.9 s for the full frame at 1x1, plus 2.7 s for the exposure and shutter cycle at 0 s (measured).
  The spec sheet says about 15 s.
- **Dark signal** at 0 °C is 0.42 e-/s averaged over all pixels and 0.15 e-/s for the median pixel (measured). The spec
  sheet says 0.3 e-/s.
- **Hot pixels:** about 2% of the pixels form a separate group with about 8 e-/s at 0 °C (measured).
- **Stable:** 60 s dark frames agree within 0.5 ADU over 45 minutes. No sign of a light leak (measured).
- **Cooling** to -20 °C needs about 54% power at about 7 °C ambient. The sensor goes 4 to 5 °C below each new setpoint
  before it settles (measured).
- **Bad columns** at x = 3, 567 and 1212. Each starts at a very hot pixel and runs up to the edge of the frame (measured).
- **Bad pixel masks** exist for all binnings, but only from darks. They contain 1.0%, 2.0% and 4.4% of the pixels at
  1x1, 2x2 and 3x3 (measured).

## Setup

- Camera in place at the telescope, dome dark, shutter closed for all frames, no cap. The `sbig6303e` module was off.
- Host iag50cam, USB 1.1 speed (12 Mbit/s), libsbigudrv 4.74-LINUX, SBIGCam class 1.33, firmware 2.20. pyobs-sbig
  `develop` after 2.2.0 in a separate environment.
- Sensor at 7.1 to 7.5 °C with the cooler off.
- The ZWO ASI071MC Pro on the same computer was measured at the same time. It is on another USB bus. The readout step
  was finished before.
- Unless stated otherwise: 16 bit, binning 1x1, a central 1024 x 1024 window.
- Pixel positions are unbinned and in the orientation of the driver. The module flips the frames in y (`flip: True`).
- Camera info as reported by the driver: [meta.json](meta.json). Most of it describes the guide chip (see the
  [model notes](../README.md#software-notes)).

## Bias and read noise (measured)

Five pairs of dark frames per binning at 0 s and at 1 s, sensor at 7 °C. The noise is the standard deviation of the
difference of a pair divided by √2. Data: [bias.csv](bias.csv).

| Binning | Level, 0 s [ADU] | Level, 1 s [ADU] | Noise [ADU] | Noise with the spec gain [e-] |
|---|---|---|---|---|
| 1x1 | 1040.5 to 1041.6 | 1040.4 to 1041.3 | 9.1 to 9.2 | 12.8 |
| 2x2 | 686.6 to 686.7 | 687.8 to 688.0 | 7.3 to 7.5 | 16.9 |
| 3x3 | 697.2 to 697.6 | 700.6 to 701.3 | 8.3 to 8.5 | 19.3 |

![Bias and read noise](images/bias.png)

- **A 0 s frame can be used as bias.** At 0 °C it is 0.3 to 0.5 ADU above the dark frames of 0.5 to 2 s. On the
  [STF-8300](../../STF-8300/83F011060/README.md#bias-and-read-noise-measured) the difference was 7 ADU. The small rise
  from 0 s to 1 s at 2x2 and 3x3 is probably dark signal (inferred).
- In each series the level at 1x1 falls by about 1 ADU over the first 90 s.
- The bias level rises when the sensor gets colder: 1035.1, 1037.7 and 1044.0 ADU at 0, -10 and -20 °C. The 1040.5 ADU
  at 7 °C do not fit this trend. The noise is 8.6, 8.4 and 8.3 ADU at these temperatures.
- The `DET-RON` of 13.5 e- configured at the time fits 1x1. Binned frames have more noise in electrons.

## Readout (measured)

Full frame, shutter closed, 0 s exposure, median of three frames after one discarded frame. Data:
[readout.csv](readout.csv).

| Binning | Frame size | Exposure and shutter cycle | Readout | Total |
|---|---|---|---|---|
| 1x1 | 3072 x 2048 | 2.66 s | 16.92 s | 19.58 s |
| 2x2 | 1536 x 1024 | 2.66 s | 5.53 s | 8.19 s |
| 3x3 | 1024 x 682 | 2.66 s | 2.60 s | 5.26 s |

![Readout time](images/readout.png)

At 1x1 this is 372,000 pixels/s. The spec sheet says about 425,000 pixels/s.

## Dark signal (measured)

Pairs of 30 s and 120 s dark frames at three temperatures. The dark signal is the level minus the level of a pair of 0 s
frames at the same temperature. The table has the 120 s values. Data: [temperature.csv](temperature.csv).

| Setpoint | Mean [ADU/s] | Mean [e-/s] | Median pixel [ADU/s] | Median pixel [e-/s] |
|---|---|---|---|---|
| 0 °C | 0.302 | 0.42 | 0.108 | 0.15 |
| -10 °C | 0.113 | 0.16 | 0.038 | 0.05 |
| -20 °C | 0.046 | 0.065 | 0.017 | 0.02 |

![Cooling, dark signal and read noise](images/temperature.png)

- The spec sheet value of 0.3 e-/s at 0 °C lies between the median and the mean.
- The median comes in steps of 0.5 ADU, which is 0.006 e-/s in 120 s. The median at -20 °C is only 2 ADU above the bias.
- **Exposure ladder** at 0 °C from 0 s to 240 s ([dark.csv](dark.csv)): the mean signal is 0.29 to 0.31 ADU/s from 30 s
  to 240 s, so it grows evenly with the exposure time. Below 5 s the signal is smaller than the offset of the 0 s
  frames.
- **History** at 0 °C ([history.csv](history.csv)): the 60 s frames stay between 1053.5 and 1053.9 ADU and the 30 s
  frames between 1044.2 and 1044.9 ADU, no matter what was exposed before.

![Frame level against exposure time](images/dark.png)

![Frame level over time](images/history.png)

- **No sign of a light leak.** The signal at 0 °C was the same in runs one hour apart, and the STF-8300 with its leak
  changed by up to 20% within 15 minutes. A leak that is perfectly constant would not show up this way. A covered run
  was not made.

## Hot pixels and bad columns (measured)

In the central 512 x 512 pixels:

- **About 2% of the pixels form a separate hot group.** The pixels more than 168 ADU above the median in the 120 s dark
  at 0 °C (2.4%) have a median excess of 659 ADU there, 243 ADU at -10 °C and 77 ADU at -20 °C. That is 5.5, 2.0 and 0.6
  ADU/s. It halves every 6.5 °C, as expected for dark current.
- They are the reason why the mean dark signal is almost three times the median, and why the noise of the 120 s and 240
  s frames is high (21 and 45 ADU as standard deviation, 9.4 ADU as MAD).
- The column `hot_frac` in [temperature.csv](temperature.csv) counts pixels above a fixed 168 ADU. It hardly changes
  between 0 and -10 °C at 120 s (2.4% and 2.1%), because most of the group is above the limit at both temperatures.

**Bad columns.** The median of ten full 1 s dark frames at 1x1 and -10 °C shows three columns that start at a very hot
pixel and are raised from there up to the edge of the frame (y = 2047):

| x | Hot pixel at y | Level of the hot pixel in 1 s | Column above it |
|---|---|---|---|
| 3 | 1683 | 14,100 ADU | +50 ADU |
| 567 | 1428 | 25,200 ADU | +114 ADU |
| 1212 | 522 | 25,300 ADU | +82 ADU |

- The columns are hardly brighter after 300 s (less than 5 ADU more than their neighbors). So the signal does not depend
  on the exposure time and is probably picked up during the readout, when rows are shifted through the hot pixel
  (inferred). A bias or dark frame should remove it.
- In 300 s the hot pixels are saturated and fill some pixels below them in the same column.
- The masks from 2020 in `pyobs-iag50/bpm` do not contain these columns.

## Bad pixel masks (measured)

Made from ten dark frames of 1 s and ten of 300 s per binning at -10 °C. Data: [pixels.csv](pixels.csv),
[mask.csv](mask.csv). The masks are flipped in y, like the frames of the module (`flip: True`).

| Binning | Mask | Bad pixels | Hot | Noisy | Offset | Column |
|---|---|---|---|---|---|---|
| 1x1 | [bpm_bin1.fits.fz](masks/bpm_bin1.fits.fz) | 0.99% | 25,867 | 53,564 | 3,316 | 2,560 |
| 2x2 | [bpm_bin2.fits.fz](masks/bpm_bin2.fits.fz) | 1.98% | 23,398 | 19,510 | 1,823 | 1,280 |
| 3x3 | [bpm_bin3.fits.fz](masks/bpm_bin3.fits.fz) | 4.41% | 28,237 | 11,522 | 984 | 1,240 |

A pixel can meet more than one criterion.

- **The limit for hot pixels** is 100 times the noise of one frame, 640 to 850 ADU in 300 s. Most pixels of the hot group
  are below it and stay usable. They need a dark frame at the same temperature and are noisier: the noisiest 1% of the
  remaining pixels have at least 18 to 21 ADU in 300 s, the median pixel 7 to 9 ADU.
- With a limit of 20 times the noise the masks would contain 2.75%, 10.24% and 21.45%, because one warm pixel spoils a
  whole binned pixel.
- **Comparison with 2020:** the new masks contain 354 of the 364 bad pixels at 1x1, all 99 at 2x2 and 98 of 99 at 3x3.
  This also confirms the orientation.
- Pixels with a wrong response to light are not in the masks. That needs a light source.

## Cooling (measured)

Setpoint moved by 1 °C every 30 s (2 °C/min), ambient about 7 °C (sensor with the cooler off). Data:
[templog.csv](templog.csv), plot in [temperature.png](images/temperature.png) above.

| Setpoint | Lowest temperature | Time to settle after the ramp | Settled at | Cooler power |
|---|---|---|---|---|
| 0 °C | -4.0 °C | 2.5 to 3 min | -0.2 °C | 0.11 to 0.14 |
| -10 °C | -15.2 °C | 3.3 min | -10.1 °C | 0.28 to 0.32 |
| -20 °C | -24.0 °C | 2.6 min | -20.4 °C | 0.52 to 0.54 |

- **The sensor overshoots by 4 to 5 °C** and is already below the setpoint during the ramp. A frame taken as soon as the
  setpoint is reached has the wrong temperature. I did not check how the cooling ramp of the pyobs module behaves.
- The temperature reading comes in steps of about 0.4 °C.
- -20 °C is 27 °C below ambient. The limit was not tested. The spec sheet says about 32 °C with air cooling, so -20 °C
  will not be reached in summer (inferred).

## Not done and open questions

To do:

- **Gain, linearity, full well** (`flat` step) at 1x1 and 2x2, and **shutter timing** (`short` step). They need a steady
  light source at the telescope. At 2x2 the fit limit of the script (75% of 65535 ADU) is about 113,000 e-, above the
  full well of the spec sheet, so it has to be lowered first.
- **Bad pixel masks:** add the pixels with a wrong response to light (`pixels --light`, needs the light source too).
- **Cooling limit.**

Open questions:

- In the 1 s frames at 2x2 and 7 °C, only some pixels of the column x = 1212 were raised below y = 1035. At 1x1 and
  -10 °C the whole column is. Why?
- Why is the bias level at 7 °C higher than at 0 °C, when it rises towards lower temperatures below that?

## Data files

All in this folder. The `.jsonl` files are the raw records written by `tools/characterize.py`; the `.csv` files with the
same name hold the same data as tables, with a `utc` column added.

| File | Content |
|---|---|
| [bias.csv](bias.csv) | bias level and noise of 0 s and 1 s frames per binning |
| [readout.csv](readout.csv) | exposure, readout and total time per frame, noise per binning |
| [temperature.csv](temperature.csv) | dark signal, read noise and hot pixels per setpoint |
| [templog.csv](templog.csv) | sensor temperature and cooler power of all cooling runs |
| [dark.csv](dark.csv) | frame level of dark pairs from 0 s to 240 s at a 0 °C setpoint |
| [history.csv](history.csv) | single dark frames in a fixed order at a 0 °C setpoint |
| [pixels.csv](pixels.csv) | level and noise of the dark stacks for the masks |
| [mask.csv](mask.csv) | number of bad pixels per binning and criterion |
| [masks/](masks) | bad pixel masks (1 = bad) |
| [meta.json](meta.json) | camera info as reported by the driver |
