# SBIG STL-6303

Notes on the SBIG STL-6303 (STL-6303E on the spec sheet: monochrome, cooled full frame CCD with a mechanical shutter and
an internal filter wheel) that apply to every unit of this model when driven by pyobs-sbig: spec sheet values, driver
behaviour and recommended settings. The recommendations are based on the measurements of one unit so far. The
measurements are per unit:

| Serial number | Measured | Report |
|---|---|---|
| 050800532 | December 2026 | [050800532/README.md](050800532/README.md) |

## Camera properties

Values from the SBIG spec sheet for the STL-6303E (`STL6303_specs_7.12.11.pdf`, not kept in the repository) and, where
marked, as reported by the driver (full list in [meta.json](050800532/meta.json)):

| Property | Value |
|---|---|
| Sensor | Kodak KAF-6303E/LE, 3072 x 2048 pixels of 9 µm, 27.7 x 18.5 mm (spec sheet), 16 bit (driver) |
| Full well | 100,000 e- (spec sheet) |
| Gain | 1.4 e-/ADU unbinned, 2.3 e-/ADU binned (spec sheet) |
| Read noise | 13.5 e- (spec sheet) |
| Dark current | 0.3 e-/pixel/s at 0 °C (spec sheet) |
| Antiblooming | none as standard (spec sheet), driver reports "without ABG" |
| Peak QE | 68% (spec sheet) |
| Shutter | mechanical (spec sheet) |
| Filter wheel | internal, 5 positions (spec sheet) |
| Cooling | about 32 °C below ambient with air, 40 °C with water, regulation ±0.1 °C (spec sheet) |
| Download | about 15 s for the full frame (spec sheet) |
| Power, interface | 10 to 18 V DC, 12 V nominal, USB 1.1 (spec sheet) |
| Firmware, driver | firmware 2.20, libsbigudrv 4.74-LINUX, SBIGCam class 1.33 (driver) |

At 1.4 e-/ADU the A/D converter ends at about 92,000 e-, below the full well of 100,000 e-. At 2.3 e-/ADU it would end
at about 150,000 e-. The measurement agrees: 1x1 frames are limited by the converter, and binned frames
saturate from about 48,000 ADU above the bias on.

## Recommended use

These follow from the [unit report](050800532/README.md):

- **The measured gain is 4% higher than the spec sheet:** 1.46 e-/ADU at 1x1, 2.39 at 2x2 and 2.37 at 3x3. Up to
  pyobs-sbig 2.3.0 the module writes the values of the spec sheet (1.4 and 2.3).
- **Keep binned frames below about 46,000 ADU above the bias.** Above that they saturate without reaching 65535 ADU (see
  [gain and linearity](050800532/README.md#gain-and-linearity-measured)).
- **Wait 7 to 8 minutes between bright frames and bias or dark frames** (at -10 °C). Until then they still contain some
  of the light. Extra readouts do not help (see [afterglow](050800532/README.md#afterglow-measured)).
- **Exposures shorter than 0.12 s are not possible.** The camera takes 0.12 s instead, without an error.
- **Set the read noise per binning.** With the measured gains it is 13.3 e- at 1x1, 17.7 e- at 2x2 and 19.9 e- at 3x3,
  so one value of `DET-RON` for all binnings is too low for binned frames. The module writes it per binning since
  pyobs-sbig 2.3.0 (there still 12.8, 16.9 and 19.3 e-, from the gain of the spec sheet), so leave it out of
  `fits_headers`, which would replace it.
- **Cool as far as the season allows, and match the darks.** The dark signal drops by a factor of 6.5 between 0 and
  -20 °C. The cooler reached 38 °C below ambient at full power, so stay within about 34 °C.
- **Wait after cooling.** The sensor goes 4 to 5 °C below a new setpoint and needs about 3 minutes to come back (see
  [cooling](050800532/README.md#cooling-measured)).
- **Plan for a slow readout.** A full frame costs 19.6 s at 1x1, 8.2 s at 2x2 and 5.3 s at 3x3 on top of the exposure
  time.

## Software notes

- `SBIGCam.camera_info` describes the **guide chip** of this camera, not the main sensor: 657 x 495 pixels of 7.4 µm,
  "Frame Transfer CCD", 0.46 e-/ADU. Do not use its gain. The size of the main sensor comes from `full_frame`.
- `camera_info` reports an ambient temperature of 25.00 °C while the sensor was at 7 °C with the cooler off. The value
  looks like a fixed number and not a measurement (inferred).
- After pyobs-sbig 2.3.0, `Sbig6303eCamera` writes the gain and read noise measured on 050800532 as `DET-GAIN` and
  `DET-RON`, per binning. For another unit, set both in `fits_headers`, which replaces them for all binnings.
- `tools/characterize.py temperature` starts at 10 °C by default. If the sensor is colder than that with the cooler
  off, the step waits forever. Give the temperatures with `--temperatures`.

## Open problems

See the [unit report](050800532/README.md#not-done-and-open-questions). In short: the straight line
fit of the script, and two questions about a bad column and the bias level.
