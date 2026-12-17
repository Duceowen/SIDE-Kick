import importlib.util
import json
import logging
import os
import queue
import sys
import threading
import tkinter as tk
import tkinter.ttk as ttk

# Plugin folder name; must match what plug.py uses for logger setup (PLUGINS.md)
_plugin_dir = os.path.dirname(os.path.abspath(__file__))
plugin_name = os.path.basename(_plugin_dir)

# Ensure this plugin's directory is first on path so "Side-Kick" resolves to the
# inner package (Side-Kick/Side-Kick/ and Side-Kick/ui/), not the plugin folder
# when the folder is named "Side-Kick" (EDMC adds plugins dir first, so otherwise
# Side-Kick.ui would be looked up as plugin_folder/ui/ and fail with ModuleNotFoundError).
if _plugin_dir not in sys.path:
    sys.path.insert(0, _plugin_dir)

# Localization support - use file path as context (EDMC parses plugin name from path)
import l10n
import functools
plugin_tl = functools.partial(l10n.translations.tl, context=__file__)

# PLUGINS.md: "from my_module import foo will only import one module with that name across all
# plugins." So submodules must not do "from load import plugin_tl" (can resolve to another
# plugin's load). Bootstrap Side-Kick with _plugin_tl set before any submodule runs.
_spec = importlib.util.find_spec('sidekick')
if _spec and _spec.loader:
    _galaxy_gps_module = importlib.util.module_from_spec(_spec)
    _galaxy_gps_module._plugin_tl = plugin_tl
    sys.modules['sidekick'] = _galaxy_gps_module
    _spec.loader.exec_module(_galaxy_gps_module)

# Use custom themed message dialogs
from sidekick.ui.message_dialog import showinfo, showwarning, showerror, askyesno

from companion import SERVER_LIVE, SERVER_LEGACY, SERVER_BETA  # type: ignore
from config import appname, config  # type: ignore
from theme import theme  # type: ignore
import myNotebook as nb  # type: ignore

logger = logging.getLogger(f'{appname}.{plugin_name}')

# Version for Plugin Browser / auto-updater (PLUGINS.md); single source: version.json
# EDMC Plugin Registry requires __version__ as a string in Semantic Versioning format (Major.Minor.Patch).
try:
    _version_path = os.path.join(_plugin_dir, 'version.json')
    with open(_version_path, 'r', encoding='utf-8') as _f:
        _v = _f.read().strip()
    try:
        __version__ = json.loads(_v)
    except (json.JSONDecodeError, TypeError):
        __version__ = _v.strip('"\'') if _v else '0.0.0'
except Exception:
    __version__ = '0.0.0'
__version__ = str(__version__) if __version__ else '0.0.0'

if not logger.hasHandlers():
    logger.setLevel(logging.INFO)
    _ch = logging.StreamHandler()
    _fmt = logging.Formatter(
        '%(asctime)s - %(name)s - %(levelname)s - %(module)s:%(lineno)d:%(funcName)s: %(message)s'
    )
    _fmt.default_time_format = '%Y-%m-%d %H:%M:%S'
    _fmt.default_msec_format = '%s.%03d'
    _ch.setFormatter(_fmt)
    logger.addHandler(_ch)

# Side-Kick package already loaded above with _plugin_tl set
from sidekick import SideKick
from sidekick.sidekick import make_settings_vars, save_settings_vars

galaxy_gps = None
_update_check_queue = queue.Queue()
_prefs_vars = None  # Settings tab variables; None when the tab is not open

# Export plugin_tl for use in other modules
__all__ = ['plugin_tl', 'plugin_name', 'plugin_start3', 'plugin_stop', 'plugin_app', 'plugin_prefs', 'prefs_changed', 
           'journal_entry', 'dashboard_entry', 'cmdr_data', 'capi_fleetcarrier']


def _run_update_check():
    """Worker: run check_for_update off main thread, then put result in queue."""
    global galaxy_gps
    if galaxy_gps:
        try:
            galaxy_gps.check_for_update()
        except Exception:
            pass
    _update_check_queue.put(True)


def _poll_update_check(parent):
    """Main-thread polling: when check done, call ask_for_update if applicable."""
    global galaxy_gps
    if getattr(config, 'shutting_down', False):
        return
    try:
        _update_check_queue.get_nowait()
        if galaxy_gps and galaxy_gps.update_available:
            ask_for_update()
    except queue.Empty:
        parent.after(200, lambda: _poll_update_check(parent))


