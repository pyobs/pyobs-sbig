"""Characterize a cooled SBIG CCD camera.

Skeleton, modelled on the characterization script of pyobs-asi and pyobs-qhyccd. Run it without any other program
(e.g. the pyobs module) using the camera, with the shutter closed unless a step needs light, e.g.::

    uv run python tools/characterize.py info
    uv run python tools/characterize.py bias

Model and serial number come from the driver (``camera_type`` and ``camera_info`` of ``SBIGCam``). Use ``--model`` and
``--serial`` if the camera does not report them.

Steps (SBIG CCDs have a fixed gain, so there is no gain or offset sweep, and the gain comes from the photon transfer
curve of the flat step):

* ``info``: write ``meta.json`` (frame size, temperature, cooling status) and nothing else.
* ``bias``: bias level and read noise vs. readout mode (binning), from pairs of zero-length dark frames.
* ``readout``: time per full frame vs. binning (exposure plus overhead, and readout), and the read noise per binning.
* ``temperature``: read noise, dark current and hot pixels vs. sensor temperature. The setpoint is moved in steps of at
  most 2 degC/min and the camera is warmed up again afterwards (takes more than an hour for the default temperatures).
* ``dark``: dark signal and bias vs. exposure time at one stable temperature (ladder from 0 s up to minutes, then the
  first exposure repeated), to see whether the signal is linear in time or the sensor warms during an exposure.
* ``history``: single dark frames in a fixed order at one stable temperature (runs of 1 s, 30 s and 60 s, repeated),
  to see whether a frame depends on the exposure before it, on its position in a run, or on time.
* ``flat``: photon transfer curve from pairs of light frames of a steady, roughly uniform light source (e.g. a tissue
  over the camera): gain in e-/ADU, read noise in e-, saturation and linearity. The bias level comes from the fit of
  level vs. exposure time, because a 0 s frame is not a valid bias. Cooler off, shutter opened, 1x1 by default.
* ``short``: signal vs. exposure time from 0 s up to 2 s with a steady light source, to find the shortest exposure the
  camera really does and whether the effective exposure time differs from the requested one (shutter timing). A
  reference exposure is repeated between the points to follow the light.
* ``pixels``: stacks of full dark frames per binning at one stable temperature, with a short and a long exposure time.
  The median and the temporal noise of every pixel are saved in ``frames/``. With ``--light`` the shutter is opened and
  the stacks are taken at a low and a high level of a steady light source instead (for pixels with a wrong response).
* ``mask``: bad pixel masks (``masks/``) from the saved stacks of the ``pixels`` step. Needs no camera, so the
  thresholds can be changed without new frames. Use ``--flip`` if the pyobs module is configured with ``flip: True``.
* ``afterglow``: dark frames one after another following bright frames of a steady light source, to see how long the
  sensor still shows the light. Once with a normal flat level and once overexposed, at one stable temperature. The
  reference dark frames are taken before any light, so keep the sensor dark for some minutes before the step.
* ``cooling``: (not implemented) step response and stability of the TE regulator.
* ``report``: plots (in ``images/``) and a CSV file for every JSON lines file, from the measured data. Needs no camera
  (matplotlib is not a dependency of the project: ``uv run --with matplotlib python tools/characterize.py report``).

Results are appended to JSON lines files in ``characterization/<model>/<serial number>/``, so a run can be repeated or
resumed.
"""

import argparse
import csv
import json
import math
import sys
import time
from collections import deque
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from astropy.io import fits

from pyobs_sbig.sbigudrv import SBIGCam, SBIGImg  # type: ignore

CUTOUT = 512
RAMP_STEP_C = 1.0
RAMP_STEP_S = 30.0  # together: 2 degC/min
STABLE_RANGE_C = 0.2
STABLE_TIME_S = 30.0
POLL_S = 5.0  # temperature readings while waiting for a stable sensor
LIMIT_TIME_S = 120.0  # the cooler must be at full power for this long before the series stops
MAX_POWER = 0.95  # fraction of full power as reported by QueryTemperatureStatus (0 to 1, seen up to 1.00)
TARGET_JITTER_C = 1.0
TEMPERATURES = [10, 0, -10, -20]
DARK_EXPOSURES = [30.0, 120.0]
DARK_LADDER = [0.0, 0.5, 1.0, 2.0, 5.0, 10.0, 30.0, 60.0, 120.0, 240.0]
DARK_TARGET_C = 0
SHORT_EXPOSURES_S = [0.0, 0.01, 0.05, 0.1, 0.11, 0.12, 0.13, 0.15, 0.2, 0.25, 0.3, 0.4, 0.5, 0.75, 1.0, 2.0]
SHORT_REFERENCE_S = 1.0  # repeated between the points to follow the light
SHORT_FRAMES = 5
FULL_SCALE = 65535
FLAT_POINTS = 12
FLAT_RANGE = (0.03, 0.85)  # fractions of full scale covered by the exposure ladder
FLAT_MIN_EXPOSURE_S = 0.12  # shorter exposures are clamped by the camera (0.1 s and below all give the same frame)
FLAT_MAX_EXPOSURE_S = 20.0
LINEAR_MAX_FRACTION = 0.6  # bias and rate are fitted below this level
FIT_MAX_FRACTION = 0.75  # the photon transfer fit uses signals below this fraction of full scale
HISTORY_RUNS = [(1.0, 3), (30.0, 3), (60.0, 3), (30.0, 2), (60.0, 2), (1.0, 3)]  # (exposure in s, frames)
HISTORY_REPEATS = 2
PIXEL_TARGET_C = -10
PIXEL_EXPOSURES_S = [1.0, 300.0]
PIXEL_FRAMES = 10
AFTERGLOW_BINNING = 3  # fast readout
AFTERGLOW_DARK_S = 10.0  # long enough to collect the charge that is released
AFTERGLOW_REFERENCES = 5
AFTERGLOW_BRIGHT_FRAMES = 5
# run: level of the bright frames as a fraction of full scale, and how long it is followed in s
AFTERGLOW_RUNS = {"flat": (0.5, 600.0), "overexposed": (3.0, 900.0)}
PIXEL_LIGHT_LEVELS = {"low": 0.15, "high": 0.5}  # fractions of full scale
MASK_BLOCK = 64  # side of the blocks for the local background, and length of the column segments, in pixels
MASK_OFFSET_SIGMA = 5.0  # short dark: deviation from the background, in units of the noise of one frame
MASK_HOT_SIGMA = 100.0  # long minus short dark: the same units; warm pixels below it are left to the dark frame
MASK_NOISE_FACTOR = 3.0  # temporal noise compared to the median pixel
MASK_COLUMN_SIGMA = 3.0  # median of a column segment, in units of the noise of one frame
MASK_RESPONSE = 0.2  # deviation of the response to light from the local background
READOUT_FRAMES = 3
BINNINGS = [1, 2, 3]
BIAS_EXPOSURE_S = 0.0
BIAS_PAIRS = 5
DEFAULT_ROI = 1024


class CoolerLimit(Exception):
    """The cooler cannot reach the requested temperature."""


