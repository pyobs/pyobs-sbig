"""Unit tests for the non-hardware logic in SbigCamera: constructor defaults, the
window/binning setters, and the _run_blocking/_run_blocking_or_raise wrappers.

Hardware I/O (establishing the link, exposing, reading out) is out of scope here.
"""

import asyncio
import threading
from unittest.mock import AsyncMock

import pytest
from pyobs.interfaces import IBinning, IWindow

from pyobs_sbig import SbigCamera


def test_constructor_defaults() -> None:
    camera = SbigCamera()
    assert camera._setpoint == -20
    assert camera._window == (0, 0, 0, 0)
    assert camera._binning == (1, 1)
    assert camera._full_frame == (0, 0, 0, 0)


@pytest.mark.asyncio
async def test_set_window() -> None:
    camera = SbigCamera()
    camera.comm.set_state = AsyncMock()  # type: ignore[method-assign]

    await camera.set_window(10, 20, 100, 200)

    assert camera._window == (10, 20, 100, 200)
    assert camera.comm.set_state.await_args is not None
    interface, state = camera.comm.set_state.await_args.args
    assert interface is IWindow
    assert (state.x, state.y, state.width, state.height) == (10, 20, 100, 200)


@pytest.mark.asyncio
async def test_set_binning() -> None:
    camera = SbigCamera()
    camera.comm.set_state = AsyncMock()  # type: ignore[method-assign]

    await camera.set_binning(2, 3)

    assert camera._binning == (2, 3)
    assert camera.comm.set_state.await_args is not None
    interface, state = camera.comm.set_state.await_args.args
    assert interface is IBinning
    assert (state.x, state.y) == (2, 3)


@pytest.mark.asyncio
async def test_full_reset_restores_cooling() -> None:
    camera = SbigCamera(setpoint=-15.0)
    camera.reset = AsyncMock()  # type: ignore[method-assign]
    camera.set_cooling = AsyncMock()  # type: ignore[method-assign]

    await camera.full_reset()

    camera.reset.assert_awaited_once()
    camera.set_cooling.assert_awaited_once_with(True, -15.0)


@pytest.mark.asyncio
async def test_run_blocking_runs_func_and_returns_true() -> None:
    ran: list[bool] = []

    def fast() -> None:
        ran.append(True)

    assert await SbigCamera._run_blocking(fast) is True
    assert ran == [True]


@pytest.mark.asyncio
async def test_run_blocking_times_out() -> None:
    done = threading.Event()

    def slow() -> None:
        done.wait()

    assert await SbigCamera._run_blocking(slow, timeout=0.01) is False
    done.set()
    await asyncio.sleep(0.05)


@pytest.mark.asyncio
async def test_run_blocking_ignores_a_call_that_returns_after_the_timeout() -> None:
    errors: list[dict[str, object]] = []
    asyncio.get_running_loop().set_exception_handler(lambda loop, context: errors.append(context))
    release = threading.Event()

    def slow() -> None:
        release.wait()

    assert await SbigCamera._run_blocking(slow, timeout=0.01) is False
    release.set()
    await asyncio.sleep(0.05)
    assert errors == []


@pytest.mark.asyncio
async def test_exposure_that_never_finishes_stops_polling(monkeypatch: pytest.MonkeyPatch) -> None:
    from unittest.mock import MagicMock

    from pyobs_sbig import sbigcamera

    monkeypatch.setattr(sbigcamera, "_EXPOSURE_WAIT_MARGIN", 0.1)
    camera = SbigCamera()
    camera._cam = MagicMock()
    camera._cam.has_exposure_finished.return_value = False
    camera._img = MagicMock()
    with pytest.raises(TimeoutError):
        await camera._expose(0.0, False, asyncio.Event())
    await asyncio.sleep(0.1)
    polls = camera._cam.has_exposure_finished.call_count
    assert polls > 0
    await asyncio.sleep(0.1)
    assert camera._cam.has_exposure_finished.call_count == polls
    assert not camera._lock_cam.locked()
    camera._cam.end_exposure.assert_called_once()  # closes the shutter


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [None, ValueError("no answer")])
async def test_abort_ends_the_exposure_on_the_camera(error: Exception | None, caplog: pytest.LogCaptureFixture) -> None:
    from unittest.mock import MagicMock

    from pyobs.utils import exceptions as exc

    camera = SbigCamera()
    camera._cam = MagicMock()
    camera._cam.has_exposure_finished.return_value = False
    camera._cam.end_exposure.side_effect = error
    camera._img = MagicMock()
    abort = asyncio.Event()
    task = asyncio.create_task(camera._expose(60.0, True, abort))
    await asyncio.sleep(0.1)
    camera._cam.end_exposure.assert_not_called()
    abort.set()
    with pytest.raises(exc.AbortedError):
        await asyncio.wait_for(task, 2)
    camera._cam.end_exposure.assert_called_once()
    camera._cam.readout.assert_not_called()
    assert ("shutter may still be open" in caplog.text) is (error is not None)
    assert not camera._lock_cam.locked()


