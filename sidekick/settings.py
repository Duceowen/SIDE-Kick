"""Plotting settings, stored in EDMC's config.

This is the only place settings are defined. The Options window and the EDMC settings tab
are both built from these lists, so they always show and save the same values.
"""
import tkinter as tk

from config import config  # type: ignore

from . import _plugin_tl as plugin_tl

EFFICIENCY_KEY = 'sidekick_efficiency'       # 1-100
RANGE_KEY = 'sidekick_neutron_range'         # LY, blank = use the ship's own range
SKIP_LOCKED_KEY = 'sidekick_skip_locked'     # leave permit-locked systems out of routes
PLOTTER_KEY = 'sidekick_plotter'             # 'neutron' or 'exact'

DEFAULT_EFFICIENCY = 60


def neutron_fields():
    """(name, label) of the Neutron Plotter number boxes."""
    return [
        # LANG: Settings label for the Spansh route efficiency (percent)
        ('efficiency', plugin_tl("Efficiency (%)")),
        # LANG: Settings label for the manual jump range
        ('range', plugin_tl("Range override (LY)")),
    ]


def range_hint():
    # LANG: Explains the manual jump range setting
    return plugin_tl("Leave blank to use your ship's own range.")


def route_fields():
    """(name, label) of the checkboxes that apply to every route."""
    return [
        # LANG: Option to leave out systems that need a permit
        ('skip_locked', plugin_tl("Skip permit-locked systems")),
    ]


# Spansh form field -> (config key, default)
_EXACT_KEYS = {
    'use_supercharge': ('sidekick_use_supercharge', True),
    'is_supercharged': ('sidekick_already_supercharged', False),
    'refuel_every_scoopable': ('sidekick_refuel_every_scoopable', False),
    'exclude_secondary': ('sidekick_exclude_secondary', False),
    'use_injections_when_required': ('sidekick_injections_when_required', False),
    'use_injections': ('sidekick_injections_always', False),
}


def exact_fields():
    """(name, label) of the Exact Plotter checkboxes."""
    return [
        # LANG: Exact Plotter option
        ('use_supercharge', plugin_tl("Use neutron supercharge")),
        # LANG: Exact Plotter option
        ('is_supercharged', plugin_tl("Already supercharged")),
        # LANG: Exact Plotter option
        ('refuel_every_scoopable', plugin_tl("Refuel at every scoopable star")),
        # LANG: Exact Plotter option
        ('exclude_secondary', plugin_tl("Exclude secondary stars")),
        # LANG: Exact Plotter option
        ('use_injections_when_required', plugin_tl("Use FSD injections when required")),
        # LANG: Exact Plotter option
        ('use_injections', plugin_tl("Always use FSD injections")),
    ]


#   -- Reading --

def efficiency():
    try:
        return max(1, min(100, int(float(config.get_str(EFFICIENCY_KEY, default='') or DEFAULT_EFFICIENCY))))
    except ValueError:
        return DEFAULT_EFFICIENCY


def range_override():
    """Manual jump range in LY, or 0 to use the ship's own."""
    try:
        return max(0.0, float(config.get_str(RANGE_KEY, default='') or 0))
    except ValueError:
        return 0.0


def exact_options():
    """{Spansh form field: bool}"""
    return {name: config.get_bool(key, default=default) for name, (key, default) in _EXACT_KEYS.items()}


def skip_locked():
    return config.get_bool(SKIP_LOCKED_KEY, default=True)


def plotter():
    return 'exact' if config.get_str(PLOTTER_KEY, default='') == 'exact' else 'neutron'


def set_plotter(name):
    config.set(PLOTTER_KEY, name)


#   -- Editing --

class SettingsForm:
    """Tk variables for one open settings page."""

    def __init__(self):
        manual = range_override()
        self.vars = {
            'efficiency': tk.StringVar(value=str(efficiency())),
            'range': tk.StringVar(value=f"{manual:g}" if manual else ''),
            'skip_locked': tk.BooleanVar(value=skip_locked()),
        }
        for name, value in exact_options().items():
            self.vars[name] = tk.BooleanVar(value=value)
        self._loaded = {name: var.get() for name, var in self.vars.items()}

    def save(self):
        """Save what was changed on this page. Returns messages for values that were rejected.

        Untouched values are skipped, so a page left open can't undo a change made on the other one.
        """
        problems = []
        for name, var in self.vars.items():
            value = var.get()
            if value == self._loaded[name]:
                continue
            if name == 'efficiency':
                try:
                    number = int(float(value))
                    if not 1 <= number <= 100:
                        raise ValueError
                except (ValueError, OverflowError):
                    # LANG: Warning shown when the efficiency setting is not a whole number from 1 to 100
                    problems.append(plugin_tl("Efficiency must be a whole number from 1 to 100."))
                    continue
                config.set(EFFICIENCY_KEY, str(number))
            elif name == 'range':
                text = value.strip().replace(',', '.')
                try:
                    if text and not 0 < float(text) < 1000:
                        raise ValueError
                except ValueError:
                    # LANG: Warning shown when the jump range setting is not a positive number
                    problems.append(plugin_tl("Jump range must be a positive number of light years."))
                    continue
                config.set(RANGE_KEY, text)
            elif name == 'skip_locked':
                config.set(SKIP_LOCKED_KEY, value)
            else:
                config.set(_EXACT_KEYS[name][0], value)
            self._loaded[name] = value
        return problems
