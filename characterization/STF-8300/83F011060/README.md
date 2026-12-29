# SBIG STF-8300, serial number 83F011060

This report describes what was measured on one SBIG STF-8300 (monochrome, cooled CCD, mechanical shutter) with
pyobs-sbig on 13 December 2026: bias and read noise, readout time, gain and linearity, short exposures, the dark
signal and its light leak, and cooling. Notes that apply to every unit of the model (spec sheet, driver, recommended
settings) are in the [model notes](../README.md).

Each statement is marked as **measured** (own data, linked below), **inferred** (a conclusion from the data that was not
checked separately) or **from the spec sheet** or **from the driver** (values the manufacturer or the camera gives). All
numbers are for this unit.

## Summary

- **Gain** is 0.395 to 0.402 e-/ADU from the photon transfer curve, about 8% above the 0.37 of the spec sheet and the
  driver (measured, 1x1 only).
- **Read noise** at 1x1 is 26.8 ADU, about 10.7 e- (bias pairs, measured). The spec sheet says about 9.3 e-.
- **Bias level** is about 1052 ADU at 1x1 (fit, 19.5 °C). A 0 s frame is about 6 to 7 ADU too high to use as bias
  (measured).
- **Linearity** is within about ±1% from 2,000 to 54,000 ADU; the response is 0.3% low at 40,000 ADU and 1.1% low at
  54,000 ADU (measured, light noise limits the scatter to about ±0.5% at low signals).
- **Shortest exposure** is 0.1 s; below that the camera gives the same frame. From 0.11 s to 3 s the effective exposure
  time agrees with the set time within about ±8 ms (measured, limited by the light).
- **Readout** takes 1.32 s for the full frame at 1x1, 0.57 s at 2x2 and 0.37 s at 3x3, plus 0.44 s for the exposure and
  shutter cycle at 0 s (measured).
- **Dark signal** is not a clean dark current: about 3.3 ADU/s (1.3 e-/s) at 19 to 20 °C with the camera covered, and
  about 0.8 ADU/s more when it is uncovered in the room (measured). The earlier values from 10 °C to -10 °C
  (1.5 to 0.5 ADU/s) contain this leak and changed by up to 20% within 15 minutes. They are upper limits.
- **Cooling** reached -10 °C, but stopped at -7.3 °C at full power for a setpoint of -20 °C (22 °C room, first power
  supply, measured). The spec sheet says up to 40 °C below ambient. To do: retest with the new supply.

## Setup

- Linux laptop, USB port type not recorded. Driver libsbigudrv 4.74-LINUX bundled in the pyobs-sbig wheel,
  SBIGCam class 1.33, firmware 2.63 (from the driver). pyobs-sbig 2.2.0 with the added `camera_type` and `camera_info`
  properties, pyobs-core 2.40.0.
- Room temperature about 22 °C at the first bias run, about 19 to 20 °C three hours later (sensor readings with the
  cooler off). The temperature series came first, the dark and history runs one to two hours later, and the flat and
  short runs about three hours after the temperature series.
- Power: two different 12 V supplies. The first had a loose cable and cut the camera's power once; all cooling runs were
  made with it. The second was used from the flat step on. Model of either supply not recorded.
- Unless stated otherwise: 16 bit, binning 1x1, a central 1024 x 1024 window (cutouts of 512 x 512 for the statistics),
  cooler off, shutter closed for dark frames.
- The camera was not covered during most of the dark runs and had no lens or cap in front of it. How it is cooled
  (fan, heat sink) was not recorded.
- Light for the flat and short steps: a layer of tissue over the aperture and the room lighting. The setup was dimmed and rearranged
  several times until the light was steady and even; the first flat run was lost when a door to the outside was opened.
- Camera info as reported by the driver: [meta.json](meta.json).

## Bias and read noise (measured)

Pairs of 0 s dark frames (shutter closed), five pairs per binning at 22.2 °C. The noise is the standard deviation of the
difference of a pair divided by √2, so the fixed pattern drops out. Data: [bias.csv](bias.csv),
[readout.csv](readout.csv) (central 512 x 512 of the full frame).