class Camera:
    """The SBIG camera as seen by the measurements."""

    def __init__(self, roi: int) -> None:
        self.cam = SBIGCam()
        self.img = SBIGImg()
        self.cam.establish_link()
        self.model: str = self.cam.camera_type
        self.info: dict[str, str] = self.cam.camera_info
        self.serial: str | None = self.info.get("Serial Number")
        self.cam.binning = (1, 1)
        self.full_frame: tuple[int, int, int, int] = self.cam.full_frame
        self.roi = min(roi, self.full_frame[2], self.full_frame[3])

    def window(self, binning: int) -> tuple[int, int, int, int]:
        """Centered window of ``roi`` x ``roi`` unbinned pixels, in binned coordinates like CSBIGCam expects."""
        size = self.roi // binning
        left = (self.full_frame[2] // binning - size) // 2
        top = (self.full_frame[3] // binning - size) // 2
        return left, top, size, size

    def full_window(self, binning: int) -> tuple[int, int, int, int]:
        """The full frame in binned coordinates."""
        return 0, 0, self.full_frame[2] // binning, self.full_frame[3] // binning

    def grab(self, exposure_s: float, shutter: bool, binning: int = 1, full: bool = False) -> np.ndarray:
        """One frame. ``shutter`` True opens the shutter (light frame), False keeps it closed (dark frame)."""
        return self.grab_timed(exposure_s, shutter, binning, full)[0]

    def grab_timed(
        self, exposure_s: float, shutter: bool, binning: int = 1, full: bool = False
    ) -> tuple[np.ndarray, float, float]:
        """Like grab(), but also returns the time from the start of the exposure until it is complete (exposure time
        plus overhead) and the time of the readout, both in s."""
        self.img.image_can_close = False
        self.cam.exposure_time = exposure_s
        self.cam.binning = (binning, binning)
        self.cam.window = self.full_window(binning) if full else self.window(binning)
        t0 = time.time()
        self.cam.start_exposure(self.img, shutter)
        while not self.cam.has_exposure_finished():
            time.sleep(0.01)
        self.cam.end_exposure()
        t1 = time.time()
        self.cam.readout(self.img, shutter)
        t2 = time.time()
        self.img.image_can_close = True
        return np.array(self.img.data), t1 - t0, t2 - t1

    def cooling(self) -> tuple[bool, float, float, float]:
        """Cooler enabled, sensor temperature in degC, setpoint in degC, cooler power (unit as the SDK reports it)."""
        return self.cam.get_cooling()

    def temperature(self) -> float:
        return float(self.cam.temperature)

    def power(self) -> float:
        return float(self.cooling()[3])

    def cooler_on(self) -> bool:
        return bool(self.cooling()[0])

    def setpoint(self) -> float:
        return float(self.cooling()[2])

    def set_cooler(self, on: bool, target: float | None = None) -> None:
        self.cam.set_cooling(on, self.setpoint() if target is None else float(target))

    def close(self) -> None:
        self.cam.close()


class Output:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        (folder / "frames").mkdir(parents=True, exist_ok=True)
        (folder / "images").mkdir(exist_ok=True)

    def write(self, name: str, record: dict[str, Any]) -> None:
        with open(self.folder / f"{name}.jsonl", "a") as f:
            f.write(json.dumps(record) + "\n")

    def read(self, name: str) -> list[dict[str, Any]]:
        path = self.folder / f"{name}.jsonl"
        if not path.exists():
            return []
        return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]

    def save_cutout(self, name: str, data: np.ndarray, **header: Any) -> None:
        h, w = data.shape
        size = min(CUTOUT, h, w)
        y, x = (h - size) // 2, (w - size) // 2
        hdu = fits.PrimaryHDU(data[y : y + size, x : x + size])
        for key, value in header.items():
            hdu.header[key[:8].upper()] = value
        hdu.writeto(self.folder / "frames" / f"{name}.fits", overwrite=True)


def pair_stats(a: np.ndarray, b: np.ndarray) -> dict[str, float]:
    """Noise from the difference of two frames (removes fixed pattern), mean level, clipping."""
    d = a.astype(np.float64) - b.astype(np.float64)
    mad = 1.4826 * float(np.median(np.abs(d - np.median(d))))
    return {
        "mean": float((a.mean() + b.mean()) / 2),
        "median": float((np.median(a) + np.median(b)) / 2),
        "noise_std_adu": float(d.std() / math.sqrt(2)),
        "noise_mad_adu": mad / math.sqrt(2),
        "clipped_frac": float(((a == 0).mean() + (b == 0).mean()) / 2),
    }


def wait_stable(cam: Camera, out: Output, target: float | None, label: str) -> None:
    """Wait until the sensor temperature stops changing (and has reached the target)."""
    history: deque[tuple[float, float]] = deque()
    high_since: float | None = None
    while True:
        now, temp, power = time.time(), cam.temperature(), cam.power()
        out.write("templog", {"time": now, "label": label, "temp": temp, "power": power, "target": target})
        history.append((now, temp))
        while history and now - history[0][0] > STABLE_TIME_S + 5:
            history.popleft()
        temps = [t for _, t in history]
        full = now - history[0][0] >= STABLE_TIME_S * 0.9
        at_target = target is None or abs(float(np.mean(temps)) - target) <= 0.5
        tolerance = TARGET_JITTER_C if target is not None else 2.5 * STABLE_RANGE_C
        if full and at_target and max(temps) - min(temps) <= tolerance:
            return
        if target is None or power <= MAX_POWER or temp - target <= 1.0:
            high_since = None
        elif high_since is None:
            high_since = now
        if high_since is not None and now - high_since >= LIMIT_TIME_S:
            raise CoolerLimit(f"cooler at {power:.2f} and sensor at {temp:.1f} degC, target {target} degC")
        print(f"  {label}: T={temp:.1f} degC power={power:.2f} target={target}", flush=True)
        time.sleep(POLL_S)


def ramp_to(cam: Camera, out: Output, target: int) -> None:
    """Move the setpoint to the new value in steps, at most 2 degC/min."""
    current = int(round(cam.setpoint() if cam.cooler_on() else cam.temperature()))
    cam.set_cooler(True, current)
    while current != target:
        current += int(math.copysign(RAMP_STEP_C, target - current))
        cam.set_cooler(True, current)
        time.sleep(RAMP_STEP_S)
        out.write(
            "templog",
            {"time": time.time(), "label": "ramp", "temp": cam.temperature(), "power": cam.power(), "target": current},
        )


def warm_up(cam: Camera, out: Output, ambient: int) -> None:
    print(f"Warming up to {ambient} degC at 2 degC/min and switching the cooler off.", flush=True)
    if cam.cooler_on():
        ramp_to(cam, out, ambient)
    cam.set_cooler(False)


def run_bias(cam: Camera, out: Output, binnings: list[int], exposure_s: float) -> None:
    """Bias level and read noise per binning, from pairs of dark frames."""
    for binning in binnings:
        cam.grab(exposure_s, False, binning)  # first frame after a setting change is discarded
        stats: dict[str, float] = {}
        for i in range(BIAS_PAIRS):
            a = cam.grab(exposure_s, False, binning)
            b = cam.grab(exposure_s, False, binning)
            stats = pair_stats(a, b)
            out.write(
                "bias",
                {"time": time.time(), "binning": binning, "exposure": exposure_s, "temp": cam.temperature(), **stats},
            )
            if i == 0:
                out.save_cutout(f"bias_bin{binning}", a, binning=binning, exptime=exposure_s)
        print(f"  binning {binning}: mean {stats['mean']:.1f} ADU, noise {stats['noise_std_adu']:.2f} ADU", flush=True)


def crop(data: np.ndarray) -> np.ndarray:
    """Central CUTOUT x CUTOUT pixels (less if the frame is smaller), to compare frames of different size."""
    h, w = data.shape
    size = min(CUTOUT, h, w)
    y, x = (h - size) // 2, (w - size) // 2
    return data[y : y + size, x : x + size]


def run_readout(cam: Camera, out: Output, binnings: list[int]) -> None:
    """Time per full frame vs. binning (shutter closed, zero exposure), and the read noise of the central part."""
    for binning in binnings:
        cam.grab(0.0, False, binning, full=True)  # first frame after a setting change is discarded
        frames = [cam.grab_timed(0.0, False, binning, full=True) for _ in range(READOUT_FRAMES)]
        exposure_s = float(np.median([f[1] for f in frames]))
        readout_s = float(np.median([f[2] for f in frames]))
        a, b = frames[0][0], frames[1][0]
        noise = pair_stats(crop(a), crop(b)) if min(a.shape) >= CUTOUT else None
        record = {
            "time": time.time(),
            "binning": binning,
            "width": int(a.shape[1]),
            "height": int(a.shape[0]),
            "temp": cam.temperature(),
            "exposure_s": exposure_s,
            "readout_s": readout_s,
            "frame_s": exposure_s + readout_s,
            "noise_adu": None if noise is None else noise["noise_std_adu"],
            "noise_mad_adu": None if noise is None else noise["noise_mad_adu"],
            "bias_mean": None if noise is None else noise["mean"],
        }
        out.write("readout", record)
        print(
            f"  binning {binning} {record['width']}x{record['height']}: exposure+overhead {exposure_s:.3f} s, "
            f"readout {readout_s:.3f} s, noise={record['noise_adu']}",
            flush=True,
        )


def run_temperature(cam: Camera, out: Output, temperatures: list[int], exposures: list[float]) -> None:
    """Read noise, dark current and hot pixels vs. sensor temperature, binning 1x1 on the centered window."""
    ambient = round(cam.temperature())
    try:
        for target in temperatures:
            print(f"Cooling to {target} degC ...", flush=True)
            ramp_to(cam, out, target)
            try:
                wait_stable(cam, out, target, f"stabilize {target}")
            except CoolerLimit as e:
                print(f"Stopping the series: {e}", flush=True)
                out.write("temperature", {"time": time.time(), "target": target, "limit": str(e)})
                break
            cam.grab(0.0, False)  # discard
            ba, bb = cam.grab(0.0, False), cam.grab(0.0, False)
            bias = pair_stats(ba, bb)
            for exposure in exposures:
                cam.grab(exposure, False)  # discard
                da, db = cam.grab(exposure, False), cam.grab(exposure, False)
                dark = pair_stats(da, db)
                hot = float((da > np.median(da) + 20 * bias["noise_mad_adu"]).mean())
                record = {
                    "target": target,
                    "temp": cam.temperature(),
                    "power": cam.power(),
                    "time": time.time(),
                    "exposure": exposure,
                    "bias_noise_adu": bias["noise_std_adu"],
                    "bias_noise_mad_adu": bias["noise_mad_adu"],
                    "bias_mean": bias["mean"],
                    "dark_noise_adu": dark["noise_std_adu"],
                    "dark_adu_per_s_mean": (dark["mean"] - bias["mean"]) / exposure,
                    "dark_adu_per_s_median": (dark["median"] - bias["median"]) / exposure,
                    "hot_frac": hot,
                }
                out.write("temperature", record)
                out.save_cutout(f"dark_T{target}_t{int(exposure)}", da, temp=record["temp"], exptime=exposure)
                print(
                    f"T={record['temp']:.1f} t={exposure:.0f}s bias noise={bias['noise_std_adu']:.2f} ADU "
                    f"dark={record['dark_adu_per_s_mean']:.5f} ADU/s (mean) hot={hot:.5f}",
                    flush=True,
                )
    finally:
        warm_up(cam, out, ambient)


def probe_light(cam: Camera, binning: int) -> tuple[float, float]:
    """Light level in ADU/s, and the bias estimate used for it (median of a dark frame of 1 s, since a 0 s frame is not
    a bias)."""
    bias = float(np.median(crop(cam.grab(1.0, False, binning))))
    t, rate = 0.5, 0.0
    for _ in range(5):
        level = float(np.median(crop(cam.grab(t, True, binning))))
        rate = (level - bias) / t
        if rate <= 0:
            raise SystemExit("No light on the sensor, check the light source and the shutter.")
        if 0.2 * FULL_SCALE < level < 0.6 * FULL_SCALE:
            break
        t = float(np.clip(0.4 * (FULL_SCALE - bias) / rate, FLAT_MIN_EXPOSURE_S, FLAT_MAX_EXPOSURE_S))
    return rate, bias


def flat_ladder(cam: Camera, binning: int) -> tuple[list[float], float]:
    """Exposure times (s) that cover FLAT_RANGE of the full scale, from a probe of the light level, and the bias
    estimate used for it."""
    rate, bias = probe_light(cam, binning)
    levels = np.geomspace(*FLAT_RANGE, FLAT_POINTS) * (FULL_SCALE - bias)
    exposures = [round(float(level / rate), 4) for level in levels]
    usable = [e for e in exposures if FLAT_MIN_EXPOSURE_S <= e <= FLAT_MAX_EXPOSURE_S]
    if len(usable) < FLAT_POINTS:
        print(f"  binning {binning}: only {len(usable)} of {FLAT_POINTS} exposures are within the limits.", flush=True)
    return usable, bias


def fit_gain(records: list[dict[str, Any]], binning: int, weighted: bool = False) -> dict[str, float] | None:
    """Fit variance = read_noise^2 + g * signal below FIT_MAX_FRACTION of full scale. The slope g is ADU per electron.

    The variance of a variance estimate grows with the variance itself, so ``weighted`` uses weights of 1/variance.
    Without it a wide signal range makes the intercept (read noise) meaningless.
    """
    rows = [r for r in records if r["binning"] == binning and r["signal_adu"] < FIT_MAX_FRACTION * FULL_SCALE]
    if len(rows) < 3:
        return None
    s = np.array([r["signal_adu"] for r in rows])
    v = np.array([r["variance_adu2"] for r in rows])
    w = 1.0 / v if weighted else np.ones_like(v)
    slope, intercept = np.polyfit(s, v, 1, w=w)
    residual = (v - (slope * s + intercept)) * w
    s_mean = np.sum(w**2 * s) / np.sum(w**2)
    err = float(np.sqrt(np.sum(residual**2) / max(len(s) - 2, 1) / np.sum(w**2 * (s - s_mean) ** 2)))
    return {
        "binning": binning,
        "weighted": weighted,
        "adu_per_e": float(slope),
        "e_per_adu": float(1.0 / slope) if slope > 0 else float("nan"),
        "slope_err": err,
        "read_noise_adu": float(math.sqrt(max(intercept, 0.0))),
        "read_noise_e": float(math.sqrt(max(intercept, 0.0)) / slope) if slope > 0 else float("nan"),
        "signal_max_adu": float(s.max()),
        "points": len(rows),
    }


def run_flat(cam: Camera, out: Output, binnings: list[int]) -> None:
    """Photon transfer curve per binning from pairs of light frames, on the central part of the window."""
    for binning in binnings:
        ladder, bias_guess = flat_ladder(cam, binning)
        if len(ladder) < 4:
            print(f"binning {binning}: too few usable exposures, skipping (dim the light for a longer ladder).")
            continue
        print(f"binning {binning}: {len(ladder)} exposures from {ladder[0]:.4f} to {ladder[-1]:.4f} s", flush=True)
        pairs = []
        for exposure in ladder:
            a = crop(cam.grab(exposure, True, binning))
            b = crop(cam.grab(exposure, True, binning))
            pairs.append((exposure, a, b, cam.temperature(), time.time()))

        # level = bias + rate * exposure, fitted in the linear regime; the intercept is the bias
        exposures = np.array([p[0] for p in pairs])
        means = np.array([(p[1].mean() + p[2].mean()) / 2 for p in pairs])
        low = means < LINEAR_MAX_FRACTION * FULL_SCALE
        if low.sum() < 3:
            low = np.ones_like(low)
        rate, bias = np.polyfit(exposures[low], means[low], 1)

        records = []
        for (exposure, a, b, temp, now), mean in zip(pairs, means, strict=True):
            ratio = (a.mean() - bias) / (b.mean() - bias)  # light drift between the two frames
            stats = pair_stats(a, (b.astype(np.float64) - bias) * ratio + bias)
            record = {
                "binning": binning,
                "exposure": exposure,
                "temp": temp,
                "time": now,
                "bias_guess": bias_guess,
                "bias_fit": float(bias),
                "rate_adu_s": float(rate),
                "signal_adu": float(mean - bias),
                "variance_adu2": stats["noise_std_adu"] ** 2,
                "variance_mad_adu2": stats["noise_mad_adu"] ** 2,
                "drift_pct": float((ratio - 1) * 100),
                "sat_frac": float(((a >= FULL_SCALE).mean() + (b >= FULL_SCALE).mean()) / 2),
                "max_adu": int(max(a.max(), b.max())),
                "nonlin_pct": float((mean - (bias + rate * exposure)) / (rate * exposure) * 100),
            }
            out.write("flat", record)
            records.append(record)
            print(
                f"  t={exposure:8.4f}s signal={record['signal_adu']:8.1f} ADU variance={record['variance_adu2']:9.1f} "
                f"drift={record['drift_pct']:+.2f}% nonlin={record['nonlin_pct']:+.2f}% sat={record['sat_frac']:.4f}",
                flush=True,
            )
        out.save_cutout(f"flat_bin{binning}_low", pairs[0][1], binning=binning, exptime=pairs[0][0])
        out.save_cutout(f"flat_bin{binning}_high", pairs[-1][1], binning=binning, exptime=pairs[-1][0])
        for weighted in (False, True):
            fit = fit_gain(records, binning, weighted)
            if fit is not None:
                out.write("flat_fit", {"time": time.time(), "bias_fit": float(bias), **fit})
                print(
                    f"  fit{' (weighted)' if weighted else ''}: {fit['e_per_adu']:.4f} e-/ADU +- "
                    f"{fit['slope_err'] / fit['adu_per_e'] ** 2:.4f}, read noise {fit['read_noise_e']:.1f} e- "
                    f"({fit['read_noise_adu']:.1f} ADU), bias {bias:.1f} ADU",
                    flush=True,
                )


def run_short(cam: Camera, out: Output, exposures: list[float], reference_s: float) -> None:
    """Level vs. exposure time for short exposures with the shutter open, binning 1x1 on the centered window.

    Each point is SHORT_FRAMES frames, with two frames of the reference exposure before and after it. The level of
    every point is divided by the interpolated reference level, which removes slow changes of the light."""
    bias = float(np.median([np.median(crop(cam.grab(reference_s, False))) for _ in range(SHORT_FRAMES)]))

    def reference() -> float:
        return float(np.mean([crop(cam.grab(reference_s, True)).mean() for _ in range(2)])) - bias

    cam.grab(reference_s, True)  # discard
    ref_before = reference()
    rows = []
    for exposure in exposures:
        levels = [float(crop(cam.grab(exposure, True)).mean()) - bias for _ in range(SHORT_FRAMES)]
        ref_after = reference()
        rows.append((exposure, levels, ref_before, ref_after, time.time()))
        ref_before = ref_after

    ref0 = rows[0][2]
    rate = ref0 / reference_s  # ADU/s of the reference
    for exposure, levels, ref_a, ref_b, now in rows:
        level = float(np.mean(levels))
        norm = level / ((ref_a + ref_b) / 2) * ref0  # level at the light of the first reference
        record = {
            "time": now,
            "exposure": exposure,
            "temp": cam.temperature(),
            "bias": bias,
            "reference_s": reference_s,
            "ref_before": ref_a,
            "ref_after": ref_b,
            "level_adu": level,
            "level_std_adu": float(np.std(levels)),
            "level_norm_adu": norm,
            "effective_s": norm / rate,
            "effective_minus_requested_s": norm / rate - exposure,
        }
        out.write("short", record)
        print(
            f"  t={exposure:6.3f}s level={level:9.1f} ADU (std {record['level_std_adu']:5.1f}) "
            f"ref {ref_a:.0f}->{ref_b:.0f} effective={record['effective_s']:.4f}s "
            f"diff={record['effective_minus_requested_s'] * 1000:+.1f} ms",
            flush=True,
        )


def run_dark(cam: Camera, out: Output, target: int, exposures: list[float]) -> None:
    """Pairs of dark frames for each exposure time at one temperature, in the given order, then the first nonzero
    exposure again. Temperature and cooler power are recorded before and after every frame."""
    ambient = round(cam.temperature())
    try:
        print(f"Cooling to {target} degC ...", flush=True)
        ramp_to(cam, out, target)
        wait_stable(cam, out, target, f"stabilize {target}")
        cam.grab(0.0, False)  # discard
        bias: dict[str, float] | None = None
        order = exposures + [next(e for e in exposures if e > 0)]
        for index, exposure in enumerate(order):
            frames = []
            for _ in range(2):
                t_before, p_before = cam.temperature(), cam.power()
                frames.append(cam.grab(exposure, False))
                frames_t = (t_before, cam.temperature(), p_before, cam.power())
            stats = pair_stats(frames[0], frames[1])
            if exposure == 0.0 and bias is None:
                bias = stats
            record = {
                "time": time.time(),
                "index": index,
                "repeat": index >= len(exposures),
                "target": target,
                "exposure": exposure,
                "temp_before": frames_t[0],
                "temp_after": frames_t[1],
                "power_before": frames_t[2],
                "power_after": frames_t[3],
                **stats,
            }
            if bias is not None and exposure > 0:
                record["dark_adu_per_s_mean"] = (stats["mean"] - bias["mean"]) / exposure
                record["dark_adu_per_s_median"] = (stats["median"] - bias["median"]) / exposure
            out.write("dark", record)
            print(
                f"  t={exposure:g}s T={frames_t[0]:.2f}->{frames_t[1]:.2f} mean={stats['mean']:.1f} "
                f"noise={stats['noise_std_adu']:.2f} dark/s={record.get('dark_adu_per_s_mean')}",
                flush=True,
            )
    finally:
        warm_up(cam, out, ambient)


def run_history(cam: Camera, out: Output, target: int, repeats: int) -> None:
    """Single dark frames in the order of HISTORY_RUNS, repeated, at one temperature. Every frame is recorded with the
    exposure before it, its position in its run and the temperature, so the pair statistics of the other steps are not
    needed."""
    ambient = round(cam.temperature())
    try:
        print(f"Cooling to {target} degC ...", flush=True)
        ramp_to(cam, out, target)
        wait_stable(cam, out, target, f"stabilize {target}")
        previous = 0.0
        cam.grab(1.0, False)  # settle the readout path, not recorded
        for repeat in range(repeats):
            for run, (exposure, count) in enumerate(HISTORY_RUNS):
                for position in range(count):
                    temp = cam.temperature()
                    data = cam.grab(exposure, False)
                    record = {
                        "time": time.time(),
                        "repeat": repeat,
                        "run": run,
                        "position": position,
                        "exposure": exposure,
                        "previous_exposure": previous,
                        "temp_before": temp,
                        "temp_after": cam.temperature(),
                        "power": cam.power(),
                        "mean": float(data.mean()),
                        "median": float(np.median(data)),
                    }
                    out.write("history", record)
                    print(
                        f"  rep {repeat} run {run} pos {position}: t={exposure:g}s (after {previous:g}s) "
                        f"mean={record['mean']:.1f} median={record['median']:.1f}",
                        flush=True,
                    )
                    previous = exposure
    finally:
        warm_up(cam, out, ambient)


def stack_path(out: Output, kind: str, binning: int, label: str) -> Path:
    return out.folder / "frames" / f"pixels_{kind}_bin{binning}_{label}.fits"


def pixel_noise(data: np.ndarray) -> np.ndarray:
    """Temporal noise of every pixel of a stack (frames first): standard deviation without the highest value, so that a
    cosmic ray in one frame does not make a pixel noisy, scaled to the standard deviation of Gaussian noise."""

    def trimmed(values: np.ndarray) -> np.ndarray:
        return np.sort(values, axis=0)[:-1].std(axis=0, dtype=np.float32)

    scale = float(np.median(trimmed(np.random.default_rng(1).normal(size=(len(data), 100_000)))))
    # in strips of rows, to limit the memory
    strips = np.array_split(np.arange(data.shape[1]), max(1, data.shape[1] // 256))
    return np.concatenate([trimmed(data[:, r[0] : r[-1] + 1]) for r in strips]) / np.float32(scale)


def take_stack(
    cam: Camera, out: Output, kind: str, binning: int, label: str, exposure: float, frames: int, target: int
) -> None:
    """Takes full frames and saves the median and the temporal noise of every pixel (in the orientation of the
    driver)."""
    light = kind == "flat"
    cam.grab(min(exposure, 1.0), light, binning, full=True)  # first frame after a setting change is discarded
    stack, temps = [], []
    for _ in range(frames):
        stack.append(cam.grab(exposure, light, binning, full=True))
        temps.append(cam.temperature())
    data = np.array(stack)
    median = np.median(data, axis=0).astype(np.float32)
    noise = pixel_noise(data)
    header = fits.Header()
    header["EXPTIME"] = exposure
    header["XBINNING"] = binning
    header["YBINNING"] = binning
    header["DET-TEMP"] = float(np.mean(temps))
    header["DET-TSET"] = target
    header["NFRAMES"] = frames
    header["DATE"] = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%S")
    fits.HDUList(
        [fits.PrimaryHDU(median, header), fits.ImageHDU(noise, name="NOISE")],
    ).writeto(stack_path(out, kind, binning, label), overwrite=True)
    record = {
        "time": time.time(),
        "kind": kind,
        "label": label,
        "binning": binning,
        "exposure": exposure,
        "frames": frames,
        "target": target,
        "temp_min": min(temps),
        "temp_max": max(temps),
        "power": cam.power(),
        "level_median": float(np.median(median)),
        "noise_median": float(np.median(noise)),
        "frame_medians": [float(np.median(f)) for f in stack],
    }
    out.write("pixels", record)
    print(
        f"  binning {binning} {kind} {label}: {frames} x {exposure:g} s, T={min(temps):.1f}..{max(temps):.1f} degC, "
        f"level {record['level_median']:.1f} ADU, noise {record['noise_median']:.2f} ADU",
        flush=True,
    )


def run_pixels(
    cam: Camera, out: Output, target: int, binnings: list[int], exposures: list[float], frames: int, light: bool
) -> None:
    """Stacks of full frames for the bad pixel masks: darks, or with ``light`` two levels of a steady light source."""
    ambient = round(cam.temperature())
    try:
        print(f"Cooling to {target} degC ...", flush=True)
        ramp_to(cam, out, target)
        wait_stable(cam, out, target, f"stabilize {target}")
        for binning in binnings:
            if not light:
                for exposure in exposures:
                    take_stack(cam, out, "dark", binning, f"t{exposure:g}", exposure, frames, target)
                continue
            rate, bias = probe_light(cam, binning)
            for label, level in PIXEL_LIGHT_LEVELS.items():
                exposure = round(level * (FULL_SCALE - bias) / rate, 4)
                if not FLAT_MIN_EXPOSURE_S <= exposure <= FLAT_MAX_EXPOSURE_S:
                    print(f"  binning {binning} flat {label}: {exposure:g} s is outside the limits, skipping.")
                    continue
                take_stack(cam, out, "flat", binning, label, exposure, frames, target)
    finally:
        warm_up(cam, out, ambient)


def run_afterglow(cam: Camera, out: Output, target: int, binning: int) -> None:
    """Level of dark frames after bright frames vs. time, relative to dark frames from before any light."""
    ambient = round(cam.temperature())

    def dark(run: str, base: float | None, light_end: float | None) -> tuple[float, float]:
        data = crop(cam.grab(AFTERGLOW_DARK_S, False, binning))
        now, level = time.time(), float(np.median(data))
        since = None if light_end is None else now - light_end  # until the end of the readout
        record = {
            "time": now,
            "run": run,
            "binning": binning,
            "exposure": AFTERGLOW_DARK_S,
            "temp": cam.temperature(),
            "since_light_s": since,
            "median": level,
            "mean": float(data.mean()),
            "base": base,
        }
        out.write("afterglow", record)
        return level, since or 0.0

    try:
        print(f"Cooling to {target} degC ...", flush=True)
        ramp_to(cam, out, target)
        wait_stable(cam, out, target, f"stabilize {target}")
        cam.grab(AFTERGLOW_DARK_S, False, binning)  # discard
        base = float(np.median([dark("reference", None, None)[0] for _ in range(AFTERGLOW_REFERENCES)]))
        rate, bias = probe_light(cam, binning)
        for run, (level, duration) in AFTERGLOW_RUNS.items():
            exposure = float(np.clip(level * (FULL_SCALE - bias) / rate, FLAT_MIN_EXPOSURE_S, FLAT_MAX_EXPOSURE_S))
            frames = [crop(cam.grab(exposure, True, binning)) for _ in range(AFTERGLOW_BRIGHT_FRAMES)]
            light_end = time.time()
            print(
                f"  {run}: {len(frames)} x {exposure:.3f} s, level {np.median(frames[-1]):.0f} ADU, "
                f"reference dark {base:.1f} ADU",
                flush=True,
            )
            if run == list(AFTERGLOW_RUNS)[-1]:
                print("  The light is no longer needed.", flush=True)
            since = 0.0
            while since < duration:
                value, since = dark(run, base, light_end)
                print(f"    {since:5.0f} s: {value - base:+.1f} ADU", flush=True)
    finally:
        warm_up(cam, out, ambient)


def local_background(data: np.ndarray) -> np.ndarray:
    """Median of MASK_BLOCK x MASK_BLOCK blocks, interpolated linearly to every pixel."""

    def centers(size: int) -> tuple[list[np.ndarray], np.ndarray]:
        parts = np.array_split(np.arange(size), max(1, round(size / MASK_BLOCK)))
        return parts, np.array([p.mean() for p in parts])

    (rows, y), (cols, x) = centers(data.shape[0]), centers(data.shape[1])
    blocks = np.array([[np.median(data[r[0] : r[-1] + 1, c[0] : c[-1] + 1]) for c in cols] for r in rows])
    wide = np.array([np.interp(np.arange(data.shape[1]), x, row) for row in blocks])
    return np.array([np.interp(np.arange(data.shape[0]), y, col) for col in wide.T]).T


def bad_columns(excess: np.ndarray, limit: float) -> np.ndarray:
    """Marks segments of MASK_BLOCK pixels along a column whose median deviates by more than ``limit``."""
    bad = np.zeros(excess.shape, bool)
    for rows in np.array_split(np.arange(excess.shape[0]), max(1, round(excess.shape[0] / MASK_BLOCK))):
        part = slice(rows[0], rows[-1] + 1)
        bad[part] = np.abs(np.median(excess[part], axis=0)) > limit
    return bad


def find_bad_pixels(
    short: tuple[np.ndarray, np.ndarray],
    long: tuple[np.ndarray, np.ndarray],
    flats: tuple[np.ndarray, np.ndarray] | None,
) -> dict[str, np.ndarray]:
    """Bad pixels by criterion. ``short`` and ``long`` are the median and the noise of the dark stacks, ``flats`` the
    medians of the flat stacks at the low and the high level."""
    noise = float(np.median(short[1]))
    offset = short[0] - local_background(short[0])
    dark = long[0] - short[0]
    dark = dark - local_background(dark)
    bad = {
        "offset": np.abs(offset) > MASK_OFFSET_SIGMA * noise,
        "hot": dark > MASK_HOT_SIGMA * noise,
        "noisy": (short[1] > MASK_NOISE_FACTOR * noise) | (long[1] > MASK_NOISE_FACTOR * np.median(long[1])),
        "column": bad_columns(offset, MASK_COLUMN_SIGMA * noise) | bad_columns(dark, MASK_COLUMN_SIGMA * noise),
    }
    if flats is not None:
        light = flats[1].astype(np.float64) - flats[0]  # the difference has no bias and no dark offset
        bad["response"] = np.abs(light / local_background(light) - 1) > MASK_RESPONSE
    return bad


def run_mask(out: Output, binnings: list[int], exposures: list[float], flip: bool) -> None:
    """Bad pixel masks (1 = bad) from the stacks of the ``pixels`` step, one file per binning."""

    def load(kind: str, binning: int, label: str) -> tuple[np.ndarray, np.ndarray, fits.Header] | None:
        path = stack_path(out, kind, binning, label)
        if not path.exists():
            return None
        return np.asarray(fits.getdata(path)), np.asarray(fits.getdata(path, "NOISE")), fits.getheader(path)

    (out.folder / "masks").mkdir(exist_ok=True)
    for binning in binnings:
        short = load("dark", binning, f"t{min(exposures):g}")
        long = load("dark", binning, f"t{max(exposures):g}")
        if short is None or long is None or min(exposures) == max(exposures):
            print(f"  binning {binning}: dark stacks with two exposure times are missing, skipping.")
            continue
        low, high = load("flat", binning, "low"), load("flat", binning, "high")
        flats = None if low is None or high is None else (low[0], high[0])
        if flats is None:
            print(f"  binning {binning}: no flat stacks, pixels with a wrong response are not in the mask.")
        bad = find_bad_pixels(short[:2], long[:2], flats)
        mask = np.any(list(bad.values()), axis=0)
        header = fits.Header()
        for key in ("DET-TEMP", "DET-TSET", "XBINNING", "YBINNING", "NFRAMES", "DATE"):
            header[key] = long[2][key]
        header["OBSTYPE"] = "BPM"
        header["CCDSUM"] = f"{binning} {binning}"
        header["EXPSHORT"] = (short[2]["EXPTIME"], "Exposure time of the short darks [s]")
        header["EXPLONG"] = (long[2]["EXPTIME"], "Exposure time of the long darks [s]")
        header["FLATS"] = (flats is not None, "Response to light checked")
        header["FLIPX"] = (flip, "Image flipped along first axis, like the frames")
        data = np.ascontiguousarray(np.flip(mask, axis=0) if flip else mask).astype(np.uint8)
        path = out.folder / "masks" / f"bpm_bin{binning}.fits.fz"
        fits.HDUList([fits.PrimaryHDU(), fits.CompImageHDU(data, header, name="BPM")]).writeto(path, overwrite=True)
        record = {
            "time": time.time(),
            "binning": binning,
            "flip": flip,
            "flats": flats is not None,
            "bad": int(mask.sum()),
            "bad_frac": float(mask.mean()),
            **{f"bad_{name}": int(m.sum()) for name, m in bad.items()},
        }
        out.write("mask", record)
        counts = ", ".join(f"{name} {m.sum()}" for name, m in bad.items())
        print(f"  binning {binning}: {mask.sum()} bad pixels ({mask.mean():.3%}): {counts}. Wrote {path}", flush=True)


def export_csv(folder: Path) -> list[Path]:
    """Writes every JSON lines file in the folder as a CSV file of the same name.

    Nested values are flattened into columns named ``<key>_<subkey>``, lists are joined with spaces, and a ``utc``
    column is added in front if the records have a ``time``.
    """

    def flat(record: dict[str, Any], prefix: str = "") -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in record.items():
            if isinstance(value, dict):
                result.update(flat(value, f"{prefix}{key}_"))
            elif isinstance(value, list):
                result[f"{prefix}{key}"] = " ".join(str(v) for v in value)
            else:
                result[f"{prefix}{key}"] = value
        return result

    written = []
    for path in sorted(folder.glob("*.jsonl")):
        rows = [flat(json.loads(line)) for line in path.read_text().splitlines() if line.strip()]
        keys: list[str] = []
        for row in rows:
            if "time" in row:
                row["utc"] = datetime.fromtimestamp(row["time"], UTC).strftime("%Y-%m-%dT%H:%M:%S")
            keys += [k for k in row if k not in keys]
        if "utc" in keys:
            keys.remove("utc")
            keys.insert(0, "utc")
        csv_path = path.with_suffix(".csv")
        with open(csv_path, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            writer.writerows(rows)
        written.append(csv_path)
    return written


def make_report(out: Output) -> None:
    """Draws the plots into ``images/`` and writes the CSV files, from the measured data."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    images = out.folder / "images"
    written: list[Path] = []

    def save(fig: Any, name: str) -> None:
        fig.tight_layout()
        fig.savefig(images / name, dpi=110)
        plt.close(fig)
        written.append(images / name)

    def grid(*axes: Any) -> None:
        for ax in axes:
            ax.grid(alpha=0.3)

    bias, readout, temp = out.read("bias"), out.read("readout"), out.read("temperature")
    temp = [r for r in temp if "bias_noise_adu" in r]
    dark, history, flat, short = out.read("dark"), out.read("history"), out.read("flat"), out.read("short")
    afterglow = [r for r in out.read("afterglow") if r["since_light_s"] is not None]
    templog = out.read("templog")

    if bias:
        fig, axs = plt.subplots(1, 2, figsize=(10, 4))
        for r in bias:
            axs[0].plot(r["binning"], r["mean"], "o", color="C0")
            axs[1].plot(r["binning"] - 0.05, r["noise_std_adu"], "o", color="C0", label="std")
            axs[1].plot(r["binning"] + 0.05, r["noise_mad_adu"], "s", color="C1", label="MAD")
        axs[0].set_ylabel("bias level of a 0 s frame [ADU]")
        axs[1].set_ylabel("read noise [ADU], one frame")
        handles, labels = axs[1].get_legend_handles_labels()
        axs[1].legend(dict(zip(labels, handles, strict=True)).values(), dict.fromkeys(labels))
        for ax in axs:
            ax.set_xlabel("binning")
            ax.set_xticks(sorted({r["binning"] for r in bias}))
        grid(*axs)
        save(fig, "bias.png")

    if readout:
        fig, ax = plt.subplots(figsize=(5.5, 4))
        labels = [f"{r['binning']}x{r['binning']}\n{r['width']}x{r['height']}" for r in readout]
        ax.bar(labels, [r["exposure_s"] for r in readout], label="exposure + overhead (0 s)")
        ax.bar(labels, [r["readout_s"] for r in readout], bottom=[r["exposure_s"] for r in readout], label="readout")
        ax.set_ylabel("time per full frame [s]")
        ax.legend()
        grid(ax)
        save(fig, "readout.png")

    if temp or templog:
        fig, axs = plt.subplots(1, 3, figsize=(15, 4))
        if templog:
            t0 = templog[0]["time"]
            axs[0].plot(
                [(r["time"] - t0) / 60 for r in templog], [r["temp"] for r in templog], ".", ms=3, label="sensor"
            )
            targets = [(r["time"], r["target"]) for r in templog if r.get("target") is not None]
            axs[0].plot([(t - t0) / 60 for t, _ in targets], [v for _, v in targets], "-", alpha=0.5, label="setpoint")
            twin = axs[0].twinx()
            twin.plot([(r["time"] - t0) / 60 for r in templog], [r["power"] for r in templog], ".", ms=2, color="C3")
            twin.set_ylabel("cooler power (1 = full)", color="C3")
            axs[0].set_xlabel("time [min]")
            axs[0].set_ylabel("temperature [degC]")
            axs[0].legend()
        for e in sorted({r["exposure"] for r in temp}):
            rows = [r for r in temp if r["exposure"] == e]
            axs[1].plot([r["temp"] for r in rows], [r["dark_adu_per_s_mean"] for r in rows], "o-", label=f"{e:.0f} s")
            axs[2].plot([r["temp"] for r in rows], [r["bias_noise_adu"] for r in rows], "o-", label=f"{e:.0f} s")
        axs[1].set_xlabel("sensor temperature [degC]")
        axs[1].set_ylabel("dark signal, mean [ADU/s/pixel]")
        axs[2].set_xlabel("sensor temperature [degC]")
        axs[2].set_ylabel("read noise [ADU]")
        axs[1].legend()
        grid(*axs)
        save(fig, "temperature.png")

    if dark:
        fig, axs = plt.subplots(1, 2, figsize=(11, 4.2))
        first = [r for r in dark if not r["repeat"]]
        again = [r for r in dark if r["repeat"]]
        axs[0].plot([r["exposure"] for r in first], [r["mean"] for r in first], "o-", label="mean")
        axs[0].plot([r["exposure"] for r in first], [r["median"] for r in first], "s--", label="median")
        axs[0].plot(
            [r["exposure"] for r in again], [r["mean"] for r in again], "x", color="C3", label="repeat of the first"
        )
        axs[0].set_xscale("symlog", linthresh=0.5)
        axs[0].set_xlabel("exposure time [s]")
        axs[0].set_ylabel("level of dark frames [ADU]")
        axs[0].legend()
        rows = [r for r in first if "dark_adu_per_s_mean" in r]
        axs[1].plot([r["exposure"] for r in rows], [r["dark_adu_per_s_mean"] for r in rows], "o-")
        axs[1].set_xscale("log")
        axs[1].set_xlabel("exposure time [s]")
        axs[1].set_ylabel("(level - 0 s level) / exposure [ADU/s]")
        grid(*axs)
        save(fig, "dark.png")

    if history:
        fig, ax = plt.subplots(figsize=(9, 4.2))
        for e, color in zip(sorted({r["exposure"] for r in history}), ["C0", "C1", "C2"], strict=False):
            idx = [i for i, r in enumerate(history) if r["exposure"] == e]
            ax.plot(idx, [history[i]["mean"] for i in idx], "o", color=color, label=f"{e:g} s")
        ax.set_yscale("log")
        ax.set_xlabel("frame number")
        ax.set_ylabel("mean level of a dark frame [ADU]")
        ax.legend()
        grid(ax)
        save(fig, "history.png")

    if flat:
        fig, axs = plt.subplots(1, 2, figsize=(12, 4.5))
        for b in sorted({r["binning"] for r in flat}):
            rows = [r for r in flat if r["binning"] == b]
            good = [r for r in rows if r["sat_frac"] == 0 and 0 < r["signal_adu"] <= FIT_MAX_FRACTION * FULL_SCALE]
            (line,) = axs[0].loglog(
                [r["signal_adu"] for r in rows if r["sat_frac"] == 0],
                [r["variance_adu2"] for r in rows if r["sat_frac"] == 0],
                "o",
                label=f"binning {b}",
            )
            axs[1].semilogx(
                [r["signal_adu"] for r in rows], [r["nonlin_pct"] for r in rows], "o-", color=line.get_color()
            )
            for weighted, style in ((False, "-"), (True, "--")):
                fit = fit_gain(good, b, weighted=weighted)
                if fit is None:
                    continue
                xs = np.geomspace(min(r["signal_adu"] for r in good), max(r["signal_adu"] for r in good), 20)
                axs[0].loglog(
                    xs,
                    fit["adu_per_e"] * xs + fit["read_noise_adu"] ** 2,
                    style,
                    color=line.get_color(),
                    alpha=0.5,
                    label=f"{'weighted' if weighted else 'unweighted'}: {fit['e_per_adu']:.3f} e-/ADU",
                )
        axs[0].set_xlabel("signal [ADU]")
        axs[0].set_ylabel("noise variance of one frame [ADU^2]")
        axs[0].legend()
        axs[1].set_xlabel("signal [ADU]")
        axs[1].set_ylabel("deviation from linear in exposure time [%]")
        grid(*axs)
        save(fig, "flat.png")

    if short:
        fig, ax = plt.subplots(figsize=(8, 4.2))
        starts = [i for i, r in enumerate(short) if i == 0 or r["time"] - short[i - 1]["time"] > 600]
        for n, start in enumerate(starts):
            stop = starts[n + 1] if n + 1 < len(starts) else len(short)
            rows = short[start:stop]
            ax.plot(
                [r["exposure"] for r in rows],
                [r["effective_minus_requested_s"] * 1000 for r in rows],
                "o-",
                label=f"run {n + 1} ({datetime.fromtimestamp(rows[0]['time'], UTC):%H:%M} UTC)",
            )
        ax.set_xscale("symlog", linthresh=0.1)
        ax.set_ylim(-40, 40)
        ax.set_xlabel("requested exposure time [s]")
        ax.set_ylabel("effective - requested [ms]")
        ax.legend()
        grid(ax)
        save(fig, "short.png")

    if afterglow:
        fig, ax = plt.subplots(figsize=(8, 4.2))
        starts = [
            i for i, r in enumerate(afterglow) if i == 0 or r["since_light_s"] < afterglow[i - 1]["since_light_s"]
        ]
        for start, stop in zip(starts, [*starts[1:], len(afterglow)], strict=True):
            rows = afterglow[start:stop]
            ax.plot(
                [r["since_light_s"] for r in rows],
                [r["median"] - r["base"] for r in rows],
                "o-",
                ms=3,
                label=f"{rows[0]['run'].replace('_', ' ')}, {rows[0]['temp']:.0f} degC",
            )
        ax.set_yscale("symlog", linthresh=1.0)
        ax.set_xlabel("time since the last bright frame [s]")
        ax.set_ylabel("dark frame above the reference [ADU]")
        ax.legend()
        grid(ax)
        save(fig, "afterglow.png")

    written += export_csv(out.folder)
    for path in written:
        print(f"Wrote {path}")


def not_implemented(step: str) -> None:
    raise SystemExit(f"Step '{step}' is not implemented yet.")


def find_report_folder(root: Path) -> Path:
    """The single unit folder (``<model>/<serial number>``) below ``root`` that has a ``meta.json``."""
    folders = sorted(p.parent for p in root.glob("*/*/meta.json"))
    if len(folders) != 1:
        found = ", ".join(str(f) for f in folders) or "none"
        raise SystemExit(f"Expected exactly one camera folder in {root}, found: {found}. Use --folder.")
    return folders[0]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "step",
        choices=[
            "info",
            "bias",
            "readout",
            "temperature",
            "dark",
            "history",
            "flat",
            "short",
            "pixels",
            "mask",
            "afterglow",
            "cooling",
            "report",
        ],
    )
    parser.add_argument("--model", help="camera model, default from the driver")
    parser.add_argument("--serial", help="serial number, default from the driver")
    parser.add_argument("--out", default="characterization", help="root folder, results go to <out>/<model>/<serial>")
    parser.add_argument(
        "--folder", type=Path, help="unit folder for the report and mask steps, if there is more than one"
    )
    parser.add_argument("--roi", type=int, default=DEFAULT_ROI, help="side of the centered window in unbinned pixels")
    parser.add_argument(
        "--binnings",
        type=int,
        nargs="+",
        help=f"default: 1 2 3, only 1 for the flat step, {AFTERGLOW_BINNING} for afterglow (uses the first one given)",
    )
    parser.add_argument("--temperatures", type=int, nargs="+", default=TEMPERATURES)
    parser.add_argument("--exposure", type=float, default=BIAS_EXPOSURE_S, help="exposure time in s, bias step")
    parser.add_argument(
        "--exposures", type=float, nargs="+", default=DARK_EXPOSURES, help="dark times, temperature step"
    )
    parser.add_argument(
        "--target-temp",
        type=int,
        help=f"setpoint in degC, default: {DARK_TARGET_C} for the dark and history steps, {PIXEL_TARGET_C} for pixels "
        "and afterglow",
    )
    parser.add_argument("--ladder", type=float, nargs="+", default=DARK_LADDER, help="exposure times, dark step")
    parser.add_argument(
        "--short-exposures", type=float, nargs="+", default=SHORT_EXPOSURES_S, help="exposure times in s, short step"
    )
    parser.add_argument(
        "--pixel-exposures",
        type=float,
        nargs="+",
        default=PIXEL_EXPOSURES_S,
        help="dark times in s, pixels step; the mask step uses the shortest and the longest",
    )
    parser.add_argument("--frames", type=int, default=PIXEL_FRAMES, help="frames per stack, pixels step")
    parser.add_argument("--light", action="store_true", help="pixels step with the shutter open and a light source")
    parser.add_argument("--flip", action="store_true", help="mask step: flip in y, like the module with flip: True")
    args = parser.parse_args()
    if args.frames < 5:
        parser.error("--frames must be at least 5 for the noise of single pixels")

    if args.step == "report":
        # no camera needed, use the saved data
        make_report(Output(args.folder or find_report_folder(Path(args.out))))
        return
    if args.step == "mask":
        # no camera needed, use the saved stacks
        folder = args.folder or find_report_folder(Path(args.out))
        run_mask(Output(folder), args.binnings or BINNINGS, args.pixel_exposures, args.flip)
        return
    if args.step == "cooling":
        not_implemented(args.step)

    cam = Camera(args.roi)
    model = args.model or cam.model
    serial = args.serial or cam.serial
    if not serial:
        cam.close()
        parser.error("The camera does not report a serial number, give one with --serial")
    out = Output(Path(args.out) / model.replace(" ", "_") / serial)
    enabled, temp, setpoint, power = cam.cooling()
    meta = {
        "model": model,
        "serial": serial,
        "info": cam.info,
        "full_frame": cam.full_frame,
        "roi": cam.roi,
        "cooling": {"enabled": enabled, "temp": temp, "setpoint": setpoint, "power": power},
    }
    (out.folder / "meta.json").write_text(json.dumps(meta, indent=1, default=str))

    try:
        if args.step == "bias":
            run_bias(cam, out, args.binnings or BINNINGS, args.exposure)
        elif args.step == "readout":
            run_readout(cam, out, args.binnings or BINNINGS)
        elif args.step == "short":
            run_short(cam, out, args.short_exposures, SHORT_REFERENCE_S)
        elif args.step == "flat":
            run_flat(cam, out, args.binnings or [1])
        elif args.step == "dark":
            run_dark(cam, out, DARK_TARGET_C if args.target_temp is None else args.target_temp, args.ladder)
        elif args.step == "history":
            run_history(cam, out, DARK_TARGET_C if args.target_temp is None else args.target_temp, HISTORY_REPEATS)
        elif args.step == "temperature":
            run_temperature(cam, out, args.temperatures, args.exposures)
        elif args.step == "pixels":
            target = PIXEL_TARGET_C if args.target_temp is None else args.target_temp
            run_pixels(cam, out, target, args.binnings or BINNINGS, args.pixel_exposures, args.frames, args.light)
        elif args.step == "afterglow":
            target = PIXEL_TARGET_C if args.target_temp is None else args.target_temp
            run_afterglow(cam, out, target, (args.binnings or [AFTERGLOW_BINNING])[0])
    finally:
        cam.close()


if __name__ == "__main__":
    sys.exit(main())