def plugin_start3(plugin_dir):
    return plugin_start(plugin_dir)


def plugin_start(plugin_dir):
    global galaxy_gps
    galaxy_gps = SideKick(plugin_dir)
    
    # Register instance with public API for other plugins
    try:
        from sidekick import api
        api.register_instance(galaxy_gps)
    except Exception as e:
        logger.warning(f"Failed to register API instance: {e}")
    
    return 'Side-Kick'


def plugin_stop():
    global galaxy_gps
    if not galaxy_gps:
        return
    galaxy_gps.save_route()
    if galaxy_gps.update_available:
        logger.info("Installing Side-Kick update, please wait...")
        def _run_install():
            try:
                galaxy_gps.install_update()
                logger.info("Side-Kick update installed successfully")
            except Exception as e:
                logger.error(f"Failed to install update: {e}")
        t = threading.Thread(target=_run_install)
        t.start()
        t.join()  # Wait for update to complete (EDMC compliant - recommended in PLUGINS.md)


def journal_entry(cmdr, is_beta, system, station, entry, state):
    global galaxy_gps
    if not galaxy_gps:
        return
    try:
        if system:
            galaxy_gps.set_current_system(system)
        if entry and entry.get('StarSystem'):
            galaxy_gps.set_current_system(entry.get('StarSystem'))
    except Exception:
        pass
    if (entry.get('event') in ['FSDJump', 'Location', 'SupercruiseEntry', 'SupercruiseExit']
            and entry.get("StarSystem", "").lower() == galaxy_gps.next_stop.lower()):
        galaxy_gps.update_route()
        if not galaxy_gps.check_route_complete(entry.get("StarSystem", "")):
            galaxy_gps.set_source_ac(entry.get("StarSystem", ""))
    elif entry.get('event') == 'FSSDiscoveryScan' and entry.get('SystemName') == galaxy_gps.next_stop:
        galaxy_gps.update_route()
    event_name = entry.get('event', '')
    if event_name == 'Loadout':
        galaxy_gps.set_loadout(entry)
    if event_name in ['FSDJump', 'Location', 'SupercruiseExit'] and getattr(galaxy_gps, 'fuel_alert', None):
        galaxy_gps.fuel_alert.on_location(entry.get('StarSystem'), entry.get('StarClass'))
    if event_name in ['FSDJump', 'Location'] and galaxy_gps.exact_jump_systems and galaxy_gps.route:
        galaxy_gps.compute_distances()
        galaxy_gps.update_gui()


def dashboard_entry(cmdr, is_beta, entry):
    """Status.json updates. Drives the low-fuel 'Scoop Fuel Now' warning."""
    global galaxy_gps
    if not galaxy_gps or not getattr(galaxy_gps, 'fuel_alert', None):
        return
    try:
        galaxy_gps.fuel_alert.on_status(entry)
    except Exception as e:
        logger.debug(f"Fuel alert check failed: {e}")


