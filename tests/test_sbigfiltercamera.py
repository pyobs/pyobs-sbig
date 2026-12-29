"""Unit tests for the non-hardware logic in SbigFilterCamera: filter-name mapping
and set_filter validation.

The SBIG Universal Driver is mocked out / not touched; only the name<->position
mapping and validation are exercised.
"""

import asyncio
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest
from pyobs.utils import exceptions as exc
from pyobs.utils.enums import MotionStatus

from pyobs_sbig import SbigFilterCamera


def test_constructor_threads_kwargs_cooperatively() -> None:
    """Locks in the cooperative-super()-chain conversion: SbigFilterCamera(MotionStatusMixin,
    SbigCamera, ...) used to call SbigCamera.__init__() then a separate, redundant
    MotionStatusMixin.__init__(self, **kwargs, motion_status_interfaces=[...]).

    Unlike the equivalent fix in pyobs-alpaca/pyobs-brot/pyobs-iagvt, there's no kwarg that
    demonstrates a "raises pre-fix, passes post-fix" regression here: motion_status_interfaces
    is the only kwarg MotionStatusMixin's chain needs and it's hardcoded at the call site, so a
    caller passing it explicitly collides (`got multiple values`) both before and after this fix
    rather than leaking. Every other kwarg these live configs set (filter_wheel, filter_names,
    setpoint, fits_headers, comm) is already consumed by SbigCamera's own chain and re-consumes
    cleanly on the old redundant second pass too. This test instead locks in that construction
    with a representative, live-config-shaped kwarg set succeeds and mixin state lands
    correctly -- the actual fix is a correctness/consistency cleanup, not a crash fix, for this
    particular class."""
    camera = SbigFilterCamera(
        filter_wheel="CFW10",
        setpoint=-15.0,
        fits_headers={"DET-PIXL": (0.0054, "Pixel size")},
        comm={"class": "pyobs.comm.dummy.DummyComm"},
    )
    assert camera.motion_status() == MotionStatus.UNKNOWN


def test_filter_names_default() -> None:
    camera = SbigFilterCamera(filter_wheel="CFW10")
    assert "UNKNOWN" in camera._filter_names.values()
    assert len(camera._filter_names) == 11  # 10 positions + UNKNOWN


def test_filter_names_custom() -> None:
    names = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"]
    camera = SbigFilterCamera(filter_wheel="CFW10", filter_names=names)
    assert set(names).issubset(set(camera._filter_names.values()))


@pytest.mark.asyncio
async def test_set_filter_unknown_name() -> None:
    camera = SbigFilterCamera(filter_wheel="CFW10")
    with pytest.raises(exc.InvalidArgumentError):
        await camera.set_filter("does-not-exist")


def make_filter_camera(moves: bool = True) -> SbigFilterCamera:
    """Camera with a fake filter wheel at the first position, which goes to a new position at once or never."""
    from pyobs_sbig.sbigudrv import FilterWheelPosition, FilterWheelStatus  # type: ignore

    camera = SbigFilterCamera(filter_wheel="CFW5", filter_names=["a", "b", "c", "d", "e"])
    camera.comm.set_state = AsyncMock()  # type: ignore[method-assign]
    camera.comm.send_event = AsyncMock()  # type: ignore[method-assign]
    camera._change_motion_status = AsyncMock()  # type: ignore[method-assign]
    wheel: dict[str, Any] = {"position": FilterWheelPosition.CFWP_1}
    cam = MagicMock()
    cam.get_filter_position_and_status.side_effect = lambda: (wheel["position"], FilterWheelStatus.IDLE)
    if moves:
        cam.set_filter.side_effect = lambda position: wheel.update(position=position)
    camera._cam = cam
    return camera


@pytest.mark.asyncio
@pytest.mark.parametrize("name, moves", [("a", 0), ("c", 1)])
async def test_set_filter_waits_for_the_camera(name: str, moves: int) -> None:
    camera = make_filter_camera()
    async with camera._lock_cam:  # an exposure or a readout is running
        task = asyncio.create_task(camera.set_filter(name))
        await asyncio.sleep(0.05)
        camera._cam.get_filter_position_and_status.assert_not_called()
        camera._change_motion_status.assert_not_called()  # type: ignore[attr-defined]
    await asyncio.wait_for(task, 2)
    assert camera._cam.set_filter.call_count == moves
    assert not camera._lock_cam.locked()


@pytest.mark.asyncio
async def test_filter_that_never_arrives_stops_polling(monkeypatch: pytest.MonkeyPatch) -> None:
    from pyobs_sbig import sbigfiltercamera

    monkeypatch.setattr(sbigfiltercamera, "_FILTER_WAIT_TIMEOUT", 0.05)
    camera = make_filter_camera(moves=False)
    with pytest.raises(TimeoutError):
        await camera.set_filter("c")
    await asyncio.sleep(0.25)
    polls = camera._cam.get_filter_position_and_status.call_count
    await asyncio.sleep(0.25)
    assert camera._cam.get_filter_position_and_status.call_count == polls
    assert not camera._lock_cam.locked()
