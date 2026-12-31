"""The route being followed: loading, saving, and where the CMDR is along it. No UI in here."""
import csv
import math
import re

ROUNDED_COLUMNS = {'distance', 'distance to arrival', 'distance remaining', 'fuel left', 'fuel used'}
CARRIER_COLUMNS = {'icy ring', 'pristine', 'restock tritium'}


def _number(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _round_up(value):
    """Round up to 2 decimals for display. Text that is not a number is returned as is."""
    number = _number(value)
    if number is None:
        return '' if value is None else str(value)
    return f"{math.ceil(round(number * 100, 6)) / 100:.2f}"


def _is_yes(value):
    return str(value or '').strip().lower() in ('yes', 'true', '1', 'on', 'y')


class Waypoint:
    """One row of a route. `data` holds every original column, keyed by lowercase name."""

    def __init__(self, data, system, jumps):
        self.data = data
        self.system = system
        self.jumps = jumps  # jumps needed to get here from the previous row
        self.position = None  # (x, y, z) right after plotting. Not saved

    def get(self, *columns):
        for column in columns:
            if self.data.get(column):
                return self.data[column]
        return ''

    @property
    def distance(self):
        return _number(self.get('distance to arrival', 'distance'))

    @property
    def distance_remaining(self):
        return _number(self.data.get('distance remaining'))

    @property
    def refuel(self):
        return _is_yes(self.data.get('refuel'))


class Route:
    """Ordered waypoints plus `offset`, the index of the next waypoint to fly to."""

    def __init__(self, columns=(), rows=()):
        self.columns = list(columns)
        self.offset = 0
        self.wandering = False    # far more jumps than flying straight there. Not saved
        self.jumps_saved_from = 0  # jumps of the neutron route this one replaced, or 0. Not saved
        names = {c.lower() for c in self.columns}
        if 'body name' in names:
            self.kind = 'roadtoriches'
        elif names & CARRIER_COLUMNS:
            self.kind = 'fleetcarrier'
        elif {'distance to arrival', 'neutron star', 'jumps'} <= names:
            self.kind = 'neutron'
        elif 'refuel' in names:
            self.kind = 'galaxy'
        else:
            self.kind = 'generic'

        self.waypoints = []
        one_jump_per_row = 'jumps' not in names
        system = ''
        for index, row in enumerate(rows):
            data = {}
            for column in self.columns:
                value = row.get(column)
                key = column.lower()
                data[key] = _round_up(value) if key in ROUNDED_COLUMNS else ('' if value is None else str(value))
            # Road to Riches lists several bodies under one system and only names it on the first row
            system = data.get('system name', '').strip() or system
            if not system:
                continue
            jumps = (1 if index else 0) if one_jump_per_row else int(_number(data.get('jumps')) or 0)
            self.waypoints.append(Waypoint(data, system, jumps))

    #   -- Loading and saving --

    @classmethod
    def from_records(cls, records):
        return cls(list(records[0]) if records else (), records)

    @classmethod
    def load(cls, path):
        """Read a Spansh CSV, an EDTS .txt, or Side-Kick's own saved route."""
        if path.lower().endswith('.txt'):
            return cls._load_edts(path)
        with open(path, 'r', encoding='utf-8-sig', newline='') as fh:
            reader = csv.DictReader(fh)
            columns = [c for c in reader.fieldnames or [] if c]
            if 'system name' not in (c.lower() for c in columns):
                raise ValueError("no 'System Name' column")
            return cls(columns, list(reader))

    @classmethod
    def _load_edts(cls, path):
        records = []
        with open(path, 'r', encoding='utf-8', errors='replace') as fh:
            for line in fh:
                match = re.search(r'(\d+) jump', line)
                if not line.lstrip().startswith('===') or not match:
                    continue
                jumps = int(match.group(1))
                for system in line[line.find('>') + 1:].split(','):
                    records.append({'System Name': system.strip(), 'Jumps': jumps})
                    jumps = 1
        return cls.from_records(records)

    def save(self, path):
        with open(path, 'w', encoding='utf-8-sig', newline='') as fh:
            writer = csv.writer(fh)
            writer.writerow(self.columns)
            for w in self.waypoints:
                writer.writerow([w.data.get(c.lower(), '') for c in self.columns])

    def remove_systems(self, names):
        """Take these systems (lowercase names) out of the route, and return the ones that were in it.

        The first and last system always stay. The leg after a gap gets the jumps and distance of the one before it.
        """
        ends = {w.system.lower() for w in self.waypoints[:1] + self.waypoints[-1:]}
        names = set(names) - ends
        kept, removed, jumps, distance = [], [], 0, 0
        for w in self.waypoints:
            if w.system.lower() in names:
                if w.system not in removed:
                    removed.append(w.system)
                jumps += w.jumps
                distance += w.distance or 0
                continue
            if jumps and 'jumps' in w.data:
                w.jumps += jumps
                w.data['jumps'] = str(w.jumps)
            if distance:
                column = 'distance to arrival' if 'distance to arrival' in w.data else 'distance'
                w.data[column] = _round_up(distance + (w.distance or 0))
            jumps = distance = 0
            kept.append(w)
        self.waypoints = kept
        self.set_offset(self.offset)
        return removed

    def replace_leg(self, index, leg):
        """Fly to waypoint `index` by way of `leg`, a route from the waypoint before it. Returns the rows it took."""
        end = self.waypoints[index]
        for column in leg.columns:
            if column not in self.columns:
                self.columns.append(column)
                for w in self.waypoints:
                    w.data[column.lower()] = ''
        between, last = leg.waypoints[1:-1], leg.waypoints[-1]
        for w in between:  # Counted to the end of the leg, not to the destination
            w.data['distance remaining'] = _round_up((w.distance_remaining or 0) + (end.distance_remaining or 0))
        start = self.waypoints[index - 1]
        if leg.waypoints[0].refuel:
            start.data['refuel'] = 'Yes'
        for column in ('jumps', 'distance to arrival', 'refuel'):
            end.data[column] = last.data.get(column, '')
        end.jumps = last.jumps
        self.waypoints[index:index] = between
        return len(between) + 1

    #   -- Position --

    def __len__(self):
        return len(self.waypoints)

    @property
    def current(self):
        """The waypoint to fly to next, or None without a route."""
        return self.waypoints[self.offset] if self.waypoints else None

    @property
    def at_last_waypoint(self):
        return self._next_system_index(self.offset) == self.offset

    @property
    def jumps_left(self):
        return sum(w.jumps for w in self.waypoints[self.offset:])

    def wanders(self, range_ly):
        """Whether this takes far more jumps than flying straight there with `range_ly` jumps.

        Spansh's Neutron Plotter can do that near permit-locked regions. Only known right after plotting.
        """
        if not self.waypoints or range_ly <= 0:
            return False
        start, end = self.waypoints[0].position, self.waypoints[-1].position
        if not start or not end:
            return False
        return sum(w.jumps for w in self.waypoints) > math.ceil(math.dist(start, end) / range_ly) * 1.25 + 2

    def set_offset(self, offset):
        self.offset = max(0, min(offset, len(self) - 1))

    def _next_system_index(self, index, step=1):
        """Index of the nearest row with a different system. Stays at the end when there is none."""
        found = index
        while 0 <= found + step < len(self):
            found += step
            if self.waypoints[found].system != self.waypoints[index].system:
                return found
        return index

    def move(self, step):
        """Step to the next (1) or previous (-1) system."""
        self.offset = self._next_system_index(self.offset, step)
        # Going back lands on the last body of the previous system; show it from its first row
        while self.offset and self.waypoints[self.offset - 1].system == self.waypoints[self.offset].system:
            self.offset -= 1

    def arrived_at(self, system):
        """Advance past `system` if it is the next waypoint or a later one. True when the route moved."""
        for index in range(self.offset, len(self)):
            if self.waypoints[index].system.lower() == str(system or '').lower():
                before, self.offset = self.offset, self._next_system_index(index)
                return self.offset != before
        return False

    #   -- Fuel --

    def fuel_stops(self):
        """Lowercase names of the systems where the route says to refuel."""
        stops = {w.system.lower() for w in self.waypoints if w.refuel}
        if self.kind == 'neutron' and 'Refuel' in self.columns:  # Exact route: also top up at both ends
            stops |= {self.waypoints[0].system.lower(), self.waypoints[-1].system.lower()}
        return stops

    def jumps_to_fuel_stop(self):
        """Jumps until the next refuel stop, or None when the route has none ahead."""
        jumps = 0
        for w in self.waypoints[self.offset:]:
            jumps += w.jumps
            if w.refuel:
                return jumps
        return None

    #   -- Public API --

    def legacy_rows(self):
        """Rows as plain lists, in the layouts other plugins already get from sidekick.api."""
        layouts = {
            'neutron': ('distance to arrival', 'distance remaining', 'jumps'),
            'fleetcarrier': ('distance', 'distance remaining', 'tritium in tank', 'tritium in market', 'fuel used',
                             'icy ring', 'pristine', 'restock tritium'),
            'galaxy': ('refuel', 'distance', 'distance remaining', 'fuel left', 'fuel used'),
        }
        columns = layouts.get(self.kind, ('jumps',))
        return [[w.system] + [w.get(c, 'distance to arrival') if c == 'distance' else w.data.get(c, '')
                              for c in columns] for w in self.waypoints]