@pytest.mark.asyncio
async def test_run_blocking_or_raise_returns_value() -> None:
    camera = SbigCamera()
    assert await camera._run_blocking_or_raise(lambda: 42) == 42


@pytest.mark.asyncio
async def test_run_blocking_or_raise_reraises() -> None:
    camera = SbigCamera()

    def boom() -> int:
        raise ValueError("boom")

    with pytest.raises(ValueError):
        await camera._run_blocking_or_raise(boom)


def make_cooling_camera(temp: float = -9.5, setpoint: float = -10.0, enabled: bool = True) -> SbigCamera:
    """Camera with a fake SBIG driver whose sensor follows the setpoint."""
    from unittest.mock import MagicMock

    camera = SbigCamera()
    camera.comm.set_state = AsyncMock()  # type: ignore[method-assign]
    state = {"enabled": enabled, "setpoint": setpoint, "temp": temp}

    def set_cooling(on: bool, value: float) -> None:
        state["enabled"], state["setpoint"] = on, value
        if on:
            state["temp"] = value + 0.5

    cam = MagicMock()
    cam.set_cooling.side_effect = set_cooling
    cam.get_cooling.side_effect = lambda: (state["enabled"], state["temp"], state["setpoint"], 0.3)
    camera._cam = cam
    return camera


@pytest.mark.asyncio
async def test_set_cooling_queues_ramp_without_touching_camera() -> None:
    camera = make_cooling_camera()

    await camera.set_cooling(True, -20.0)

    assert camera.cooling_ramping
    camera._cam.set_cooling.assert_not_called()  # type: ignore[attr-defined]


@pytest.mark.asyncio
async def test_ramp_steps_down_from_hardware_setpoint() -> None:
    camera = make_cooling_camera()
    await camera.set_cooling(True, -13.0)

    while camera.cooling_ramping:
        await camera._cooling_tick()

    calls = camera._cam.set_cooling.call_args_list  # type: ignore[attr-defined]
    assert [c.args for c in calls] == [(True, -11.0), (True, -12.0), (True, -13.0)]


@pytest.mark.asyncio
async def test_disable_warms_up_then_switches_off_with_off_value() -> None:
    camera = make_cooling_camera()
    await camera.set_cooling(False, 0.0)

    for _ in range(100):
        if not camera.cooling_ramping:
            break
        await camera._cooling_tick()

    calls = camera._cam.set_cooling.call_args_list  # type: ignore[attr-defined]
    assert calls[0].args == (True, -9.0)  # raised step by step first
    assert calls[-1].args == (False, 21.5)  # just above the sensor, which follows the setpoint to 20.5 degC
    assert not camera.cooling_ramping


@pytest.mark.asyncio
async def test_disable_with_warm_ambient_stays_above_sensor() -> None:
    camera = make_cooling_camera(temp=24.0, setpoint=20.0)  # still at the off temperature, but ambient is warmer
    await camera.set_cooling(False, 0.0)
    for _ in range(100):
        if not camera.cooling_ramping:
            break
        await camera._cooling_tick()

    calls = camera._cam.set_cooling.call_args_list  # type: ignore[attr-defined]
    assert calls[-1].args == (False, 25.0)  # not 20 degC, which would cool 4 K below ambient


@pytest.mark.asyncio
async def test_poll_cooling_logs_a_failure_once(caplog: pytest.LogCaptureFixture) -> None:
    import asyncio
    from unittest.mock import patch

    camera = make_cooling_camera()
    camera._cam.get_cooling.side_effect = RuntimeError("no camera")  # type: ignore[attr-defined]
    with patch("pyobs_sbig.sbigcamera.asyncio.sleep", AsyncMock(side_effect=[None, None, asyncio.CancelledError()])):
        with caplog.at_level("INFO"), pytest.raises(asyncio.CancelledError):
            await camera._poll_cooling()
    assert [r.levelname for r in caplog.records if "cooling status" in r.getMessage()] == ["WARNING"]
