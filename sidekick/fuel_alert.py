"""Low-fuel 'Scoop Fuel Now' warning shown through EDMC Modern Overlay, with a sound.

Driven by the Status.json (dashboard_entry) fuel readings. The warning fires when the
main tank drops below FUEL_WARN_PERCENT of capacity while flying (not docked/landed),
and it is suppressed while fuel is rising (already scooping).
"""
import logging
import os
import sys
import threading
import time

logger = logging.getLogger('EDMC.GalaxyGPS.fuel')

# ---- Tunables -----------------------------------------------------------------
ENABLED = True
FUEL_WARN_PERCENT = 25          # warn when main tank is below this % of capacity
DISPLAY_SECONDS = 10            # how long the banner stays on screen
REPEAT_SECONDS = 20             # minimum gap between warnings while still low
MESSAGE_TEXT = "SCOOP FUEL NOW"
MESSAGE_COLOR = "#ff3030"
MESSAGE_SIZE = "huge"
# Optional custom sound (.wav). Leave None to use the Windows 'Exclamation' sound.
SOUND_FILE = r"C:\Users\mrjon\Downloads\lowfuel.mp3"
# -------------------------------------------------------------------------------

FLAG_DOCKED = 0x1
FLAG_LANDED = 0x2
MESSAGE_ID = "galaxygps-scoop-alert"
GROUP_PREFIX = "galaxygps-scoop-"

_overlay = None
_overlay_failed = False
_grouping_done = False


def _get_overlay():
    """Lazily create the Modern Overlay client. Returns None if the overlay is unavailable."""
    global _overlay, _overlay_failed, _grouping_done
    if _overlay is not None or _overlay_failed:
        return _overlay
    try:
        from EDMCOverlay import edmcoverlay  # type: ignore
        _overlay = edmcoverlay.Overlay()
    except Exception as e:
        _overlay_failed = True
        logger.warning(f"EDMC Modern Overlay not available, scoop warning will be sound-only: {e}")
        return None
    if not _grouping_done:
        _grouping_done = True
        try:
            from overlay_plugin.overlay_api import define_plugin_group  # type: ignore
            define_plugin_group(
                plugin_group="GalaxyGPS",
                id_prefix_group="scoop-alert",
                id_prefixes=[GROUP_PREFIX],
                id_prefix_group_anchor="center",
                payload_justification="center",
            )
        except Exception as e:
            logger.debug(f"Could not register overlay grouping (banner may not be centered): {e}")
    return _overlay


def _play_mp3(path):
    """Play an MP3 through Windows' built-in media interface (winsound only plays WAV files)."""
    import ctypes
    mci = ctypes.windll.winmm.mciSendStringW
    mci('close galaxygps_alert', None, 0, None)
    if mci(f'open "{path}" type mpegvideo alias galaxygps_alert', None, 0, None) != 0:
        raise RuntimeError(f"could not open {path}")
    mci('play galaxygps_alert from 0', None, 0, None)


def _play_sound():
    if sys.platform != 'win32':
        return
    try:
        if SOUND_FILE and os.path.isfile(SOUND_FILE):
            if SOUND_FILE.lower().endswith('.mp3'):
                _play_mp3(SOUND_FILE)
                return
            import winsound  # type: ignore
            winsound.PlaySound(SOUND_FILE, winsound.SND_FILENAME | winsound.SND_ASYNC)
            return
        import winsound  # type: ignore
        winsound.PlaySound('SystemExclamation', winsound.SND_ALIAS | winsound.SND_ASYNC)
    except Exception as e:
        logger.debug(f"Could not play scoop alert sound: {e}")


def _show_banner():
    overlay = _get_overlay()
    if overlay is None:
        return
    try:
        overlay.send_message(
            MESSAGE_ID,
            MESSAGE_TEXT,
            MESSAGE_COLOR,
            640,   # horizontal midpoint of the 1280px legacy canvas
            440,   # roughly vertical middle of the 960px legacy canvas (top edge was cut off)
            ttl=DISPLAY_SECONDS,
            size=MESSAGE_SIZE,
        )
    except Exception as e:
        logger.debug(f"Failed to send scoop alert to overlay: {e}")


# Scoopable main-sequence star classes. Neutron, black hole, white dwarf and other remnants are not scoopable.
SCOOPABLE_STAR_CLASSES = {'O', 'B', 'A', 'F', 'G', 'K', 'M', 'L', 'T', 'Y', 'TTS', 'AeBe'}


class FuelAlert:
    def __init__(self, get_capacity, fuel_stop_systems=lambda: set()):
        """get_capacity: main tank capacity in tons, or None.
        fuel_stop_systems: callable returning the lowercase names of the active route's fuel stops (empty if no route)."""
        self._get_capacity = get_capacity
        self._fuel_stop_systems = fuel_stop_systems
        self._last_fuel = None
        self._last_warn = 0.0
        self._lock = threading.Lock()
        self._system = None
        self._star_class = None

    def on_location(self, system_name, star_class):
        """Called on FSDJump / Location / SupercruiseExit with the system's primary star class (may be missing)."""
        self._system = system_name
        self._star_class = star_class

    def _has_scoopable_star(self):
        # Unknown star class: keep the warning, since the journal did not say otherwise.
        if not self._star_class:
            return True
        return str(self._star_class) in SCOOPABLE_STAR_CLASSES

    def on_status(self, entry):
        if not ENABLED or not isinstance(entry, dict):
            return
        # Only warn when the CMDR is at one of the active route's fuel stops
        stops = self._fuel_stop_systems()
        if not stops or not self._system or self._system.lower() not in stops:
            return
        fuel = (entry.get('Fuel') or {}).get('FuelMain')
        if fuel is None:
            return
        flags = entry.get('Flags', 0) or 0
        capacity = self._get_capacity()
        with self._lock:
            previous = self._last_fuel
            self._last_fuel = fuel
            if not capacity:
                return
            if flags & (FLAG_DOCKED | FLAG_LANDED):
                return
            if not self._has_scoopable_star():
                return  # Nothing to scoop here, so don't tell the CMDR to scoop
            if fuel >= capacity * FUEL_WARN_PERCENT / 100.0:
                return
            if previous is not None and fuel > previous:
                return  # tank is rising, we are scooping
            now = time.monotonic()
            if now - self._last_warn < REPEAT_SECONDS:
                return
            self._last_warn = now
        logger.info(f"Low fuel ({fuel:.1f}/{capacity:.0f} t): showing scoop warning")
        _show_banner()
        _play_sound()
