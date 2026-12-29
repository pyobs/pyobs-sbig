"""Run the pixels, mask and afterglow steps of tools/characterize.py against a simulated camera."""

import importlib.util
import json
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest
from astropy.io import fits

SCRIPT = Path(__file__).parent.parent / "tools" / "characterize.py"
SHAPE = (256, 384)  # rows, columns
NOISE = 9.0
HOT = (30, 100)
OFFSET = (200, 50)
NOISY = (90, 300)
DEAD = (150, 200)
COLUMN = 250  # raised by less than the limit for single pixels, from COLUMN_START to the top
COLUMN_START = 128


@pytest.fixture(scope="module")
def char() -> ModuleType:
    spec = importlib.util.spec_from_file_location("characterize", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class FakeCamera:
    """Bias with a gradient, dark signal, vignetted light, and one defect of every kind."""

    def __init__(self) -> None:
        self.rng = np.random.default_rng(1)
        self.temp = 7.0
        self.on = False
        self.target = 20.0
        self.warmed_up = False

    def grab(self, exposure_s: float, shutter: bool, binning: int = 1, full: bool = False) -> np.ndarray:
        y, x = np.mgrid[: SHAPE[0], : SHAPE[1]]
        data = 1000.0 + 0.1 * x + 0.02 * exposure_s
        data[OFFSET] += 200.0
        data[HOT] += 5.0 * exposure_s
        data[COLUMN_START:, COLUMN] += 35.0
        if shutter:
            light = 20000.0 * exposure_s * (1 - 0.3 * ((x - 192) / 192) ** 2)
            light[DEAD] *= 0.5
            data = data + light
        noise = self.rng.normal(0, NOISE, SHAPE)
        noise[NOISY] *= 20
        return np.clip(data + noise, 0, 65535).astype(np.uint16)

    def temperature(self) -> float:
        return self.temp

    def power(self) -> float:
        return 0.5

    def cooler_on(self) -> bool:
        return self.on

    def setpoint(self) -> float:
        return self.target

    def set_cooler(self, on: bool, target: float | None = None) -> None:
        self.on = on
        if on and target is not None:
            self.target = self.temp = target
        self.warmed_up = not on


@pytest.fixture
def out(char: ModuleType, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.setattr(char.time, "sleep", lambda s: None)
    monkeypatch.setattr(char, "STABLE_TIME_S", 0.0)
    return char.Output(tmp_path)


def read_mask(out: Any) -> tuple[np.ndarray, fits.Header]:
    path = out.folder / "masks" / "bpm_bin1.fits.fz"
    return np.asarray(fits.getdata(path, "BPM")), fits.getheader(path, "BPM")


def test_dark_mask(char: ModuleType, out: Any) -> None:
    cam = FakeCamera()
    char.run_pixels(cam, out, -10, [1], [1.0, 300.0], 10, False)
    assert cam.warmed_up and cam.temp == 7.0
    char.run_mask(out, [1], [1.0, 300.0], False)
    mask, header = read_mask(out)
    assert mask.dtype == np.uint8 and mask.shape == SHAPE
    assert header["FLATS"] is False and header["XBINNING"] == 1
    for pixel in (HOT, OFFSET, NOISY):
        assert mask[pixel] == 1, pixel
    assert mask[COLUMN_START:, COLUMN].all()
    assert not mask[:COLUMN_START, COLUMN].any()
    assert mask[DEAD] == 0  # only visible with light
    assert mask.sum() <= SHAPE[0] - COLUMN_START + 5


def test_light_adds_pixels_with_wrong_response(char: ModuleType, out: Any) -> None:
    cam = FakeCamera()
    char.run_pixels(cam, out, -10, [1], [1.0, 300.0], 5, False)
    char.run_pixels(cam, out, -10, [1], [1.0, 300.0], 5, True)
    char.run_mask(out, [1], [1.0, 300.0], False)
    mask, header = read_mask(out)
    assert header["FLATS"] is True
    assert mask[DEAD] == 1
    assert json.loads((out.folder / "mask.jsonl").read_text())["bad_response"] <= 3


def test_flip_is_the_first_axis_like_in_the_module(char: ModuleType, out: Any) -> None:
    char.run_pixels(FakeCamera(), out, -10, [1], [1.0, 300.0], 5, False)
    char.run_mask(out, [1], [1.0, 300.0], False)
    plain, _ = read_mask(out)
    char.run_mask(out, [1], [1.0, 300.0], True)
    flipped, header = read_mask(out)
    assert header["FLIPX"] is True
    np.testing.assert_array_equal(flipped, plain[::-1])


def test_mask_without_stacks_writes_nothing(char: ModuleType, out: Any) -> None:
    char.run_mask(out, [1], [1.0, 300.0], False)
    assert not list((out.folder / "masks").iterdir())


class GlowingCamera(FakeCamera):
    """Keeps 1% of the last light and loses it with TAU seconds, on a clock that the exposures move forward."""

    TAU = 60.0
    CYCLE_S = 5.0

    def __init__(self) -> None:
        super().__init__()
        self.now = 1000.0
        self.glow = 0.0
        self.shutters: list[bool] = []

    def grab(self, exposure_s: float, shutter: bool, binning: int = 1, full: bool = False) -> np.ndarray:
        data = super().grab(exposure_s, shutter, binning, full)
        self.shutters.append(shutter)
        self.now += exposure_s + self.CYCLE_S
        if shutter:
            self.glow = 0.01 * float(np.median(data))
        else:
            self.glow *= np.exp(-(exposure_s + self.CYCLE_S) / self.TAU)
            data = (data + self.glow).astype(np.uint16)
        return data


def test_afterglow_fades(char: ModuleType, out: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    cam = GlowingCamera()
    monkeypatch.setattr(char.time, "time", lambda: cam.now)
    char.run_afterglow(cam, out, -10, 3)
    records = out.read("afterglow")
    reference = [r for r in records if r["since_light_s"] is None]
    assert len(reference) == char.AFTERGLOW_REFERENCES and records[: len(reference)] == reference
    assert not any(cam.shutters[: len(reference) + 1])  # no light before the reference frames
    for run, (_, duration) in char.AFTERGLOW_RUNS.items():
        rows = [r for r in records if r["run"] == run]
        excess = [r["median"] - r["base"] for r in rows]
        assert rows[0]["since_light_s"] == pytest.approx(15.0)
        assert rows[-1]["since_light_s"] >= duration
        assert excess[0] > 100
        assert excess[4] / excess[0] == pytest.approx(np.exp(-60 / cam.TAU), abs=0.05)
        assert abs(excess[-1]) < 3
    assert cam.warmed_up and cam.temp == 7.0