def ask_for_update():
    global galaxy_gps
    if galaxy_gps.update_available:
        # LANG: Update notification dialog
        update_txt = plugin_tl("New Side-Kick update available!") + "\n"
        # LANG: Update installation instructions
        update_txt += plugin_tl("If you choose to install it, you will have to restart EDMC for it to take effect.") + "\n\n"
        update_txt += galaxy_gps.spansh_updater.changelogs
        # LANG: Prompt to install update
        update_txt += "\n\n" + plugin_tl("Install?")
        # Get parent window from galaxy_gps
        parent_window = galaxy_gps.parent if hasattr(galaxy_gps, 'parent') and galaxy_gps.parent else None
        install_update = askyesno(parent_window, "Side-Kick", update_txt) if parent_window else False

        if install_update:
            # Show status window and run download + install in background; close EDMC when done
            root = parent_window.winfo_toplevel() if parent_window else None
            if not root:
                galaxy_gps.update_available = False
                return
            install_queue = queue.Queue()
            wait_win = tk.Toplevel(root)
            wait_win.title("Side-Kick")
            wait_win.transient(root)
            wait_win.resizable(False, False)
            # Apply EDMC theme to match other plugin dialogs
            try:
                _temp = tk.Label(wait_win)
                theme.update(_temp)
                _bg, _fg = _temp.cget('bg'), _temp.cget('foreground')
                _temp.destroy()
            except Exception:
                _bg, _fg = '#1e1e1e', 'orange'
            wait_win.configure(bg=_bg)
            # LANG: Status text while update is downloading and installing
            msg = plugin_tl("Downloading and installing update, please wait…")
            lbl = tk.Label(wait_win, text=msg, padx=24, pady=16, bg=_bg, fg=_fg)
            lbl.pack()
            theme.update(lbl)
            wait_win.update_idletasks()
            wait_win.geometry(f"+{root.winfo_rootx() + max(0, (root.winfo_width() - wait_win.winfo_reqwidth()) // 2)}"
                              f"+{root.winfo_rooty() + max(0, (root.winfo_height() - wait_win.winfo_reqheight()) // 2)}")

            def _run_install():
                try:
                    galaxy_gps.spansh_updater.install()
                    install_queue.put(True)
                except Exception as e:
                    logger.exception("Side-Kick update install failed")
                    install_queue.put(False)

            threading.Thread(target=_run_install, daemon=True).start()

            def _poll_install():
                try:
                    done = install_queue.get_nowait()
                    try:
                        wait_win.destroy()
                    except tk.TclError:
                        pass
                    galaxy_gps.update_available = False
                    if done:
                        # LANG: Shown after update install, before EDMC is closed
                        showinfo(parent_window, "Side-Kick", plugin_tl("Update installed. EDMC will now close."))
                        # Trigger EDMC's normal shutdown (onexit) instead of root.quit(), so plugin_stop
                        # and full cleanup run and the app doesn't hang (see EDMarketConnector.py <<Quit>> binding).
                        try:
                            root.event_generate('<<Quit>>')
                        except tk.TclError:
                            root.quit()
                    else:
                        # LANG: Shown when update download/install failed
                        showerror(parent_window, plugin_tl("Side-Kick Update"), plugin_tl("Update failed. Check the EDMC log for details."))
                except queue.Empty:
                    root.after(300, _poll_install)

            root.after(300, _poll_install)
        else:
            galaxy_gps.update_available = False


def plugin_app(parent):
    global galaxy_gps
    import traceback

    if not galaxy_gps:
        return None
    try:
        frame = galaxy_gps.init_gui(parent)
        if not frame:
            logger.error("init_gui returned None - plugin will not display")
            return None
        
        galaxy_gps.open_last_route()
        # Run update check off main thread; poll queue and show dialog when done
        root = parent.winfo_toplevel()
        threading.Thread(target=_run_update_check, daemon=True).start()
        root.after(200, lambda: _poll_update_check(root))
        return frame
    except Exception as e:
        logger.error(f"Error in plugin_app: {traceback.format_exc()}")
        # Try to get parent window, but if not available, use None
        parent_window = galaxy_gps.parent if hasattr(galaxy_gps, 'parent') and galaxy_gps.parent else None
        # LANG: Error dialog title
        # LANG: Error message when plugin fails to initialize
        showerror(parent_window, plugin_tl("Side-Kick Error"), 
                  plugin_tl("Failed to initialize plugin:{CR}{ERROR}{CR}{CR}Check EDMC log for details.").format(ERROR=str(e), CR="\n"))
        return None


