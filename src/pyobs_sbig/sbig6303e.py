import asyncio
import logging
from typing import Any

from pyobs.images import Image

from .sbigfiltercamera import SbigFilterCamera

log = logging.getLogger(__name__)

# gain [e-/ADU] and read noise [e-], measured on serial 050800532, see characterization/STL-6303
GAIN = {(1, 1): 1.46, (2, 2): 2.39, (3, 3): 2.37}
GAIN_BINNED = 2.3  # spec sheet, for other binnings
READ_NOISE = {(1, 1): 13.3, (2, 2): 17.7, (3, 3): 19.9}


class Sbig6303eCamera(SbigFilterCamera):
    """A pyobs module for SBIG6303e cameras.

    Writes ``DET-GAIN`` and ``DET-RON`` for the current binning, as measured on one STL-6303. A value in
    ``fits_headers`` replaces them for all binnings.
    """

    __module__ = "pyobs_sbig"

    async def _expose(self, exposure_time: float, open_shutter: bool, abort_event: asyncio.Event) -> Image:
        """Actually do the exposure, should be implemented by derived classes.

        Args:
            exposure_time: The requested exposure time in seconds.
            open_shutter: Whether or not to open the shutter.
            abort_event: Event that gets triggered when exposure should be aborted.

        Returns:
            The actual image.

        Raises:
            GrabImageError: If exposure was not successful.
        """

        # do exposure
        img = await SbigFilterCamera._expose(self, exposure_time, open_shutter, abort_event)

        # gain and read noise are different in binned images
        binning = self._binning
        img.header["DET-GAIN"] = (GAIN.get(binning, GAIN_BINNED), "Detector gain [e-/ADU]")
        if binning in READ_NOISE:
            img.header["DET-RON"] = (READ_NOISE[binning], "Detector readout noise [e-]")

        # finished
        return img

    async def init(self, **kwargs: Any) -> None:
        pass

    async def park(self, **kwargs: Any) -> None:
        pass

    async def stop_motion(self, device: str | None = None, **kwargs: Any) -> None:
        pass


__all__ = ["Sbig6303eCamera"]
