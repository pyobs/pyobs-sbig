"""Tests for the driver binding that need no camera: error messages, and the lock around driver calls."""

import threading
import time
from collections.abc import Callable
from typing import Any

import pytest

from pyobs_sbig import sbigudrv  # type: ignore


@pytest.fixture(scope="module")
def cam() -> Any:
    """Shared, because the driver takes seconds to look for a camera and allows only a few instances."""
    return sbigudrv.SBIGCam()


@pytest.mark.parametrize(
    "call",
    [
        lambda cam: cam.has_exposure_finished(),
        lambda cam: cam.end_exposure(),
        lambda cam: cam.get_cooling(),
        lambda cam: cam.temperature,
        lambda cam: cam.start_exposure(sbigudrv.SBIGImg(), False),
    ],
)
def test_error_has_the_message_of_the_driver(cam: Any, call: Callable[[Any], Any]) -> None:
    with pytest.raises(ValueError, match="Device not Open") as e:
        call(cam)
    assert "b'" not in str(e.value)


def test_lock_lets_one_thread_in_at_a_time() -> None:
    lock = sbigudrv.DriverLock()
    inside, overlaps = [0], []

    def work() -> None:
        for _ in range(20):
            with lock:
                inside[0] += 1
                overlaps.append(inside[0])
                time.sleep(0.001)
                inside[0] -= 1

    threads = [threading.Thread(target=work) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert overlaps == [1] * 80


def test_lock_gives_up_on_a_hung_call(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sbigudrv, "DRIVER_LOCK_TIMEOUT", 0.05)
    lock = sbigudrv.DriverLock()
    with lock:  # a call that does not return
        with pytest.raises(TimeoutError, match="still busy"):
            with lock:
                pass
    with lock:  # free again after it did
        pass


def test_lock_is_released_after_an_error(cam: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sbigudrv, "DRIVER_LOCK_TIMEOUT", 0.05)
    for _ in range(2):
        with pytest.raises(ValueError, match="Device not Open"):
            cam.get_cooling()


def test_error_without_a_message_has_the_number() -> None:
    cam = sbigudrv.SBIGCam()
    cam.close()  # a closed driver has no messages either
    with pytest.raises(ValueError, match=r"SBIG driver error \d+$"):
        cam.get_cooling()
