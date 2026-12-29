# distutils: language = c++
import threading
from enum import Enum
from contextlib import contextmanager
from typing import Tuple

import numpy as np
cimport numpy as np
np.import_array()

from libcpp.string cimport string
from .sbigudrv cimport *


class FilterWheelModel(Enum):
    UNKNOWN = CFW_MODEL_SELECT.CFWSEL_UNKNOWN
    CFW2 = CFW_MODEL_SELECT.CFWSEL_CFW2
    CFW5 = CFW_MODEL_SELECT.CFWSEL_CFW5
    CFW8 = CFW_MODEL_SELECT.CFWSEL_CFW8
    CFWL = CFW_MODEL_SELECT.CFWSEL_CFWL
    CFW402 = CFW_MODEL_SELECT.CFWSEL_CFW402
    AUTO = CFW_MODEL_SELECT.CFWSEL_AUTO
    CFW6A = CFW_MODEL_SELECT.CFWSEL_CFW6A
    CFW10 = CFW_MODEL_SELECT.CFWSEL_CFW10
    CFW10_SERIAL = CFW_MODEL_SELECT.CFWSEL_CFW10_SERIAL
    CFW9 = CFW_MODEL_SELECT.CFWSEL_CFW9
    CFWL8 = CFW_MODEL_SELECT.CFWSEL_CFWL8
    CFWL8G = CFW_MODEL_SELECT.CFWSEL_CFWL8G
    CFW1603 = CFW_MODEL_SELECT.CFWSEL_CFW1603
    FW5_STX = CFW_MODEL_SELECT.CFWSEL_FW5_STX
    FW5_8300 = CFW_MODEL_SELECT.CFWSEL_FW5_8300
    FW8_8300 = CFW_MODEL_SELECT.CFWSEL_FW8_8300
    FW7_STX = CFW_MODEL_SELECT.CFWSEL_FW7_STX
    FW8_STT = CFW_MODEL_SELECT.CFWSEL_FW8_STT


class FilterWheelComPort(Enum):
    COM1 = CFW_COM_PORT.CFWPORT_COM1
    COM2 = CFW_COM_PORT.CFWPORT_COM2
    COM3 = CFW_COM_PORT.CFWPORT_COM3
    COM4 = CFW_COM_PORT.CFWPORT_COM4


class FilterWheelPosition(Enum):
    UNKNOWN = CFW_POSITION.CFWP_UNKNOWN
    CFWP_1 = CFW_POSITION.CFWP_1
    CFWP_2 = CFW_POSITION.CFWP_2
    CFWP_3 = CFW_POSITION.CFWP_3
    CFWP_4 = CFW_POSITION.CFWP_4
    CFWP_5 = CFW_POSITION.CFWP_5
    CFWP_6 = CFW_POSITION.CFWP_6
    CFWP_7 = CFW_POSITION.CFWP_7
    CFWP_8 = CFW_POSITION.CFWP_8
    CFWP_9 = CFW_POSITION.CFWP_9
    CFWP_10 = CFW_POSITION.CFWP_10


class FilterWheelStatus(Enum):
    UNKNOWN = CFW_STATUS.CFWS_UNKNOWN
    IDLE = CFW_STATUS.CFWS_IDLE
    BUSY = CFW_STATUS.CFWS_BUSY


class ActiveSensor(Enum):
    IMAGING = CCD_REQUEST.CCD_IMAGING
    TRACKING = CCD_REQUEST.CCD_TRACKING
    EXT_TRACKING = CCD_REQUEST.CCD_EXT_TRACKING


cdef class SBIGImg:
    cdef CSBIGImg* obj

    def __cinit__(self):
        self.obj = new CSBIGImg()

    def __dealloc__(self):
        if self.obj != NULL:
            del self.obj

    @property
    def image_can_close(self) -> bool:
        return self.obj.GetImageCanClose()

    @image_can_close.setter
    def image_can_close(self, can_do: bool):
        self.obj.SetImageCanClose(can_do)

    @property
    def data(self):
        # get image dimensions
        width, height = self.obj.GetWidth(), self.obj.GetHeight()

        # create a C array to describe the shape of the ndarray
        cdef np.npy_intp shape[1]
        shape[0] = <np.npy_intp>(width * height)

        # Use the PyArray_SimpleNewFromData function from numpy to create a
        # new Python object pointing to the existing data
        arr = np.PyArray_SimpleNewFromData(1, shape, np.NPY_USHORT, <void *>self.obj.GetImagePointer())

        # reshape it to 2D
        return arr.reshape(height, width)


# Seconds to wait for another call into the driver. Longer than any healthy call: a full readout of an STL-6303 takes 17 s.
DRIVER_LOCK_TIMEOUT = 60.0


class DriverLock:
    """Lets only one thread at a time into the driver, and gives up if a call in another thread never returns."""

    def __init__(self):
        self._lock = threading.Lock()

    def __enter__(self):
        if not self._lock.acquire(timeout=DRIVER_LOCK_TIMEOUT):
            raise TimeoutError(f"SBIG driver still busy with another call after {DRIVER_LOCK_TIMEOUT:.0f}s.")

    def __exit__(self, *args):
        self._lock.release()


