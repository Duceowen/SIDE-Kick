"""Exact route plotting via Spansh's Galaxy Plotter, using the CMDR's current ship loadout.

The loadout comes from the latest 'Loadout' journal event (captured live by load.py,
or read from the newest journal file when EDMC started after the ship was loaded).
"""
import glob
import json
import logging
import os
import re
import time

import requests  # type: ignore

logger = logging.getLogger('EDMC.GalaxyGPS.exact')

GENERIC_ROUTE_URL = "https://spansh.co.uk/api/generic/route"
RESULTS_URL = "https://spansh.co.uk/api/results/{job}"

# Spansh's exact plotter can take 2-3 minutes for long routes.
MAX_WAIT_SECONDS = 240
POLL_INTERVAL_SECONDS = 2

APP_NAME = "GalaxyGPS"
APP_VERSION = "1"

# FSD data. The Spansh site computes its request fields from these tables.
# Overcharge (SCO) drives: values copied from the site's JavaScript module table.
SCO_FSD_TABLE = {
    'int_hyperdrive_overcharge_size8_class1': dict(optmass=2800, maxfuel=13.6, fuelmul=0.008, fuelpower=2.9),
    'int_hyperdrive_overcharge_size8_class2': dict(optmass=4200, maxfuel=20.4, fuelmul=0.012, fuelpower=2.9),
    'int_hyperdrive_overcharge_size8_class3': dict(optmass=4200, maxfuel=20.4, fuelmul=0.012, fuelpower=2.9),
    'int_hyperdrive_overcharge_size8_class4': dict(optmass=4200, maxfuel=20.4, fuelmul=0.012, fuelpower=2.9),
    'int_hyperdrive_overcharge_size8_class5': dict(optmass=4670, maxfuel=20.7, fuelmul=0.013, fuelpower=2.9),
    'int_hyperdrive_overcharge_size8_class5_overchargebooster_mkii':
        dict(optmass=4670, maxfuel=6.8, fuelmul=0.011, fuelpower=2.5025, supercharge_multiplier=6),
}

# Standard drives: (size, rating) -> (optimal mass, max fuel per jump), Elite wiki tables.
STANDARD_FSD_TABLE = {
    (2, 'E'): (48, 0.6), (2, 'D'): (54, 0.6), (2, 'C'): (60, 0.6), (2, 'B'): (75, 0.8), (2, 'A'): (90, 0.9),
    (3, 'E'): (80, 1.2), (3, 'D'): (90, 1.2), (3, 'C'): (100, 1.2), (3, 'B'): (125, 1.5), (3, 'A'): (150, 1.8),
    (4, 'E'): (280, 2.0), (4, 'D'): (315, 2.0), (4, 'C'): (350, 2.0), (4, 'B'): (438, 2.5), (4, 'A'): (525, 3.0),
    (5, 'E'): (560, 3.3), (5, 'D'): (630, 3.3), (5, 'C'): (700, 3.3), (5, 'B'): (875, 4.1), (5, 'A'): (1050, 5.0),
    (6, 'E'): (960, 5.3), (6, 'D'): (1080, 5.3), (6, 'C'): (1200, 5.3), (6, 'B'): (1500, 6.6), (6, 'A'): (1800, 8.0),
    (7, 'E'): (1440, 8.5), (7, 'D'): (1620, 8.5), (7, 'C'): (1800, 8.5), (7, 'B'): (2250, 10.6), (7, 'A'): (2700, 12.8),
    (8, 'E'): (1800, 8.5), (8, 'D'): (2500, 8.5), (8, 'C'): (2950, 8.5), (8, 'B'): (3300, 10.6), (8, 'A'): (3700, 12.8),
}
# Overcharge (SCO) drives, all sizes: (size, rating) -> (optimal mass, max fuel per jump), Elite wiki SCO table.
SCO_GENERIC_TABLE = {
    (2, 'E'): (60, 0.6), (2, 'D'): (90, 0.9), (2, 'C'): (90, 0.9), (2, 'B'): (90, 0.9), (2, 'A'): (100, 1.0),
    (3, 'E'): (100, 1.2), (3, 'D'): (150, 1.8), (3, 'C'): (150, 1.8), (3, 'B'): (150, 1.8), (3, 'A'): (167, 1.9),
    (4, 'E'): (350, 2.0), (4, 'D'): (525, 3.0), (4, 'C'): (525, 3.0), (4, 'B'): (525, 3.0), (4, 'A'): (585, 3.2),
    (5, 'E'): (700, 3.3), (5, 'D'): (1050, 5.0), (5, 'C'): (1050, 5.0), (5, 'B'): (1050, 5.0), (5, 'A'): (1175, 5.2),
    (6, 'E'): (1200, 5.3), (6, 'D'): (1800, 8.0), (6, 'C'): (1800, 8.0), (6, 'B'): (1800, 8.0), (6, 'A'): (2000, 8.3),
    (7, 'E'): (1800, 8.5), (7, 'D'): (2700, 12.8), (7, 'C'): (2700, 12.8), (7, 'B'): (2700, 12.8), (7, 'A'): (3000, 13.1),
    (8, 'E'): (2800, 13.6), (8, 'D'): (4200, 20.4), (8, 'C'): (4200, 20.4), (8, 'B'): (4200, 20.4), (8, 'A'): (4670, 20.7),
}
SCO_LINEAR_CONSTANT = {'A': 13, 'B': 12, 'C': 12, 'D': 12, 'E': 8}
RATING_BY_CLASS = {5: 'A', 4: 'B', 3: 'C', 2: 'D', 1: 'E'}
LINEAR_CONSTANT = {'A': 12, 'B': 10, 'C': 8, 'D': 10, 'E': 11}   # fuel multiplier = value * 1e-3
POWER_CONSTANT = {2: 2.0, 3: 2.15, 4: 2.3, 5: 2.45, 6: 2.6, 7: 2.75, 8: 2.9}

