"""Side-Kick's entry point: the functions EDMC calls. The plugin itself lives in sidekick/."""
import functools
import importlib.util
import logging
import os
import sys

import l10n  # type: ignore
from config import appname  # type: ignore

plugin_dir = os.path.dirname(os.path.abspath(__file__))
plugin_name = os.path.basename(plugin_dir)  # EDMC sets up the logger with the folder name
logger = logging.getLogger(f'{appname}.{plugin_name}')

# The file path tells EDMC which plugin's L10n folder to use
plugin_tl = functools.partial(l10n.translations.tl, context=__file__)

# Load the sidekick package by hand, so it has its translation function before any of its modules run.
# Importing it back from this file isn't safe: every EDMC plugin has a module called "load".
if plugin_dir not in sys.path:
    sys.path.insert(0, plugin_dir)
_spec = importlib.util.spec_from_file_location(
    'sidekick', os.path.join(plugin_dir, 'sidekick', '__init__.py'),
    submodule_search_locations=[os.path.join(plugin_dir, 'sidekick')])
_package = importlib.util.module_from_spec(_spec)
_package._plugin_tl = plugin_tl
sys.modules['sidekick'] = _package
_spec.loader.exec_module(_package)

from sidekick import SideKick, api  # noqa: E402
from sidekick.ui.options_window import build_settings_tab, show_problems  # noqa: E402
from sidekick.ui.theming import dialog_parent  # noqa: E402
from sidekick.ui.update_prompt import check_for_update  # noqa: E402

with open(os.path.join(plugin_dir, 'version.json'), encoding='utf-8') as _f:
    __version__ = _f.read().strip().strip('"')  # Read by the EDMC Plugin Registry

_plugin = None      # The SideKick instance
_prefs_form = None   # Settings tab values; None when the tab is not open


def plugin_start3(_plugin_dir):
    global _plugin
    _plugin = SideKick(plugin_dir)
    api.register_instance(_plugin)
    return 'Side-Kick'


def plugin_stop():
    if _plugin:
        _plugin.save_route()


def plugin_app(parent):
    panel = _plugin.create_panel(parent)
    check_for_update(panel, _plugin.plugin_version, plugin_dir)
    return panel


def plugin_prefs(parent, cmdr, is_beta):
    global _prefs_form
    frame, _prefs_form = build_settings_tab(parent, __version__)
    return frame


def prefs_changed(cmdr, is_beta):
    global _prefs_form
    problems = _prefs_form.save() if _prefs_form else []
    _prefs_form = None
    _plugin.settings_changed()
    if problems:
        show_problems(dialog_parent(_plugin.panel), problems)


def journal_entry(cmdr, is_beta, system, station, entry, state):
    _plugin.journal_entry(system, station, entry)


def dashboard_entry(cmdr, is_beta, entry):
    _plugin.status_changed(entry)