def plugin_prefs(parent, cmdr, is_beta):
    """Settings tab shown under EDMC Settings > Plugins."""
    global _prefs_vars
    PADX, PADY = 5, 2

    _prefs_vars = make_settings_vars()
    route_labels = _prefs_vars['route_labels']
    route_label = _prefs_vars['route'].get()

    frame = nb.Frame(parent)
    frame.columnconfigure(1, weight=1)

    nb.Label(frame, text=f"Side-Kick {__version__}").grid(row=0, columnspan=2, padx=2*PADX, pady=PADY, sticky=tk.W)

    # LANG: Settings tab section heading for route plotting
    nb.Label(frame, text=plugin_tl("Plotting")).grid(row=1, columnspan=2, padx=2*PADX, pady=(PADX, 0), sticky=tk.W)
    # LANG: Settings label for the routing type used when you press Plot
    nb.Label(frame, text=plugin_tl("Routing type")).grid(row=2, padx=2*PADX, sticky=tk.W)
    nb.OptionMenu(frame, _prefs_vars['route'], route_label, *route_labels.values()).grid(row=2, column=1, padx=PADX, pady=PADY, sticky=tk.W)
    # LANG: Settings label for the Spansh route efficiency (percent)
    nb.Label(frame, text=plugin_tl("Efficiency (%)")).grid(row=3, padx=2*PADX, sticky=tk.W)
    nb.EntryMenu(frame, textvariable=_prefs_vars['efficiency'], width=8).grid(row=3, column=1, padx=PADX, pady=PADY, sticky=tk.W)
    # LANG: Settings label for the jump range used by the Neutron Plotter
    nb.Label(frame, text=plugin_tl("Jump range (LY)")).grid(row=4, padx=2*PADX, sticky=tk.W)
    nb.EntryMenu(frame, textvariable=_prefs_vars['range'], width=12).grid(row=4, column=1, padx=PADX, pady=PADY, sticky=tk.W)
    # LANG: Explains the jump range setting
    nb.Label(frame, text=plugin_tl("Used when the Range box in Options is empty. Leave blank to use the jump range from your ship loadout."),
             wraplength=420, justify=tk.LEFT).grid(row=5, columnspan=2, padx=2*PADX, pady=PADY, sticky=tk.W)
    # LANG: Settings checkbox for the Overcharge supercharge multiplier
    nb.Checkbutton(frame, text=plugin_tl("Overcharge supercharge (x6)"), variable=_prefs_vars['overcharge']).grid(row=6, columnspan=2, padx=2*PADX, pady=PADY, sticky=tk.W)

    ttk.Separator(frame, orient=tk.HORIZONTAL).grid(row=7, columnspan=2, padx=PADX, pady=PADY, sticky=tk.EW)
    # LANG: Settings section heading for Exact Plotter options
    nb.Label(frame, text=plugin_tl("Exact Plotter")).grid(row=8, columnspan=2, padx=2*PADX, sticky=tk.W)
    # LANG: Settings checkbox, Exact Plotter option
    nb.Checkbutton(frame, text=plugin_tl("Already supercharged"), variable=_prefs_vars['already_supercharged']).grid(row=9, columnspan=2, padx=2*PADX, pady=PADY, sticky=tk.W)
    # LANG: Settings checkbox, Exact Plotter option
    nb.Checkbutton(frame, text=plugin_tl("Refuel every scoopable star"), variable=_prefs_vars['refuel_every_scoopable']).grid(row=10, columnspan=2, padx=2*PADX, pady=PADY, sticky=tk.W)

    return frame


def _save_plugin_prefs(values):
    """Save the settings tab values and apply them to the plotter."""
    problems = save_settings_vars(values)
    if galaxy_gps:
        galaxy_gps.apply_plot_settings()
    if problems:
        logger.warning("Side-Kick settings not fully saved: " + " ".join(problems))
        parent_window = galaxy_gps.parent if galaxy_gps and galaxy_gps.parent else None
        if parent_window:
            # LANG: Title of the warning shown when some settings could not be saved
            showwarning(parent_window, "Side-Kick", "\n".join(problems) + "\n\n" + plugin_tl("The previous values were kept."))


def prefs_changed(cmdr, is_beta):
    """
    Called when EDMC settings/preferences are changed.
    Updates combobox theme and refreshes localized strings when language changes.
    """
    global galaxy_gps, _prefs_vars
    if _prefs_vars is not None:
        try:
            _save_plugin_prefs(_prefs_vars)
        except Exception as e:
            logger.warning(f"Could not save Side-Kick settings: {e}")
        _prefs_vars = None
    if galaxy_gps:
        # Update theme
        if hasattr(galaxy_gps, '_update_combobox_theme'):
            try:
                galaxy_gps._update_combobox_theme()
            except Exception as e:
                logger.debug(f"Error updating combobox theme in prefs_changed: {e}")
        
        # Re-apply EDMC theme to the Spansh plotter options
        if hasattr(galaxy_gps, '_theme_exact_options'):
            try:
                galaxy_gps._theme_exact_options()
            except Exception as e:
                logger.debug(f"Error theming exact plotter options in prefs_changed: {e}")

        # Refresh localized UI strings
        if hasattr(galaxy_gps, '_refresh_localized_ui'):
            try:
                galaxy_gps._refresh_localized_ui()
            except Exception as e:
                logger.debug(f"Error refreshing localized UI in prefs_changed: {e}")


def capi_fleetcarrier(data):
    """Fleet carrier support removed."""
    pass