# Guardian FSD Booster flat jump range increase (ly), by class.
GUARDIAN_BOOST = {1: 4.0, 2: 6.0, 3: 7.75, 4: 9.25, 5: 10.5}

_HYPERDRIVE_RE = re.compile(r'^int_hyperdrive(_overcharge)?_size(\d)_class(\d)$')
_GUARDIAN_RE = re.compile(r'^int_guardianfsdbooster_size(\d)$')


class ExactPlotError(Exception):
    """User-facing error raised when an exact route cannot be calculated."""


def default_journal_dir():
    return os.path.join(os.path.expanduser('~'), 'Saved Games', 'Frontier Developments', 'Elite Dangerous')


def find_latest_loadout(journal_dir):
    """Return the most recent 'Loadout' journal entry (dict) or None."""
    if not journal_dir or not os.path.isdir(journal_dir):
        return None
    files = sorted(glob.glob(os.path.join(journal_dir, 'Journal.*.log')), reverse=True)
    for path in files[:5]:  # Ship loadouts are almost always in the newest few files
        try:
            with open(path, 'r', encoding='utf-8', errors='replace') as fh:
                lines = fh.readlines()
        except OSError as e:
            logger.debug(f"Could not read {path}: {e}")
            continue
        for line in reversed(lines):
            if '"Loadout"' not in line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if entry.get('event') == 'Loadout':
                return entry
    return None


def _find_module(loadout, slot_prefix):
    for module in loadout.get('Modules', []) or []:
        if str(module.get('Slot', '')).startswith(slot_prefix):
            return module
    return None


def _engineered_value(module, label):
    engineering = module.get('Engineering') or {}
    for mod in engineering.get('Modifiers', []) or []:
        if mod.get('Label') == label and 'Value' in mod:
            return mod['Value']
    return None