| Binning | Level of a 0 s frame [ADU] | Noise, std [ADU] | Noise, MAD [ADU] |
|---|---|---|---|
| 1x1 | 1057.7 | 26.8 | 27.3 |
| 2x2 | 1176.4 | 34.1 to 34.9 | 33.6 |
| 3x3 | 1386.0 | 43.1 to 43.4 | 43.0 |

![Bias and read noise](images/bias.png)

- At 1x1 this is about 10.7 e- with the gain of 0.40 e-/ADU. For 2x2 and 3x3 the gain was not measured, so there is no
  number in e- (to do).
- A few pairs at 2x2 and 3x3 show a larger standard deviation (38 and 50 ADU) while the MAD stays at 33.6 and 43.0. I did
  not look at what causes them (a few hot pixels, or one frame with a pattern, not checked). Use the MAD value.
- **A 0 s frame is not a bias frame.** At 0 °C the 0 s frames averaged 1042.5 ADU, and 0.5 s and 1 s dark frames
  1035.2 and 1035.8 ADU, 7 ADU lower. The bias fitted from the photon transfer (1051.7 ADU at 19.5 °C) is 6 ADU below
  the 0 s level at 22.2 °C (1057.7 ADU). So the camera seems to read out a 0 s exposure differently (inferred). The
  `temperature` step used 0 s frames as bias, which makes its dark signal about 0.2 ADU/s too low at 30 s and 0.06 ADU/s
  too low at 120 s.
- The 0 s bias level depends on the sensor temperature: 1048.8, 1045.8 and 1040.8 ADU at 10, 0 and -10 °C, about
  0.4 ADU/°C. The noise stays at 26.0 to 26.4 ADU.

## Readout (measured)

Full frame, shutter closed, 0 s exposure, median of three frames after one discarded frame. Data:
[readout.csv](readout.csv).

| Binning | Frame size | Exposure and shutter cycle | Readout | Total |
|---|---|---|---|---|
| 1x1 | 3352 x 2532 | 0.440 s | 1.318 s | 1.758 s |
| 2x2 | 1676 x 1266 | 0.438 s | 0.573 s | 1.012 s |
| 3x3 | 1117 x 844 | 0.438 s | 0.371 s | 0.808 s |

![Readout time](images/readout.png)

The readout does not scale with the number of pixels (2.3 times longer at 1x1 than at 2x2, for 4 times the pixels). The
cause was not investigated.

## Gain, linearity and full well (measured)

Photon transfer with a layer of tissue over the aperture, sensor at 19.5 °C (cooler off), 1x1. Pairs of light frames at
12 exposure times from 0.2 s to 5.6 s cover about 3% to 83% of full scale. The variance of the difference of each pair
(central 512 x 512 pixels, corrected for the drift of the light between the two frames, at most 0.33%) is fitted against
the signal below 75% of full scale (11 points). The bias comes from the fit of level against exposure time. Data:
[flat.csv](flat.csv), [flat_fit.csv](flat_fit.csv).

| Fit | e-/ADU | Fit error | Read noise from the intercept |
|---|---|---|---|
| Unweighted | 0.4017 | 0.0019 | 14.3 e- (35.5 ADU) |
| Weighted by 1/variance | 0.3946 | 0.0020 | 11.3 e- (28.7 ADU) |

![Photon transfer and linearity](images/flat.png)

- The two fits differ by 0.007 e-/ADU, more than their errors, so the gain is about 0.40 ± 0.01 e-/ADU. It is
  8% above the 0.37 of the spec sheet and the driver. This is one unit at one light level, with one light source.
- The read noise from the weighted fit (28.7 ADU) agrees with the bias pairs (26.8 to 27.3 ADU). The unweighted
  intercept is pulled up by the high signals and is not a read noise measurement.
- **Linearity** against exposure time: within about ±1% everywhere (largest deviation -1.09%), with a scatter of 0.5 to 1% below 5,000 ADU that I put on
  the light (flicker of the lamp, inferred). It is -0.33% at 40,000 ADU and -1.09% at 54,000 ADU, so the curve flattens
  toward the top.
- **Full well was not measured.** The ladder stopped at 83% of full scale. 65535 ADU at 0.40 e-/ADU is 26.2 ke-, close to
  the 25.5 ke- of the spec sheet, so the A/D converter and the full well end at about the same signal (inferred).
