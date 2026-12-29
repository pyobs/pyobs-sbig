# SBIG STL-6303, serial number 050800532

This report describes what was measured on one SBIG STL-6303 (monochrome, cooled CCD, mechanical shutter) with
pyobs-sbig on 28 and 29 December 2026: bias and read noise, gain, linearity, shutter timing, readout time, dark signal,
stability and cooling. It is the main camera of the 50 cm telescope in Göttingen (`kb03`, module `sbig6303e`). Notes that
apply to every unit of the model (spec sheet, driver, recommended settings) are in the [model notes](../README.md).

Each statement is marked as **measured** (own data, linked below), **inferred** (a conclusion from the data that was not
checked separately) or **from the spec sheet** or **from the driver**. All numbers are for this unit.

**Values in electrons.** The gain was measured on the second day. The dark signal in e-/s in this report still uses the
gain of the spec sheet (1.4 e-/ADU at 1x1). With the measured gain it is 4% higher.

## Summary

- **Gain** is 1.46 e-/ADU at 1x1, 2.39 at 2x2 and 2.37 at 3x3 (measured). The spec sheet says 1.4 and 2.3.
- **Read noise** is 9.1 ADU at 1x1, about 13.3 e- (measured). The spec sheet says 13.5 e-. Binned it is 17.7 e- (2x2) and
  19.9 e- (3x3).
- **Usable range:** 1x1 frames are linear up to the end of the A/D converter. Binned frames saturate from about 48,000
  ADU above the bias on, long before 65535 ADU (measured).
- **Shutter:** the shortest exposure is 0.12 s. Shorter requests give the same 0.12 s, longer ones are right within 1 ms
  (measured).
- **Bias level** is 1040.5 ADU at 1x1 and 7 °C. A 0 s frame can be used as bias (measured).
- **Readout** takes 16.9 s for the full frame at 1x1, plus 2.7 s for the exposure and shutter cycle at 0 s (measured).
  The spec sheet says about 15 s.
- **Dark signal** at 0 °C is 0.42 e-/s averaged over all pixels and 0.15 e-/s for the median pixel (measured). The spec
  sheet says 0.3 e-/s.
- **Hot pixels:** about 2% of the pixels form a separate group with about 8 e-/s at 0 °C (measured).
- **Stable:** 60 s dark frames agree within 0.5 ADU over 45 minutes. No sign of a light leak (measured).
- **Cooling** to -20 °C needs about 54% power at about 7 °C ambient. The sensor goes 4 to 5 °C below each new setpoint
  before it settles (measured).
- **Cooling limit** is about -32 °C at about 6 °C ambient, at full power. That is 38 °C below ambient (measured).
- **Afterglow:** bright frames leave a signal in the dark frames after them. At -10 °C it needs about 5 minutes to fall
  below the read noise and 7.5 minutes to fall to 1 ADU. It fades with time, readouts do not remove it (measured).
- **Bad columns** at x = 3, 567 and 1212. Each starts at a very hot pixel and runs up to the edge of the frame (measured).
- **Bad pixel masks** exist for all binnings. They contain 1.0%, 2.0% and 4.5% of the pixels at 1x1, 2x2 and 3x3
  (measured).

## Setup

- Camera in place at the telescope, no cap. Dark steps on 28 December: dome dark, shutter closed for all frames.
- Light steps on 29 December: lights on in the closed dome, mirror covers open, telescope parked. In a test frame most of
  the image was within 10% of the median.
- The `sbig6303e` module was off.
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

## Gain and linearity (measured)

Pairs of light frames, central part of the window, sensor at 6.6 °C, plus pairs near full scale at 1 to 2 °C. The light
changed by 0.35% at most during the 20 minutes of the shutter series. Data: [flat.csv](flat.csv),
[fullwell.csv](fullwell.csv).

| Binning | Gain [e-/ADU] | Gain at 30,000 ADU | Read noise [e-] | Highest usable signal above bias |
|---|---|---|---|---|
| 1x1 | 1.46 ± 0.01 | 1.51 | 13.3 | about 64,000 ADU, 94,000 e- (A/D converter) |
| 2x2 | 2.39 ± 0.02 | 2.53 | 17.7 | about 46,000 ADU, 110,000 e- |
| 3x3 | 2.37 ± 0.03 | 2.52 | 19.9 | about 46,000 ADU, 109,000 e- |