def _fsd_stats(item):
    """Base FSD stats for an item name. Raises ExactPlotError for unknown drives."""
    name = str(item or '').lower()
    if name in SCO_FSD_TABLE:
        return SCO_FSD_TABLE[name]
    match = _HYPERDRIVE_RE.match(name)
    if not match:
        raise ExactPlotError(
            "Exact plotting doesn't have fuel data for your frame shift drive ({}). "
            "Use the normal Neutron route for this ship.".format(name or 'unknown')
        )
    overcharge = bool(match.group(1))
    size, cls = int(match.group(2)), int(match.group(3))
    rating = RATING_BY_CLASS.get(cls)
    if overcharge:
        if (size, rating) not in SCO_GENERIC_TABLE:
            raise ExactPlotError("Unknown overcharge drive for exact plotting: {}".format(name))
        optmass, maxfuel = SCO_GENERIC_TABLE[(size, rating)]
        return dict(optmass=optmass, maxfuel=maxfuel,
                    fuelmul=SCO_LINEAR_CONSTANT[rating] / 1000.0, fuelpower=POWER_CONSTANT[size])
    if (size, rating) not in STANDARD_FSD_TABLE:
        raise ExactPlotError("Unknown frame shift drive rating for exact plotting: {}".format(name))
    optmass, maxfuel = STANDARD_FSD_TABLE[(size, rating)]
    return dict(optmass=optmass, maxfuel=maxfuel,
                fuelmul=LINEAR_CONSTANT[rating] / 1000.0, fuelpower=POWER_CONSTANT[size])


def build_fuel_params(loadout):
    """Compute the exact plotter fuel fields from a Loadout event, the way the Spansh site does."""
    fuel = loadout.get('FuelCapacity') or {}
    tank_main = fuel.get('Main')
    tank_reserve = fuel.get('Reserve', 0) or 0
    unladen = loadout.get('UnladenMass')
    if not tank_main or not unladen:
        raise ExactPlotError("Loadout is missing fuel or mass data. Try re-equipping or reloading your ship.")

    fsd = _find_module(loadout, 'FrameShiftDrive')
    if not fsd:
        raise ExactPlotError("No frame shift drive found in your loadout.")
    stats = _fsd_stats(fsd.get('Item'))
    # Engineering overrides the base optimal mass and max fuel per jump
    optimal_mass = _engineered_value(fsd, 'FSDOptimalMass') or stats['optmass']
    max_fuel = _engineered_value(fsd, 'MaxFuelPerJump') or stats['maxfuel']

    range_boost = 0
    for module in loadout.get('Modules', []) or []:
        match = _GUARDIAN_RE.match(str(module.get('Item', '')).lower())
        if match:
            range_boost = GUARDIAN_BOOST.get(int(match.group(1)), 0)

    return {
        'supercharge_multiplier': stats.get('supercharge_multiplier', 4),
        'injection_multiplier': 2,
        'fuel_power': stats['fuelpower'],
        'fuel_multiplier': stats['fuelmul'],
        'optimal_mass': float(optimal_mass),
        'base_mass': float(unladen) + float(tank_reserve),
        'tank_size': float(tank_main),
        'internal_tank_size': float(tank_reserve),
        'reserve_size': 0,
        'max_fuel_per_jump': float(max_fuel),
        'range_boost': range_boost,
    }


def build_ship_build(loadout):
    """Wrap the Loadout event in the EDSY/Coriolis-style array the plotter accepts."""
    data = {k: v for k, v in loadout.items() if k != 'timestamp'}
    return json.dumps([{
        'header': {'appName': APP_NAME, 'appVersion': APP_VERSION},
        'data': data,
    }], separators=(',', ':'))


# Route options, matching the Spansh Galaxy Plotter form.
DEFAULT_EXACT_OPTIONS = {
    'is_supercharged': False,              # Already Supercharged
    'use_supercharge': True,               # Use Supercharge (neutron boost)
    'use_injections': False,               # Use FSD Injections Always
    'use_injections_when_required': False, # Use FSD Injections When Required
    'exclude_secondary': False,            # Exclude Secondary Stars
    'refuel_every_scoopable': False,       # Refuel Every Scoopable
    'algorithm': 'optimistic',             # Routing Algorithm
    'cargo': 0,                            # Cargo (t)
}
ALGORITHMS = ['optimistic', 'pessimistic', 'fuel', 'fuel_jumps', 'guided']


