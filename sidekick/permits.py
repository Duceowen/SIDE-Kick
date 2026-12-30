"""Permit-locked systems: which ones there are, and getting a route past them.

Spansh's Exact Plotter keeps out of locked regions such as Col 70 Sector, but it does stop at systems whose permit
can be earned. The Neutron Plotter only names the neutron stars, and the way between two can cross a locked region.

This can go online: call it from a worker thread.
"""
import json
import os
import time

from .log import logger

MAX_AGE = 7 * 24 * 3600  # seconds before the list is fetched again
NEAR_LEG = 25            # LY. Only visited systems are listed, so a locked region has more than it seems
MAX_DETOURS = 4          # legs plotted again per route, as each one takes a while


class LockedSystems:
    """The systems that need a permit, kept in a file between sessions."""

    def __init__(self, path, fetch):
        self.path = path
        self._fetch = fetch  # returns {name: (x, y, z, can the permit be earned)}, or raises

    def get(self):
        """{lowercase name: (x, y, z, can the permit be earned)}.

        An old list is better than none, so this only raises when there is no list at all.
        """
        saved, systems = self._load()
        if systems and 0 <= time.time() - saved < MAX_AGE:
            return systems
        try:
            systems = {name.lower(): place for name, place in self._fetch().items()}
        except Exception as e:
            if not systems:
                raise
            logger.warning(f"Could not update the permit list, using the old one: {e}")
            return systems
        try:
            # Written next to it first, so closing EDMC halfway can't leave half a list
            with open(self.path + '.new', 'w', encoding='utf-8') as fh:
                json.dump({'saved': time.time(), 'systems': systems}, fh)
            os.replace(self.path + '.new', self.path)
        except OSError as e:
            logger.warning(f"Could not save the permit list: {e}")
        return systems

    def _load(self):
        try:
            with open(self.path, encoding='utf-8') as fh:
                data = json.load(fh)
            return float(data['saved']), dict(data['systems'])
        except (OSError, ValueError, KeyError, TypeError):
            return 0, {}


def crosses_locked_region(start, end, locked):
    """Whether the straight line between two positions passes close to a locked region.

    Systems whose permit can be earned stand alone, and the Galaxy Map simply steps around those.
    """
    line = [b - a for a, b in zip(start, end)]
    length = sum(d * d for d in line)
    if not length:
        return False
    for x, y, z, earnable in locked.values():
        if earnable:
            continue
        offset = (x - start[0], y - start[1], z - start[2])
        along = sum(o * d for o, d in zip(offset, line)) / length
        if 0 < along < 1 and sum((o - along * d) ** 2 for o, d in zip(offset, line)) < NEAR_LEG ** 2:
            return True
    return False


def detour(route, locked, plot_leg):
    """Plot every leg that crosses a locked region again, jump by jump.

    plot_leg(waypoint, next_waypoint) returns a Route that keeps out of those regions.
    Returns (legs replaced, [(from, to)] of legs that are still a problem).
    """
    replaced, failed = 0, []
    index = 1
    while index < len(route):
        start, end = route.waypoints[index - 1], route.waypoints[index]
        if (end.jumps < 2 or not start.position or not end.position
                or not crosses_locked_region(start.position, end.position, locked)):
            index += 1
            continue
        leg = None
        if replaced + len(failed) < MAX_DETOURS:
            try:
                leg = plot_leg(start, end)
            except Exception as e:
                logger.warning(f"No way around the locked region from {start.system} to {end.system}: {e}")
        if leg:
            index += route.replace_leg(index, leg)
            replaced += 1
        else:
            failed.append((start.system, end.system))
            index += 1
    return replaced, failed