- An earlier run of the same step, taken while a door to the outside was open, was removed from the data. The light had
  changed between the probe and the ladder and the ladder saturated.

## Short exposures (measured)

Level against exposure time with the shutter open, binning 1x1, five frames per point. A reference exposure of 1 s is
repeated before and after each point and used to remove changes of the light. Two runs; the second repeats the long
end with more points. Data: [short.csv](short.csv). A fit of an offset to this data flipped sign between the runs because
of the light noise, so it was dropped.

![Short exposures](images/short.png)

- **Exposures of 0.1 s and below all give the same frame**, with an effective exposure time of 0.1016 to 0.1023 s. The
  shortest real exposure is therefore 0.1 s (the spec sheet says 0.09 s).
- From 0.11 s to 3 s the effective exposure time minus the set time is -2.7 to +7.6 ms. In the first run 0.11 s to 1 s
  are within -2.0 to +0.5 ms. The 2 s point differed by +15 ms in the first run and by +4.8 and +1.7 ms in the second;
  the first value was light noise. At 4 s the difference was -21.5 ms while the reference level jumped by 2%.
- The light itself changed by 0.1 to 2% between the references, so the numbers limit a shutter offset to about
  ±8 ms (0.25% at 3 s). Below that I cannot say. Nothing in the data points to an offset.

## Dark signal and the light leak (measured)

**The values in this section are not a dark current.** The spec sheet gives 0.002 e-/s per pixel at -10 °C, and the
signal measured here is about 100 times higher.

Temperature series: after the cooler had settled at each setpoint, a pair of 30 s and a pair of 120 s dark frames,
shutter closed, camera uncovered in the room. Dark signal is the mean level minus the level of 0 s pairs (which are
about 7 ADU too high, see above). Data: [temperature.csv](temperature.csv), [templog.csv](templog.csv).

| Setpoint | Sensor [°C] | Read noise [ADU] | Dark, 30 s [ADU/s] | Dark, 120 s [ADU/s] | Cooler power |
|---|---|---|---|---|---|
| 10 °C | 9.8 | 26.4 | 1.52 | 1.61 | 0.08 to 0.09 |
| 0 °C | 0.2 | 26.4 | 0.83 | 0.87 | 0.30 to 0.35 |
| -10 °C | -10.2 / -9.8 | 26.0 | 0.47 | 0.59 | 0.69 to 0.82 |

![Cooling, dark signal and read noise](images/temperature.png)

The read noise does not depend on the temperature. The fraction of pixels more than 20 MAD above the median in a 30 s or
120 s dark was 0.03% to 0.3%, not analysed further.

**It is not stable.** Later at the same 0 °C reading (two more runs, [dark.csv](dark.csv) and
[history.csv](history.csv)) the dark signal was 2.0 to 2.45 ADU/s instead of 0.83 ADU/s, and it rose by up to 20%
within 15 minutes while the temperature reading and cooler power stayed the same (30 s frames: 1102 ADU early, 1114 ADU
15 minutes later). The history run shows that the frame level does not depend on the exposure before it or on its
position in a run (30 s frames after 1 s, 30 s and 60 s: 1102 to 1104 ADU).

![Frame level against exposure time](images/dark.png)

![Frame level over time](images/history.png)

**Light leak test** ([leak.csv](leak.csv)): three 60 s dark frames each, at 19 to 20 °C with the cooler off, the
camera first covered completely and then uncovered, minus the median level of 1 s dark frames.

| Condition | Sensor [°C] | Dark rate, median [ADU/s] |
|---|---|---|
| Covered | 20.0, 20.0, 19.5 | 3.36, 3.34, 3.32 |
| Uncovered | 19.5, 19.0, 18.5 | 4.27, 4.14, 4.01 |

- Room light gets in with the shutter closed: about 0.7 to 0.9 ADU/s (0.3 e-/s), 20 to 25% of the uncovered signal.
  The amount depends on the room lighting, which explains part of the drift and of the difference between runs. It
  does not explain a change from 0.83 to 2.45 ADU/s (inferred).
- Covered, 3.3 ADU/s (1.3 e-/s) remains, stable to 1% between frames. The rate fell by about 6% per °C as the sensor
  cooled by 1 °C over the three uncovered frames, which looks thermal (inferred from three frames).
