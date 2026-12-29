import asyncio
import logging
import threading
import time
from typing import Any

from pyobs.events import FilterChangedEvent
from pyobs.images import Image
from pyobs.interfaces import IFilters, IReady
from pyobs.interfaces.IFilters import FiltersCapabilities, FilterState
from pyobs.interfaces.IReady import ReadyState
from pyobs.mixins import MotionStatusMixin
from pyobs.utils import exceptions as exc
from pyobs.utils.enums import MotionStatus
from pyobs.utils.threads import LockWithAbort

from .sbigcamera import SbigCamera

log = logging.getLogger(__name__)

# the filter-wheel wait loop's own timeout, since a physical filter change can legitimately take
# longer than SbigCamera's default SDK-call timeout.
_FILTER_WAIT_TIMEOUT = 30.0


class SbigFilterCamera(SbigCamera, MotionStatusMixin, IFilters):
    """A pyobs module for SBIG cameras."""

    __module__ = "pyobs_sbig"

    def __init__(self, filter_wheel: str, filter_names: list[str] | None = None, **kwargs: Any):
        """Initializes a new SbigCamera.

        Args:
            filter_names: List of filter names.
        """
        super().__init__(motion_status_interfaces=["IFilters"], **kwargs)
        from .sbigudrv import FilterWheelModel, FilterWheelPosition  # type: ignore

        # filter wheel
        self.filter_wheel = FilterWheelModel[filter_wheel]

        # and filter names
        if filter_names is None:
            filter_names = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10"]
        positions = [p for p in FilterWheelPosition]
        self._filter_names = dict(zip(positions[1:], filter_names))
        self._filter_names[FilterWheelPosition.UNKNOWN] = "UNKNOWN"

        # allow to abort motion (filter wheel)
        self._lock_motion = asyncio.Lock()
        self._abort_motion = asyncio.Event()

        # current position
        self._position = FilterWheelPosition.UNKNOWN

    async def open(self) -> None:
        """Open module.

        Raises:
            ValueError: If cannot connect to camera or set filter wheel.
        """
        from .sbigudrv import FilterWheelModel

        # set filter wheel model
        if self.filter_wheel != FilterWheelModel.UNKNOWN:
            log.info("Initialising filter wheel...")

            def _set_wheel() -> None:
                try:
                    self._cam.set_filter_wheel(self.filter_wheel)
                except ValueError as e:
                    raise ValueError(f"Could not set filter wheel: {e}")

            await self._run_blocking_or_raise(_set_wheel)

        # open camera (connects to hardware, publishes IWindow/IBinning states)
        await SbigCamera.open(self)

        # init mixin — registers events and publishes initial IMotion state
        await MotionStatusMixin.open(self)

        # subscribe to events
        if self._comm:
            await self.comm.register_event(FilterChangedEvent)

        if self.filter_wheel != FilterWheelModel.UNKNOWN:
            # set motion status to positioned
            await self._change_motion_status(MotionStatus.POSITIONED, interface="IFilters")

            # publish filter capabilities
            filter_list = [name for name in self._filter_names.values() if name != "UNKNOWN"]
            await self.comm.set_capabilities(IFilters, FiltersCapabilities(filters=filter_list))

            # query and publish current filter position
            try:
                self._position, _ = await self._run_blocking_or_raise(self._cam.get_filter_position_and_status)
            except (ValueError, Exception):
                pass
            await self.comm.set_state(IFilters, FilterState(filter=self._filter_names[self._position]))

        # camera is ready once open
        await self.comm.set_state(IReady, ReadyState(ready=True))

    async def _expose(self, exposure_time: float, open_shutter: bool, abort_event: asyncio.Event) -> Image:
        """Actually do the exposure, should be implemented by derived classes.

        Args:
            exposure_time: The requested exposure time in seconds.
            open_shutter: Whether or not to open the shutter.
            abort_event: Event that gets triggered when exposure should be aborted.

        Returns:
            The actual image.

        Raises:
            pyobs.utils.exceptions.GrabImageError: If exposure was not successful.
        """
        from .sbigudrv import FilterWheelModel

        # do exposure
        img = await SbigCamera._expose(self, exposure_time, open_shutter, abort_event)

        # add filter to FITS headers
        if self.filter_wheel != FilterWheelModel.UNKNOWN:
            img.header["FILTER"] = (self._filter_names[self._position], "Current filter")

        # finished
        return img

    async def set_filter(self, filter_name: str, **kwargs: Any) -> None:
        """Set the current filter.

        Args:
            filter_name: Name of filter to set.

        Raises:
            InvalidArgumentError: If filter_name is unknown.
            NotImplementedError: If camera doesn't have a filter wheel.
        """
        from .sbigudrv import FilterWheelModel, FilterWheelStatus

        # do we have a filter wheel?
        if self.filter_wheel == FilterWheelModel.UNKNOWN:
            raise NotImplementedError

        # reverse dict and search for name
        filters = {y: x for x, y in self._filter_names.items()}
        if filter_name not in filters:
            raise exc.InvalidArgumentError(f"Unknown filter: {filter_name}")

        # the whole move holds the shared camera lock, so it can't overlap an exposure or a readout
        async with self._lock_cam:
            # there already?
            position, status = await self._run_blocking_or_raise(self._cam.get_filter_position_and_status)
            if position == filters[filter_name] and status == FilterWheelStatus.IDLE:
                log.info("Filter changed.")
                return

            # set status
            await self._change_motion_status(MotionStatus.SLEWING, interface="IFilters")

            async with LockWithAbort(self._lock_motion, self._abort_motion):
                # set it
                log.info("Changing filter to %s...", filter_name)
                target = filters[filter_name]

                def _set_filter() -> None:
                    self._cam.set_filter(target)

                await self._run_blocking_or_raise(_set_filter)

                # wait for it -- runs the whole poll loop as a single blocking call (see
                # SbigCamera._run_blocking), rather than polling get_filter_position_and_status()
                # every 100ms directly on the event loop
                given_up = threading.Event()

                def _wait() -> bool:
                    while True:
                        position, status = self._cam.get_filter_position_and_status()
                        if position == target and status == FilterWheelStatus.IDLE:
                            return False
                        if self._abort_motion.is_set() or given_up.is_set():
                            return True
                        time.sleep(0.1)

                try:
                    aborted = await self._run_blocking_or_raise(_wait, timeout=_FILTER_WAIT_TIMEOUT)
                finally:
                    given_up.set()  # after a timeout, the thread would poll the camera forever
                if aborted:
                    raise exc.AbortedError("Filter change aborted.")

                # update cached position and publish new state
                self._position = target
                log.info("Filter changed.")
                await self.comm.send_event(FilterChangedEvent(filter_name))
                await self.comm.set_state(IFilters, FilterState(filter=filter_name))

        # set status
        await self._change_motion_status(MotionStatus.POSITIONED, interface="IFilters")

    async def init(self, **kwargs: Any) -> None:
        """Initialize device.

        Raises:
            pyobs.utils.exceptions.InitError: If device could not be initialized.
        """
        pass

    async def park(self, **kwargs: Any) -> None:
        """Park device.

        Raises:
            pyobs.utils.exceptions.ParkError: If device could not be parked.
        """
        pass

    async def stop_motion(self, device: str | None = None, **kwargs: Any) -> None:
        """Stop the motion.

        Args:
            device: Name of device to stop, or None for all.
        """
        pass


__all__ = ["SbigFilterCamera"]
