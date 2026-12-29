# Camera characterization

Measurements of SBIG cameras run with pyobs-sbig. Each camera model has its own folder with notes that apply to every
unit of that model, and one subfolder per unit, named after its serial number, with the measurements.

| Model | Units |
|---|---|
| [SBIG STF-8300](STF-8300/README.md) | [83F011060](STF-8300/83F011060/README.md) |
| [SBIG STL-6303](STL-6303/README.md) | [050800532](STL-6303/050800532/README.md) |

## Layout

```
characterization/
  <model>/
    README.md          notes for the model: spec sheet, driver, recommended settings, open problems
    <serial number>/
      README.md        report of the measurements on this unit
      *.jsonl          raw records written by tools/characterize.py
      *.csv            the same data as tables
      meta.json        camera info as reported by the driver, and the serial number
      images/          plots
      masks/           bad pixel masks per binning (1 = bad), written by the mask step
      frames/          512x512 FITS cutouts (not kept in git)
```

Model and serial number come from the driver (`SBIGCam.camera_type` and `SBIGCam.camera_info`).

## Reproduce

`tools/characterize.py` runs the measurements through the SBIG binding (no other program may use the camera, and the
user needs write access to the USB device). It writes into `characterization/<model>/<serial number>/` of the connected
camera. With the shutter closed (dark frames only, but see the
[light leak](STF-8300/83F011060/README.md#dark-signal-and-the-light-leak-measured) and keep the camera covered):

```bash
uv run python tools/characterize.py info
uv run python tools/characterize.py bias
uv run python tools/characterize.py readout
uv run python tools/characterize.py temperature
uv run python tools/characterize.py dark --target-temp 0
uv run python tools/characterize.py history --target-temp 0
```

With a steady, evenly lit light source over the camera (a layer of tissue in front of the aperture worked; dim it until
1 s gives about 15% of full scale, and keep the room light and the door as they are):

```bash
uv run python tools/characterize.py flat
uv run python tools/characterize.py short
uv run python tools/characterize.py short --short-exposures 1.0 1.5 2.0 2.5 3.0 4.0
```

The `temperature`, `dark` and `history` steps cool the camera with the SDK regulator (setpoint moved by at most
2 °C/min) and warm it up again at the end, also after an error. The `report` step needs no camera. It redraws the plots
in `images/` and writes a CSV file next to every `.jsonl` file. matplotlib is not a dependency of the project, so it is
added for this one run:

```bash
uv run --with matplotlib python tools/characterize.py report
```

Not produced by the script: `leak.jsonl` (covered and uncovered dark frames, taken with a short ad-hoc script that used
the `Camera` class of `tools/characterize.py`).

Bad pixel masks come from two steps. `pixels` takes stacks of 10 full dark frames of 1 s and 300 s per binning at -10 °C
and saves the median and the noise of every pixel in `frames/`. With `--light` it takes two light levels instead, to
find pixels with a wrong response. `mask` needs no camera and writes `masks/bpm_bin<n>.fits.fz`. The masks have the
orientation of the driver, so add `--flip` if the pyobs module is configured with `flip: True`:

```bash
uv run python tools/characterize.py pixels
uv run python tools/characterize.py pixels --light
uv run python tools/characterize.py mask --flip
```

`afterglow` shows how long dark frames still contain light from bright frames before them. It takes reference dark frames
first, then bright frames of a steady light source, then 10 s dark frames for 10 to 15 minutes, once at a normal flat
level and once overexposed, at -10 °C and 3x3. Keep the sensor dark for some minutes before it.

```bash
uv run python tools/characterize.py afterglow
```

Not implemented yet: the `cooling` step (response of the regulator). See the
[unit report](STF-8300/83F011060/README.md#not-done-and-open-questions) for what is open.