- The sensor cooled from 19.5 to 18.5 °C in 4 minutes with the cooler off. The room probably cooled; I did not check.
- With the doubling of the dark current every 6 °C assumed (a rule of thumb, not from the spec sheet), the sheet's
  value would be about 0.16 ADU/s at 20 °C, 20 times below the covered rate. I do not know how SBIG measured the
  spec value.

To do: repeat the temperature series with the camera covered, to get the dark current without the leak.

## Cooling (measured)

With the SDK regulator, setpoint moved by 1 °C every 30 s (2 °C/min). Data: [templog.csv](templog.csv), plot in
[temperature.png](images/temperature.png) above.

- The sensor settled 0.16 to 0.27 °C below the setpoint (mean of the last six readings at 10, 0 and -10 °C). The
  temperature readings only take steps of about 0.42 °C, so this offset is half a reading step and cannot be told
  apart from the quantization (inferred). The spec sheet gives a regulation of ±0.1 °C.
- At a setpoint of -20 °C the cooler went to full power (1.00) and the sensor stopped at -7.3 °C. The script stopped the
  series after 120 s at full power. That is about 29 °C below the room (22 °C), against up to 40 °C from the spec
  sheet. This run used the first power supply, whose cable was loose later. Whether the supply limits the cooling is
  not known (to do: retest with the new supply).
- At -10 °C the cooler power rose from 0.69 (30 s pair) to 0.82 (120 s pair), so -10 °C was already close to the limit
  with that supply.
- Cooler power at a setpoint of 0 °C was 0.30 to 0.35 in the temperature series and 0.21 to 0.27 in the history run
  about two hours later, so the heat load changed with the room (inferred).

## Not done and open questions

To do:

- **Covered temperature series** with the camera covered and the new power supply: gives the dark current without the
  leak and shows whether the cooling limit was the supply. Skipped for now.
- **Gain at 2x2 and 3x3.** This needs a dimmer light, because with the minimum exposure of 0.1 s, the binned frames
  saturate at much shorter times (the ladder would have too few points).
- **Full well**: expose until the signal saturates, with a ladder up to 100% of full scale.
- **`pixels` step**: noisy and hot pixels from a stack of dark frames (not run on this unit).
- **`cooling` step**: step response and stability of the regulator (not implemented).

Open questions:

- Why is the measured dark signal about 100 times the spec sheet value at -10 °C, and why did it change by a factor of
  2 between the temperature series and the later runs at the same temperature reading?
- Why does a 0 s frame sit about 7 ADU above a 0.5 s frame?
- Why does the readout take 1.32 s at 1x1 but only 0.57 s at 2x2?
- Why is the gain 0.40 e-/ADU and the read noise about 10.7 e-, against 0.37 e-/ADU and 9.3 e- on the spec sheet?
- Do the driver's frame size (3352 x 2532) and the spec sheet's (3326 x 2504) differ by reference pixels?

## Data files

All in this folder. The `.jsonl` files are the raw records written by `tools/characterize.py` (except `leak.jsonl`); the
`.csv` files with the same name hold the same data as tables, with a `utc` column added.

| File | Content |
|---|---|
| [bias.csv](bias.csv) | bias level and noise of 0 s frames per binning |
| [readout.csv](readout.csv) | exposure, readout and total time per frame, noise per binning |
| [temperature.csv](temperature.csv) | dark signal, read noise and hot pixels per setpoint |
| [templog.csv](templog.csv) | sensor temperature and cooler power of all cooling runs, including the stopped one |
| [dark.csv](dark.csv) | frame level of dark pairs from 0 s to 240 s at a 0 °C setpoint |
| [history.csv](history.csv) | single dark frames in a fixed order at a 0 °C setpoint |
| [flat.csv](flat.csv), [flat_fit.csv](flat_fit.csv) | photon transfer: signal and variance per exposure, and the fits |
| [short.csv](short.csv) | level and effective exposure time against set exposure time, two runs |
| [leak.csv](leak.csv) | covered and uncovered 60 s dark frames (ad-hoc script, not `tools/characterize.py`) |
| [meta.json](meta.json) | camera info as reported by the driver |
