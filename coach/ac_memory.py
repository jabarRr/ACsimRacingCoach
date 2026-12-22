"""Reads Assetto Corsa's shared memory: RAM the game lets other programs read.

The game publishes three blocks ("pages"). Each class below describes the start
of one page, field by field in the game's order. The order matters: it is how
we know which bytes are the speed. Fields after the last one we need are left out.
"""
import ctypes
from ctypes import c_float, c_int, c_wchar, wintypes

from coach.messages import Sample, Session


class Physics(ctypes.Structure):
    """Changes constantly: pedals, speed, steering."""
    _pack_ = 4
    _fields_ = [
        ("packetId", c_int), ("gas", c_float), ("brake", c_float),
        ("fuel", c_float), ("gear", c_int), ("rpms", c_int),
        ("steerAngle", c_float), ("speedKmh", c_float),
    ]


class Graphics(ctypes.Structure):
    """Lap count, lap time and track position."""
    _pack_ = 4
    _fields_ = [
        ("packetId", c_int), ("status", c_int), ("session", c_int),
        ("currentTime", c_wchar * 15), ("lastTime", c_wchar * 15),
        ("bestTime", c_wchar * 15), ("split", c_wchar * 15),
        ("completedLaps", c_int), ("position", c_int),
        ("iCurrentTime", c_int), ("iLastTime", c_int), ("iBestTime", c_int),
        ("sessionTimeLeft", c_float), ("distanceTraveled", c_float),
        ("isInPit", c_int), ("currentSectorIndex", c_int),
        ("lastSectorTime", c_int), ("numberOfLaps", c_int),
        ("tyreCompound", c_wchar * 33), ("replayTimeMultiplier", c_float),
        ("normalizedCarPosition", c_float), ("carCoordinates", c_float * 3),
        ("penaltyTime", c_float), ("flag", c_int), ("idealLineOn", c_int),
        ("isInPitLane", c_int),
    ]


class Static(ctypes.Structure):
    """Fixed for a session: car, track and layout."""
    _pack_ = 4
    _fields_ = [
        ("smVersion", c_wchar * 15), ("acVersion", c_wchar * 15),
        ("numberOfSessions", c_int), ("numCars", c_int),
        ("carModel", c_wchar * 33), ("track", c_wchar * 33),
        ("playerName", c_wchar * 33), ("playerSurname", c_wchar * 33),
        ("playerNick", c_wchar * 33), ("sectorCount", c_int),
        ("maxTorque", c_float), ("maxPower", c_float), ("maxRpm", c_int),
        ("maxFuel", c_float), ("suspensionMaxTravel", c_float * 4),
        ("tyreRadius", c_float * 4), ("maxTurboBoost", c_float),
        ("deprecated1", c_float), ("deprecated2", c_float),
        ("penaltiesEnabled", c_int), ("aidFuelRate", c_float),
        ("aidTireRate", c_float), ("aidMechanicalDamage", c_float),
        ("aidAllowTyreBlankets", c_int), ("aidStability", c_float),
        ("aidAutoClutch", c_int), ("aidAutoBlip", c_int), ("hasDRS", c_int),
        ("hasERS", c_int), ("hasKERS", c_int), ("kersMaxJoules", c_float),
        ("engineBrakeSettingsCount", c_int), ("ersPowerControllerCount", c_int),
        ("trackSPlineLength", c_float), ("trackConfiguration", c_wchar * 33),
    ]


STATUS = {0: "off", 1: "replay", 2: "live", 3: "paused"}
FILE_MAP_READ = 0x0004

_kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
_kernel32.OpenFileMappingW.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR]
_kernel32.OpenFileMappingW.restype = wintypes.HANDLE
_kernel32.MapViewOfFile.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t]
_kernel32.MapViewOfFile.restype = ctypes.c_void_p
_kernel32.UnmapViewOfFile.argtypes = [ctypes.c_void_p]
_kernel32.CloseHandle.argtypes = [wintypes.HANDLE]


class GameNotRunning(Exception):
    pass


class Page:
    """One shared memory block, opened read-only.

    We open the block but never create it. Python's own mmap would create an
    empty one when the game is closed, which could get in the game's way.
    """

    def __init__(self, name, layout):
        self.layout = layout
        self.address = None
        self.handle = _kernel32.OpenFileMappingW(FILE_MAP_READ, False, name)
        if not self.handle:
            raise GameNotRunning(name)
        self.address = _kernel32.MapViewOfFile(
            self.handle, FILE_MAP_READ, 0, 0, ctypes.sizeof(layout))
        if not self.address:
            self.close()
            raise OSError(f"could not read shared memory {name}")

    def read(self):
        """Copy the page as it is right now."""
        return self.layout.from_buffer_copy(
            ctypes.string_at(self.address, ctypes.sizeof(self.layout)))

    def close(self):
        if self.address:
            _kernel32.UnmapViewOfFile(self.address)
            self.address = None
        if self.handle:
            _kernel32.CloseHandle(self.handle)
            self.handle = None


class Game:
    def __init__(self, prefix="Local\\acpmf_"):
        self.pages = []
        try:
            for name, layout in (("physics", Physics), ("graphics", Graphics),
                                 ("static", Static)):
                self.pages.append(Page(prefix + name, layout))
        except Exception:
            self.close()
            raise

    def read(self, t):
        """Return (packet number, session, sample) for this moment."""
        physics, graphics, static = (page.read() for page in self.pages)
        sample = Sample(
            t=round(t, 4),
            status=STATUS.get(graphics.status, "off"),
            lap=graphics.completedLaps,
            lap_time=graphics.iCurrentTime / 1000,
            position=graphics.normalizedCarPosition,
            speed=physics.speedKmh,
            throttle=physics.gas,
            brake=physics.brake,
            steer=physics.steerAngle,
            gear=physics.gear - 1,  # the game counts reverse as 0, neutral as 1
            in_pit=bool(graphics.isInPit or graphics.isInPitLane),
        )
        return physics.packetId, Session(
            static.carModel, static.track, static.trackConfiguration), sample

    def close(self):
        for page in self.pages:
            page.close()
        self.pages = []