![Photon transfer curve](images/flat.png)

- **The gain is the limit for low signal.** The noise grows more slowly than expected for brighter pixels, so the apparent
  gain rises with the signal. This is typical when charge spreads to neighboring pixels in bright light (inferred). The
  variance was fitted with a term in the signal and one in its square, with the read noise and the bias from the dark
  frames. A bias wrong by 10 ADU changes the gain by less than 0.5%.
- **Do not use [flat_fit.csv](flat_fit.csv)** and the line in the plot. The script fits a straight line
  through the curve, so its gains are 3% to 11% too high and its read noise is wrong.
- **Linearity at 1x1:** from 9,000 to 62,000 ADU the count rate stays within 0.7% (peak to peak).
- **Saturation when binned:** at 2x2 and 3x3 the noise falls below the expected value from about 48,000 ADU on, while the
  level still follows the exposure time within 2% to 3%. So these frames look fine, but their bright pixels are no
  longer reliable. The spec sheet gives 100,000 e- as full well.
- **Dark frames right after the flats** are too high: 752 instead of 687 ADU at 2x2 and 835 instead of 698 ADU at 3x3 (1 s
  exposures, sensor at 6.6 °C). See the next section.

## Afterglow (measured)

Five bright frames at 3x3, then 10 s dark frames every 15 s. The table gives the median of the dark frame minus the median of
five dark frames from before the light. The time runs from the last bright frame to the end of the dark frame. Data:
[afterglow.csv](afterglow.csv).

| Time | -10 °C, flats of 30,000 ADU | -10 °C, overexposed 3 times | 7 °C, overexposed 3 times |
|---|---|---|---|
| 15 s | 146 ADU | 261 ADU | 579 ADU |
| 45 s | 92 ADU | 153 ADU | 144 ADU |
| 75 s | 62 ADU | 99 ADU | 48 ADU |
| 150 s | 25 ADU | 38 ADU | 17 ADU |
| 225 s | 10 ADU | 16 ADU | 17 ADU |
| 300 s | 4 ADU | 7 ADU | 18 ADU |
| 450 s | 1 ADU | 1 ADU | |
| 750 s | | 0 ADU | |

![Afterglow](images/afterglow.png)

- **It fades with time, not with readouts.** In a separate test at -10 °C, one dark frame was taken 150 s after flats of
  31,000 ADU. Without any readout in between it had 29 and 26 ADU, after 8 readouts 26 ADU and after 28 readouts 26 ADU.
  So extra bias frames do not help. Data: [afterglow_test.csv](afterglow_test.csv).
- **A warm sensor recovers faster.** In the first minute the signal drops to 1/e in 23 s at 7 °C and in 60 to 70 s at
  -10 °C. This fits charge that is trapped in the sensor and released slowly (inferred).
- **The 17 to 18 ADU left at 7 °C** are probably not afterglow. The sensor warmed from 5 to 7 °C between the reference
  frames and the end of the run, and the level rises with it (inferred).
- **Wait 7 to 8 minutes** at -10 °C between bright frames and bias or dark frames. Colder sensors probably need longer
  (inferred).
- A bright star should leave the same signal on its pixels (inferred, not tested).

## Shutter timing (measured)

Five frames per exposure time at 1x1, with 1 s reference frames in between to remove changes of the light. Data:
[short.csv](short.csv).

- **Requests from 0 to 0.12 s all give 0.121 s.** From 0.13 to 2 s the real exposure time is right within 1 ms.
- The level repeats within 0.6% for the shortest exposures and within 0.1% from 0.4 s on.

![Shutter timing](images/short.png)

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

Made from ten dark frames of 1 s, ten of 300 s and ten light frames at each of two levels per binning, all at -10 °C. The
light levels are about 9,000 and 31,000 ADU above the bias (12,000 and 31,000 at 3x3). Data: [pixels.csv](pixels.csv),
[mask.csv](mask.csv). The masks are flipped in y, like the frames of the module (`flip: True`).