def build_route_form(source, destination, loadout, options=None):
    """Full form body for /api/generic/route."""
    opts = dict(DEFAULT_EXACT_OPTIONS)
    opts.update(options or {})
    form = build_fuel_params(loadout)
    form.update({
        'is_supercharged': int(bool(opts['is_supercharged'])),
        'use_supercharge': int(bool(opts['use_supercharge'])),
        'use_injections': int(bool(opts['use_injections'])),
        'use_injections_when_required': int(bool(opts['use_injections_when_required'])),
        'exclude_secondary': int(bool(opts['exclude_secondary'])),
        'refuel_every_scoopable': int(bool(opts['refuel_every_scoopable'])),
        'source': source,
        'destination': destination,
        'ship_build': build_ship_build(loadout),
        'max_time': 60,
        'cargo': int(opts['cargo'] or 0),
        'algorithm': opts['algorithm'] if opts['algorithm'] in ALGORITHMS else 'optimistic',
    })
    return form


def plot_exact_route(source, destination, loadout, options=None, max_wait=MAX_WAIT_SECONDS):
    """Calculate an exact route. Blocking; call from a worker thread.

    Returns a list of waypoint dicts shaped like Spansh's neutron route entries
    ('system', 'jumps', 'distance_jumped', 'distance_left', ...).
    Raises ExactPlotError with a user-facing message on failure.
    """
    form = build_route_form(source, destination, loadout, options)

    session = requests.Session()
    session.headers['User-Agent'] = 'GalaxyGPS'
    try:
        resp = session.post(GENERIC_ROUTE_URL, data=form, timeout=30)
    except requests.RequestException as e:
        raise ExactPlotError(f"Could not reach Spansh: {e}")
    if resp.status_code != 202:
        logger.warning(f"Exact plotter submit failed: {resp.status_code} {resp.text}")
        raise ExactPlotError("Spansh rejected the exact route request. Check the log for details.")
    job = resp.json().get('job')
    if not job:
        raise ExactPlotError("Spansh did not return a job for the exact route.")

    deadline = time.monotonic() + max_wait
    while time.monotonic() < deadline:
        time.sleep(POLL_INTERVAL_SECONDS)
        try:
            poll = session.get(RESULTS_URL.format(job=job), timeout=10)
        except requests.RequestException as e:
            logger.warning(f"Exact plotter poll error: {e}")
            continue
        if poll.status_code == 202:
            continue
        if poll.status_code != 200:
            logger.warning(f"Exact plotter result failed: {poll.status_code} {poll.text}")
            raise ExactPlotError("Spansh could not calculate this exact route.")
        jumps = (poll.json().get('result') or {}).get('jumps') or []
        if not jumps:
            raise ExactPlotError("No exact route found between those systems.")
        return _jumps_to_waypoints(jumps)

    raise ExactPlotError(
        "The exact route is still calculating after 4 minutes. Spansh may be busy; try again."
    )


def _jumps_to_waypoints(jumps):
    waypoints = []
    for index, hop in enumerate(jumps):
        waypoints.append({
            'system': hop.get('name', ''),
            'distance_jumped': hop.get('distance', 0),
            'distance_left': hop.get('distance_to_destination', 0),
            'fuel_in_tank': hop.get('fuel_in_tank', ''),
            'fuel_used': hop.get('fuel_used', ''),
            'is_scoopable': hop.get('is_scoopable', ''),
            'must_refuel': bool(hop.get('must_refuel')),
            'has_neutron': bool(hop.get('has_neutron')),
        })
    return waypoints


def to_fuel_stops(waypoints):
    """Group per-jump waypoints into fuel stops, the same shape as a neutron route.

    Each stop has the jumps and distance since the previous stop, plus its distance remaining.
    Stops are the start, every system where the route must refuel, and the destination.
    """
    if not waypoints:
        return []
    first = waypoints[0]
    stops = [{
        'system': first['system'], 'index': 0, 'jumps': 0, 'distance_arrive': 0.0,
        'distance_remaining': first['distance_left'], 'fuel_in_tank': first['fuel_in_tank'],
    }]
    jumps = 0
    distance = 0.0
    last_index = len(waypoints) - 1
    for index in range(1, len(waypoints)):
        hop = waypoints[index]
        jumps += 1
        distance += float(hop['distance_jumped'] or 0)
        if hop['must_refuel'] or index == last_index:
            stops.append({
                'system': hop['system'], 'index': index, 'jumps': jumps, 'distance_arrive': distance,
                'distance_remaining': hop['distance_left'], 'fuel_in_tank': hop['fuel_in_tank'],
            })
            jumps = 0
            distance = 0.0
    return stops
