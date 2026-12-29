"""Unit tests for the gain and read noise that Sbig6303eCamera writes, without hardware."""

import asyncio
from typing import Any

import numpy as np
import pytest
from pyobs.images import Image

from pyobs_sbig import Sbig6303eCamera, SbigFilterCamera


async def expose(monkeypatch: pytest.MonkeyPatch, binning: tuple[int, int], **kwargs: Any) -> Image:
    async def _expose(*args: Any) -> Image:
        return Image(np.zeros((2, 2)))

    monkeypatch.setattr(SbigFilterCamera, "_expose", _expose)
    camera = Sbig6303eCamera(filter_wheel="CFW10", **kwargs)
    camera._binning = binning
    return await camera._expose(1.0, True, asyncio.Event())


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "binning, gain, read_noise", [((1, 1), 1.46, 13.3), ((2, 2), 2.39, 17.7), ((3, 3), 2.37, 19.9)]
)
async def test_gain_and_read_noise(
    monkeypatch: pytest.MonkeyPatch, binning: tuple[int, int], gain: float, read_noise: float
) -> None:
    image = await expose(monkeypatch, binning)
    assert image.header["DET-GAIN"] == gain
    assert image.header["DET-RON"] == read_noise


@pytest.mark.asyncio
async def test_no_read_noise_for_unmeasured_binning(monkeypatch: pytest.MonkeyPatch) -> None:
    image = await expose(monkeypatch, (1, 2))
    assert image.header["DET-GAIN"] == 2.3
    assert "DET-RON" not in image.header