| Binning | Mask | Bad pixels | Hot | Noisy | Offset | Column | Response |
|---|---|---|---|---|---|---|---|
| 1x1 | [bpm_bin1.fits.fz](masks/bpm_bin1.fits.fz) | 1.00% | 25,867 | 53,564 | 3,316 | 2,560 | 274 |
| 2x2 | [bpm_bin2.fits.fz](masks/bpm_bin2.fits.fz) | 1.98% | 23,398 | 19,510 | 1,823 | 1,280 | 80 |
| 3x3 | [bpm_bin3.fits.fz](masks/bpm_bin3.fits.fz) | 4.47% | 28,237 | 11,522 | 984 | 1,240 | 713 |

A pixel can meet more than one criterion.

- **The limit for hot pixels** is 100 times the noise of one frame, 640 to 850 ADU in 300 s. Most pixels of the hot group
  are below it and stay usable. They need a dark frame at the same temperature and are noisier: the noisiest 1% of the
  remaining pixels have at least 18 to 21 ADU in 300 s, the median pixel 7 to 9 ADU.
- With a limit of 20 times the noise the masks would contain 2.75%, 10.24% and 21.45%, because one warm pixel spoils a
  whole binned pixel.
- **Comparison with 2020:** the new masks contain 354 of the 364 bad pixels at 1x1, all 99 at 2x2 and 98 of 99 at 3x3.
  This also confirms the orientation.
- **Response:** pixels whose response to light differs by more than 20% from their surroundings. There are hardly any on
  their own. Almost all of them belong to two dark spots at the edge of the frame and, at 3x3, to the column x = 0, which
  collects only 68% of the light.
- **The dark spots** are at x = 570 to 592, y = 2007 to 2019 and at x = 2525 to 2536, y = 2031 to 2037. The first one takes
  up to 30% of the light. They have sharp edges, so it is probably dirt close to the sensor (inferred). If the camera is
  cleaned, the masks have to be made again.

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

On 29 December the setpoint was lowered further to find the limit, ambient about 6 °C. Dark signal from 30 s frames at
1x1, data in [temperature.csv](temperature.csv):

| Setpoint | Sensor | Cooler power | Mean dark signal [ADU/s] | Read noise [ADU] |
|---|---|---|---|---|
| -24 °C | -23.6 °C | 0.57 | 0.044 | 8.3 |
| -28 °C | -27.8 °C | 0.76 | 0.034 | 8.4 |
| -32 °C | -31.7 °C | 0.95 to 0.99 | 0.015 | 8.3 |
| -36 °C | not reached, -31.7 °C | 1.00 | | |

- **The limit is about 38 °C below ambient.** The spec sheet says about 32 °C with air cooling.
- **At the limit there is nothing left to regulate with.** -28 °C, 34 °C below ambient, is the lowest setpoint of this
  test with some reserve.
- **Over the year:** -10 °C works up to about 24 °C ambient and -20 °C up to about 14 °C with the same reserve (inferred
  from this one night, not tested in summer).
- These dark signals are less than 1.5 ADU in 30 s, so a small change of the bias level matters. Treat them as rough.

## Not done and open questions

To do:

- **Fit in the script:** allow for the curvature and use the measured read noise.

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
| [flat.csv](flat.csv) | signal and variance of pairs of light frames per exposure time and binning |
| [flat_fit.csv](flat_fit.csv) | automatic straight line fits, not to be used (see above) |
| [fullwell.csv](fullwell.csv) | the same as flat.csv near full scale, taken with a separate small script |
| [afterglow.csv](afterglow.csv) | level of dark frames before and after bright frames, taken with a separate small script |
| [afterglow_test.csv](afterglow_test.csv) | dark level 150 s after flats, with and without readouts in between |
| [short.csv](short.csv) | level per exposure time for the shutter timing |
| [pixels.csv](pixels.csv) | level and noise of the dark and light stacks for the masks |
| [mask.csv](mask.csv) | number of bad pixels per binning and criterion |
| [masks/](masks) | bad pixel masks (1 = bad) |
| [meta.json](meta.json) | camera info as reported by the driver |
