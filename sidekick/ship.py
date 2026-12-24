"""What Side-Kick knows about the CMDR's ship, read from the journal's 'Loadout' event.

Everything here works on the raw Loadout entry (a dict): jump range, fuel figures,
neutron supercharge multiplier, and whether a fuel scoop is fitted.
"""
import glob
import json
import os
import re

from .log import logger

NORMAL_SUPERCHARGE = 4
OVERCHARGE_SUPERCHARGE = 6  # Only the MkII overcharge booster drive

# FSD data. The Spansh site computes its request fields from these tables.
# Drives that don't follow the size/rating tables below.
SPECIAL_FSD_TABLE = {
    'int_hyperdrive_overcharge_size8_class5_overchargebooster_mkii':
        dict(optmass=4670, maxfuel=6.8, fuelmul=0.011, fuelpower=2.5025),
}

# Standard drives: (size, rating) -> (optimal mass, max fuel per jump), Elite wiki tables.
STANDARD_FSD_TABLE = {
    (2, 'E'): (48, 0.6), (2, 'D'): (54, 0.6), (2, 'C'): (60, 0.6), (2, 'B'): (75, 0.8), (2, 'A'): (90, 0.9),
    (3, 'E'): (80, 1.2), (3, 'D'): (90, 1.2), (3, 'C'): (100, 1.2), (3, 'B'): (125, 1.5), (3, 'A'): (150, 1.8),
    (4, 'E'): (280, 2.0), (4, 'D'): (315, 2.0), (4, 'C'): (350, 2.0), (4, 'B'): (437.5, 2.5), (4, 'A'): (525, 3.0),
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


class ShipError(Exception):
    """User-facing error raised when the loadout can't be used for plotting."""


#   -- Finding the loadout --

def default_journal_dir():
    return os.path.join(os.path.expanduser('~'), 'Saved Games', 'Frontier Developments', 'Elite Dangerous')


def is_ship_loadout(entry):
    """True for a Loadout event of a real ship (not a fighter or SRV)."""
    if not isinstance(entry, dict) or entry.get('event') != 'Loadout':
        return False
    ship = str(entry.get('Ship', '')).lower()
    return 'fighter' not in ship and 'buggy' not in ship


def find_latest_loadout(journal_dir):
    """Return the most recent ship 'Loadout' journal entry (dict) or None."""
    if not journal_dir or not os.path.isdir(journal_dir):
        return None
    # Sort by time, not name: pre-2022 logs (Journal.210512...) sort after new ones (Journal.2025-...)
    dated = []
    for path in glob.glob(os.path.join(journal_dir, 'Journal*.log')):
        try:
            dated.append((os.path.getmtime(path), path))
        except OSError:
            continue
    for _mtime, path in sorted(dated, reverse=True)[:5]:  # Loadouts are almost always in the newest few files
        try:
            with open(path, 'r', encoding='utf-8', errors='replace') as fh:
                lines = [line for line in fh if '"Loadout"' in line]
        except OSError as e:
            logger.debug(f"Could not read {path}: {e}")
            continue
        for line in reversed(lines):
            try:
                entry = json.loads(line)
            except ValueError:
                continue
            if is_ship_loadout(entry):
                return entry
    return None


#   -- Reading the loadout --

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
    """Base FSD stats for an item name. Raises ShipError for unknown drives."""
    name = str(item or '').lower()
    if name in SPECIAL_FSD_TABLE:
        return SPECIAL_FSD_TABLE[name]
    match = _HYPERDRIVE_RE.match(name)
    if not match:
        raise ShipError(
            "Side-Kick doesn't have fuel data for your frame shift drive ({}). "
            "Use the Neutron Plotter for this ship.".format(name or 'unknown')
        )
    overcharge = bool(match.group(1))
    size, cls = int(match.group(2)), int(match.group(3))
    rating = RATING_BY_CLASS.get(cls)
    if overcharge:
        if (size, rating) not in SCO_GENERIC_TABLE:
            raise ShipError("Unknown overcharge drive for exact plotting: {}".format(name))
        optmass, maxfuel = SCO_GENERIC_TABLE[(size, rating)]
        return dict(optmass=optmass, maxfuel=maxfuel,
                    fuelmul=SCO_LINEAR_CONSTANT[rating] / 1000.0, fuelpower=POWER_CONSTANT[size])
    if (size, rating) not in STANDARD_FSD_TABLE:
        raise ShipError("Unknown frame shift drive rating for exact plotting: {}".format(name))
    optmass, maxfuel = STANDARD_FSD_TABLE[(size, rating)]
    return dict(optmass=optmass, maxfuel=maxfuel,
                fuelmul=LINEAR_CONSTANT[rating] / 1000.0, fuelpower=POWER_CONSTANT[size])


def has_fuel_scoop(loadout):
    """True if a fuel scoop is fitted."""
    return any(str(module.get('Item', '')).lower().startswith('int_fuelscoop')
               for module in loadout.get('Modules') or [])


def supercharge_multiplier(loadout):
    """Neutron boost of the fitted drive: x6 for the MkII overcharge booster, x4 for everything else."""
    fsd = _find_module(loadout, 'FrameShiftDrive') or {}
    if 'overchargebooster' in str(fsd.get('Item', '')).lower():
        return OVERCHARGE_SUPERCHARGE
    return NORMAL_SUPERCHARGE


def _guardian_boost(loadout):
    for module in loadout.get('Modules') or []:
        match = _GUARDIAN_RE.match(str(module.get('Item', '')).lower())
        if match and module.get('On', True):
            return GUARDIAN_BOOST.get(int(match.group(1)), 0)
    return 0


def fuel_params(loadout):
    """Fuel fields for Spansh's exact plotter, worked out the way the Spansh site does."""
    fuel = loadout.get('FuelCapacity') or {}
    tank_main = fuel.get('Main')
    tank_reserve = fuel.get('Reserve', 0) or 0
    unladen = loadout.get('UnladenMass')
    if not tank_main or not unladen:
        raise ShipError("Loadout is missing fuel or mass data. Try re-equipping or reloading your ship.")

    fsd = _find_module(loadout, 'FrameShiftDrive')
    if not fsd:
        raise ShipError("No frame shift drive found in your loadout.")
    stats = _fsd_stats(fsd.get('Item'))
    # Engineering overrides the base optimal mass and max fuel per jump
    optimal_mass = _engineered_value(fsd, 'FSDOptimalMass') or stats['optmass']
    max_fuel = _engineered_value(fsd, 'MaxFuelPerJump') or stats['maxfuel']

    return {
        'supercharge_multiplier': supercharge_multiplier(loadout),
        'injection_multiplier': 2,
        'fuel_power': stats['fuelpower'],
        'fuel_multiplier': stats['fuelmul'],
        'optimal_mass': float(optimal_mass),
        'base_mass': float(unladen) + float(tank_reserve),
        'tank_size': float(tank_main),
        'internal_tank_size': float(tank_reserve),
        'reserve_size': 0,
        'max_fuel_per_jump': float(max_fuel),
        'range_boost': _guardian_boost(loadout),
    }


def jump_range(loadout, cargo=0, fuel=None):
    """Jump range (LY) with the given cargo and fuel (t), or 0 when it can't be worked out. No `fuel` = full tank.

    The journal's own MaxJumpRange is for a nearly empty tank and no cargo. Plotting with it
    gives jumps the ship can't make, so it is only a scaled-down fallback for unknown drives.
    """
    cargo = max(0, cargo or 0)
    try:
        p = fuel_params(loadout)
    except ShipError:
        return _estimated_range(loadout, cargo)
    fuel = p['tank_size'] if fuel is None else min(fuel, p['tank_size'])
    if fuel <= 0:
        return 0.0
    mass = p['base_mass'] + fuel + cargo
    burn = min(p['max_fuel_per_jump'], fuel)
    return (burn / p['fuel_multiplier']) ** (1 / p['fuel_power']) * p['optimal_mass'] / mass + p['range_boost']


def full_jumps(loadout, fuel):
    """How many full-range jumps `fuel` (t) is enough for, or None for unknown drives.

    What is left after that still allows a shorter jump.
    """
    try:
        return int(fuel / fuel_params(loadout)['max_fuel_per_jump'] + 1e-6)
    except ShipError:
        return None


def _estimated_range(loadout, cargo):
    try:
        best = float(loadout.get('MaxJumpRange') or 0)
        unladen = float(loadout.get('UnladenMass') or 0)
        tank = float((loadout.get('FuelCapacity') or {}).get('Main') or 0)
    except (TypeError, ValueError):
        return 0.0
    return best * unladen / (unladen + tank + cargo) if unladen else 0.0


def main_tank_capacity(loadout):
    """Main tank size in tons, or None."""
    try:
        return float(((loadout or {}).get('FuelCapacity') or {}).get('Main') or 0) or None
    except (TypeError, ValueError):
        return None
