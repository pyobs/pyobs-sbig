# SBIG STF-8300

Notes on the SBIG STF-8300 (monochrome, cooled CCD with a mechanical shutter) that apply to every unit of this model when
driven by pyobs-sbig: spec sheet values, driver behaviour and recommended settings. The recommendations are based on the
measurements of one unit so far. The measurements are per unit:

| Serial number | Measured | Report |
|---|---|---|
| 83F011060 | December 2026 | [83F011060/README.md](83F011060/README.md) |

## Camera properties

Values from the SBIG spec sheet for the STF-8300 (`AAS_STF.pdf`, not kept in the repository) and, where marked, as
reported by the driver (full list in [meta.json](83F011060/meta.json)):

| Property | Value |
|---|---|
| Sensor | Kodak KAF-8300, 3326 x 2504 pixels of 5.4 µm (spec sheet), 16 bit |
| Frame size in the driver | 3352 x 2532 pixels (driver; 26 columns and 28 rows more than the spec sheet, probably reference pixels, not checked) |
| Full well | about 25,500 e- (spec sheet) |
| Gain | 0.37 e-/ADU (spec sheet and driver) |
| Read noise | about 9.3 e- (spec sheet) |
| Dark current | 0.002 e-/pixel/s at -10 °C (spec sheet) |
| Antiblooming | 1000x (spec sheet), driver reports "with ABG" |
| Shutter | mechanical, even illumination (spec sheet); the driver reports "Electronic Shutter: No" |
| Exposure | 0.09 to 3600 s (spec sheet) |
| Binning | up to 15 x 15 (spec sheet); pyobs-sbig offers 1x1, 2x2 and 3x3 |
| Cooling | up to 40 °C below ambient, regulation ±0.1 °C (spec sheet) |
| Power, interface | 12 V DC, 3 A max, USB 2.0 (spec sheet) |
| Firmware, driver | firmware 2.63, libsbigudrv 4.74-LINUX, SBIGCam class 1.33 (driver) |

## Recommended use

These follow from the [unit report](83F011060/README.md); each has the section it comes from.

- **Gain** is about 0.40 e-/ADU, 8% above the 0.37 of the spec sheet and the driver (measured, one unit). Use the
  measured value for noise estimates.
- **Never use a 0 s frame as bias.** It sits about 7 ADU above the true bias level. Use a dark frame of 1 s or more
  (see [bias](83F011060/README.md#bias-and-read-noise-measured)).
- **Shortest exposure is 0.1 s.** Anything below gives the same 0.1 s frame. From 0.11 s up to 3 s the effective
  exposure time agrees with the set time within about ±8 ms (see
  [short exposures](83F011060/README.md#short-exposures-measured)).
- **Keep the signal below about 50,000 ADU** if linearity matters: the response is 0.3% low at 40,000 ADU and 1.1% low
  at 54,000 ADU (see [linearity](83F011060/README.md#gain-linearity-and-full-well-measured)).
- **Cover the camera for dark frames.** Room light leaks in with the shutter closed, about 0.8 ADU/s on top of 3.3 ADU/s
  at 19 to 20 °C (see [dark signal](83F011060/README.md#dark-signal-and-the-light-leak-measured)). Do not take
  dark current numbers from this unit as final.
- **Take darks in the same session as the science frames,** because the dark signal changed by up to 20% within
  15 minutes at a fixed temperature reading.
- **Cooling:** the sensor reached -10 °C at 70 to 80% cooler power, but stopped at -7.3 °C at full power for a -20 °C
  setpoint (22 °C room, first power supply). Choose a setpoint of -10 °C or warmer until the retest with the new supply
  is done.

## Software notes

**Binding (`pyobs_sbig.sbigudrv`).** `SBIGCam.camera_type` (model string) and `SBIGCam.camera_info` (dict with
"Camera Name", "Serial Number", "Firmware Version" and more) were added for the characterization. The driver call behind
`camera_info` (`GetFormattedCameraInfo`) fails with `Bad Parameter` on this camera after it has written the serial
number; the binding keeps what was collected and raises only if nothing came back.

**USB (measured, one unit).**

- The camera needs write access to its USB device (vendor 0d97). Without it `establish_link()` fails with
  `Device not Open`.
- A loose power cable cut the camera's power during a run. The script then failed with `TX Timeout`, the camera left
  the USB bus and came back after the power was restored. Re-enumeration took up to 30 s and showed `error -110`
  in the kernel log before it worked. A power loss resets the cooler to off (inferred, the sensor was passively warming
  afterwards).
- `tools/characterize.py` does not retry after a USB error. A drop during warm-up leaves the cooler state unknown until
  the camera is back.

**Driver (`SbigCamera`), as used by the script.** A 0 s exposure is read out differently from a short real exposure
(about 7 ADU higher bias level, inferred); exposures below 0.1 s are clamped to 0.1 s; every frame takes about 0.44 s
for the exposure and shutter cycle at 0 s, and 1.3 s, 0.57 s or 0.37 s for the readout at 1x1, 2x2 or 3x3.

## Open problems

See the [unit report](83F011060/README.md#not-done-and-open-questions). In short: dark current without light leak and
the cooling limit on the new power supply are still to be measured (to do, covered runs), as are the gain at 2x2 and
3x3, the full well, noisy pixels and the response of the regulator.