cdef class SBIGCam:
    """Wrapper for CSBIGCam.

    Calls that talk to the driver release the GIL, so a slow or hung camera does not block other Python threads (like
    the event loop of the module). The driver is not reentrant, so they also take a lock.
    """

    cdef CSBIGCam* obj
    cdef object aborted
    cdef object lock

    def __cinit__(self):
        self.obj = new CSBIGCam(SBIG_DEVICE_TYPE.DEV_USB)

    def __init__(self):
        self.aborted = False
        self.lock = DriverLock()

    def __dealloc__(self):
        if self.obj != NULL:
            del self.obj

    cdef object _error(self, PAR_ERROR res, str prefix=""):
        # exception with the message of the driver, call it with the lock held
        message = self.obj.GetErrorString(res).decode(errors="replace")
        return ValueError(prefix + (message or f"SBIG driver error {res}"))

    def close(self):
        """Close the camera device and driver.

        The C++ destructor does this too (via __dealloc__), but closing explicitly lets callers
        release the link without waiting for the GC to collect the object.
        """
        cdef CSBIGCam* cam = self.obj
        with self.lock:
            with nogil:
                cam.CloseDevice()
                cam.CloseDriver()

    def establish_link(self):
        cdef CSBIGCam* cam = self.obj
        cdef PAR_ERROR res
        with self.lock:
            with nogil:
                res = cam.EstablishLink()
            if res != 0:
                raise self._error(res)

    @property
    def sensor(self) -> ActiveSensor:
        return ActiveSensor(self.obj.GetActiveCCD())

    @sensor.setter
    def sensor(self, camera: ActiveSensor):
        self.obj.SetActiveCCD(camera.value)

    @property
    def readout_mode(self):
        return self.obj.GetReadoutMode()

    @readout_mode.setter
    def readout_mode(self, rm):
        self.obj.SetReadoutMode(rm)

    @property
    def full_frame(self) -> Tuple[int, int, int, int]:
        # define width and height
        cdef int width = 0
        cdef int height = 0
        cdef CSBIGCam* cam = self.obj
        cdef PAR_ERROR res

        # call library
        with self.lock:
            with nogil:
                res = cam.GetFullFrame(width, height)
            if res != 0:
                raise self._error(res)
        return 0, 0, width, height

    @property
    def window(self):
        # define left, top, width and height
        cdef int left = 0
        cdef int top = 0
        cdef int width = 0
        cdef int height = 0

        # call library
        self.obj.GetSubFrame(left, top, width, height)
        return left, top, width, height

    @window.setter
    def window(self, wnd):
        # set window
        self.obj.SetSubFrame(wnd[0], wnd[1], wnd[2], wnd[3])

    @property
    def binning(self):
        # get readout mode
        mode = self.obj.GetReadoutMode()

        # return it
        # 0 = No binning, high resolution
        # 1 = 2x2 on-chip binning, medium resolution
        # 2 = 3x3 on-chip binning, low resolution (ST-7/8/etc/237 only)
        if mode in [0, 1, 2]:
            return mode + 1, mode + 1
        else:
            raise ValueError('Unknown readout mode.')

    @binning.setter
    def binning(self, binning):
        # check
        if binning[0] != binning[1] or binning[0] < 1 or binning[0] > 3:
            raise ValueError('Only 1x1, 2x2, and 3x3 binnings supported.')

        # set it
        self.obj.SetReadoutMode(binning[0] - 1)

    @property
    def exposure_time(self):
        return self.obj.GetExposureTime()

    @exposure_time.setter
    def exposure_time(self, exp):
        self.obj.SetExposureTime(exp)

    @property
    def temperature(self):
        cdef double temp = 0
        cdef CSBIGCam* cam = self.obj
        cdef PAR_ERROR res

        # get temp
        with self.lock:
            with nogil:
                res = cam.GetCCDTemperature(temp)
            if res != 0:
                raise self._error(res)
        return temp

    def set_cooling(self, enable: bool, setpoint: float):
        cdef CSBIGCam* cam = self.obj
        cdef MY_LOGICAL c_enable = enable
        cdef double c_setpoint = setpoint
        cdef PAR_ERROR res
        with self.lock:
            with nogil:
                res = cam.SetTemperatureRegulation(c_enable, c_setpoint)
            if res != 0:
                raise self._error(res)

    def get_cooling(self):
        # define vars
        cdef MY_LOGICAL enabled = 0
        cdef double temp = 0.
        cdef double setpoint = 0.
        cdef double power = 0.
        cdef CSBIGCam* cam = self.obj
        cdef PAR_ERROR res

        # get it
        with self.lock:
            with nogil:
                res = cam.QueryTemperatureStatus(enabled, temp, setpoint, power)
            if res != 0:
                raise self._error(res)
        return enabled == 1, temp, setpoint, power

    @property
    def camera_type(self) -> str:
        """Model of the linked camera, e.g. "ST-8"."""
        cdef CSBIGCam* cam = self.obj
        cdef string text
        with self.lock:
            with nogil:
                text = cam.GetCameraTypeString()
        return text.decode()

    @property
    def camera_info(self) -> dict:
        """Camera info as reported by the driver, e.g. "Camera Type", "Camera Name", "Firmware Version" and
        "Serial Number" (if the camera has one)."""
        cdef string text
        cdef CSBIGCam* cam = self.obj
        cdef PAR_ERROR res
        error = None

        # the driver stops at the first request the camera rejects, but keeps what it has collected until then (the
        # STF-8300 rejects a later one with "Bad Parameter"), so an error only counts if nothing was collected
        with self.lock:
            with nogil:
                res = cam.GetFormattedCameraInfo(text, 0)
            if res != 0:
                error = self._error(res)

        # lines are separated by \r, and each has the form "<key>:\t<value>"; the first is just a heading
        info = {}
        for line in text.decode(errors="replace").split("\r"):
            if ":" not in line:
                continue
            key, _, value = line.partition(":")
            if value.strip():
                info[key.strip()] = value.strip()
        if error is not None and not info:
            raise error
        return info

    def abort(self):
        # abort exposure
        self.aborted = True

    def was_aborted(self):
        return self.aborted

    def start_exposure(self, img: SBIGImg, shutter: bool):
        # define vars
        cdef CSBIGCam* cam = self.obj
        cdef CSBIGImg* c_img = img.obj
        cdef PAR_ERROR res

        # not aborted
        self.aborted = False

        # get mode and shutter command
        cdef SBIG_DARK_FRAME mode = SBIG_DARK_FRAME.SBDF_LIGHT_ONLY if shutter else SBIG_DARK_FRAME.SBDF_DARK_ONLY
        cdef SHUTTER_COMMAND shutter_cmd = (
            SHUTTER_COMMAND.SC_OPEN_SHUTTER if shutter else SHUTTER_COMMAND.SC_CLOSE_SHUTTER
        )

        with self.lock:
            # do setup
            with nogil:
                res = cam.GrabSetup(c_img, mode)
            if res != 0:
                raise self._error(res)

            # end current exposure, if any
            with nogil:
                res = cam.EndExposure()
            if res != 0:
                raise self._error(res)

            # start exposure
            with nogil:
                res = cam.StartExposure(shutter_cmd)
            if res != 0:
                raise self._error(res, "Could not start exposure: ")

    def has_exposure_finished(self):
        # define vars
        cdef MY_LOGICAL complete = 0
        cdef CSBIGCam* cam = self.obj
        cdef PAR_ERROR res

        # is complete?
        with self.lock:
            with nogil:
                res = cam.IsExposureComplete(complete)
            if res != 0:
                raise self._error(res, "Could not get exposure status: ")
        return complete != 0

    def end_exposure(self):
        cdef CSBIGCam* cam = self.obj
        cdef PAR_ERROR res
        with self.lock:
            with nogil:
                res = cam.EndExposure()
            if res != 0:
                raise self._error(res, "Could not end exposure: ")

    def readout(self, img: SBIGImg, shutter: bool):
        # get mode
        cdef SBIG_DARK_FRAME mode = SBIG_DARK_FRAME.SBDF_LIGHT_ONLY if shutter else SBIG_DARK_FRAME.SBDF_DARK_ONLY
        cdef CSBIGCam* cam = self.obj
        cdef CSBIGImg* c_img = img.obj
        cdef PAR_ERROR res

        # do readout
        with self.lock:
            with nogil:
                res = cam.Readout(c_img, mode)
            if res != 0:
                raise self._error(res)

    def set_filter_wheel(self, wheel: FilterWheelModel, com_port: FilterWheelComPort = FilterWheelComPort.COM1):
        cdef CSBIGCam* cam = self.obj
        cdef CFW_MODEL_SELECT c_wheel = wheel.value
        cdef CFW_COM_PORT c_port = com_port.value
        cdef PAR_ERROR res
        with self.lock:
            with nogil:
                res = cam.SetCFWModel(c_wheel, c_port)
            if res != 0:
                raise self._error(res)

    def set_filter(self, position: FilterWheelPosition):
        cdef CSBIGCam* cam = self.obj
        cdef CFW_POSITION c_position = position.value
        cdef PAR_ERROR res
        with self.lock:
            with nogil:
                res = cam.SetCFWPosition(c_position)
            if res != 0:
                raise self._error(res)

    def get_filter_position_and_status(self):
        # define vars
        cdef CFW_POSITION position = CFW_POSITION.CFWP_UNKNOWN
        cdef CFW_STATUS status = CFW_STATUS.CFWS_UNKNOWN
        cdef CSBIGCam* cam = self.obj
        cdef PAR_ERROR res

        # request from driver
        with self.lock:
            with nogil:
                res = cam.GetCFWPositionAndStatus(position, status)
            if res != 0:
                raise self._error(res)

        # parse it, since for whatever reason, position can be a value not defined in CFW_POSITION...
        try:
            pos = FilterWheelPosition(position)
        except ValueError:
            pos = FilterWheelPosition.UNKNOWN

        # return it
        return pos, FilterWheelStatus(status)
