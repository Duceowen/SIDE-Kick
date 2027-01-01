"""The plugin itself: holds the state, and connects EDMC's events, the plotters and the UI."""
import json
import os
import queue
import subprocess
import sys
import threading
from tkinter import filedialog

from config import config  # type: ignore
from monitor import monitor  # type: ignore

from . import _plugin_tl as plugin_tl
from . import settings, ship, spansh
from .background import run_in_background
from .fuel_alert import FuelAlert
from .log import logger
from .permits import LockedSystems, detour
from .route import Route
from .ui.dialogs import askyesno
from .ui.options_window import open_options_window
from .ui.panel import Panel
from .ui.route_window import RouteWindow
from .ui.theming import dialog_parent, raise_window, temporary_topmost
from .updater import remove_retired_files

FLAG_IN_MAIN_SHIP = 0x01000000  # Status.json flag

ARRIVAL_EVENTS = ('FSDJump', 'CarrierJump', 'Location', 'SupercruiseEntry', 'SupercruiseExit')


class SideKick:
    def __init__(self, plugin_dir):
        remove_retired_files(plugin_dir)
        with open(os.path.join(plugin_dir, 'version.json'), encoding='utf-8') as fh:
            self.plugin_version = str(json.load(fh))
        self.route_path = os.path.join(plugin_dir, 'route.csv')
        self.offset_path = os.path.join(plugin_dir, 'offset')
        self.locked = LockedSystems(os.path.join(plugin_dir, 'permits.json'), spansh.permit_systems)

        self.route = Route()
        self.loadout = None          # Latest 'Loadout' journal event
        self.fuel = None             # Tons in the main tank, from Status.json
        self.current_system = None
        self.current_station = None
        self.plotter = settings.plotter()
        self.plotting = False        # True while Spansh is calculating

        self.panel = None
        self.route_window = None
        self._options_window = None
        # EDMC only passes on new events, so find out what ship we're in from the journal. Start now, so the
        # answer is normally there before the panel is built and the panel doesn't change size on screen.
        self._first_loadout = queue.Queue()
        threading.Thread(target=self._read_first_loadout, daemon=True, name='Side-Kick loadout').start()
        self.fuel_alert = FuelAlert(lambda: ship.main_tank_capacity(self.loadout), lambda: self.route.fuel_stops())

    def create_panel(self, parent):
        self.panel = Panel(parent, self)
        self.route_window = RouteWindow(self.panel)
        self._load_saved_route()
        try:
            self._loadout_found(*self._first_loadout.get(timeout=0.25))  # Also refreshes the panel
        except queue.Empty:  # Slow disk: carry on, and update the panel when it's done
            self.refresh()
            run_in_background(self.panel, self._first_loadout.get, lambda result, error: self._loadout_found(*result))
        return self.panel

    def refresh(self):
        if self.panel:
            self.panel.refresh()
            self.route_window.refresh(self.route)

    def settings_changed(self):
        """EDMC's settings were saved: theme, language or our own settings may differ."""
        if self.panel:
            self.panel.set_language()
            self.panel.apply_theme()
            self.route_window.close()  # Built with the old colours
            self.refresh()

    #   -- Journal --

    def journal_entry(self, system, station, entry):
        event = entry.get('event')
        self.current_station = station
        # `system` is EDMC's own tracking. Don't read StarSystem from just any event: StartJump has the
        # system being jumped to, and CarrierLocation has wherever the CMDR's carrier is parked.
        arrived = entry.get('StarSystem') if event in ARRIVAL_EVENTS else None
        self.current_system = arrived or system or self.current_system

        if ship.is_ship_loadout(entry):
            self.loadout = entry
        if event in ('FSDJump', 'Location', 'SupercruiseExit'):
            self.fuel_alert.on_location(entry.get('StarSystem'), entry.get('StarClass'))

        if event == 'FSSDiscoveryScan':
            arrived = entry.get('SystemName')
        if arrived and self.route and self.route.arrived_at(arrived):
            self._route_moved()
        else:
            self.refresh()

    def status_changed(self, entry):
        """Status.json was updated. This happens every few seconds."""
        self.fuel_alert.on_status(entry)
        # In an SRV or fighter, the fuel figures aren't the ship's
        if not (entry.get('Flags') or 0) & FLAG_IN_MAIN_SHIP:
            return
        fuel = (entry.get('Fuel') or {}).get('FuelMain')
        if fuel is not None and fuel != self.fuel:
            self.fuel = fuel
            if self.panel and self.has_fuel_scoop is False:
                self.panel.refresh_gauge()

    #   -- Ship --

    def _read_first_loadout(self):
        try:
            self._first_loadout.put((self._read_loadout(), None))
        except Exception as e:
            self._first_loadout.put((None, e))

    def _read_loadout(self):
        journal_dir = config.get_str('journaldir', default='') or getattr(config, 'default_journal_dir', '')
        return ship.find_latest_loadout(journal_dir) or ship.find_latest_loadout(ship.default_journal_dir())

    def _loadout_found(self, loadout, error):
        if error:
            logger.warning(f"Could not read the ship loadout from the journal: {error}")
        if loadout and not self.loadout:  # A live event is newer than anything on disk
            self.loadout = loadout
        self.refresh()

    @property
    def has_fuel_scoop(self):
        """True or False, or None while the loadout is unknown."""
        return ship.has_fuel_scoop(self.loadout) if self.loadout else None

    @staticmethod
    def cargo():
        """Cargo on board in tons."""
        # EDMC keeps {commodity: tons}
        return sum(max(0, count) for count in (monitor.state.get('Cargo') or {}).values())

    def jump_range(self):
        """Range used by the Neutron Plotter (LY): the manual override, or the ship's own. 0 if unknown."""
        return settings.range_override() or (ship.jump_range(self.loadout, self.cargo()) if self.loadout else 0)

    def range_now(self):
        """The ship's range (LY) with the fuel and cargo on board right now."""
        return ship.jump_range(self.loadout, self.cargo(), self.fuel) if self.loadout else 0

    def fuel_level(self):
        """(tons in the main tank, tank size). Either can be None while unknown."""
        capacity = ship.main_tank_capacity(self.loadout)
        # After a ship swap, the old reading can briefly be more than the new tank holds
        return (min(self.fuel, capacity) if self.fuel is not None and capacity else self.fuel), capacity

    def full_jumps_left(self):
        """Full-range jumps left in the main tank, or None while unknown."""
        fuel, _capacity = self.fuel_level()
        return ship.full_jumps(self.loadout, fuel) if self.loadout and fuel is not None else None

    def ship_summary(self):
        if not self.loadout:
            # LANG: Shown until the ship's loadout has been read from the journal
            return plugin_tl("Waiting for ship loadout")
        # LANG: Marks a jump range that was typed in by the CMDR
        manual = f" ({plugin_tl('manual')})" if settings.range_override() else ''
        # LANG: Label for the ship's jump range
        # LANG: Label for the neutron star boost, followed by x4 or x6
        return (f"{plugin_tl('Range')}: {self.jump_range():.2f} LY{manual}"
                f"  ·  {plugin_tl('Supercharge')} x{ship.supercharge_multiplier(self.loadout)}")

    def ship_facts(self):
        """[(label, value)] for the Options window."""
        if not self.loadout:
            return [(plugin_tl("Range"), plugin_tl("Waiting for ship loadout"))]
        # LANG: Yes/No, whether a fuel scoop is fitted
        scoop = plugin_tl("Yes") if self.has_fuel_scoop else plugin_tl("No")
        return [
            # LANG: Jump range with a full fuel tank and the current cargo
            (plugin_tl("Range, full tank"), f"{ship.jump_range(self.loadout, self.cargo()):.2f} LY"),
            (plugin_tl("Cargo"), f"{self.cargo()} t"),
            (plugin_tl("Supercharge"), f"x{ship.supercharge_multiplier(self.loadout)}"),
            # LANG: Whether a fuel scoop is fitted
            (plugin_tl("Fuel scoop"), scoop),
        ]

    #   -- Plotting --

    def choose_plotter(self, name):
        self.plotter = name
        settings.set_plotter(name)
        self.refresh()

    def plot_route(self):
        if self.plotting:
            return
        source, destination = self.current_system, self.panel.destination.text()
        self.panel.destination.hide_suggestions()
        problem = None
        if not source:
            # LANG: Plot error
            problem = plugin_tl("Current system unknown. Dock, undock or jump so EDMC knows where you are.")
        elif not destination:
            # LANG: Plot error
            problem = plugin_tl("Please provide a destination system.")
        elif not self.loadout:
            # LANG: Plot error
            problem = plugin_tl("No ship loadout found yet. Log in to Elite or switch ship, then try again.")
        elif not self.has_fuel_scoop:
            # LANG: Plot error
            problem = plugin_tl("This ship has no fuel scoop, so it can't follow a neutron route.")
        elif self.plotter == 'neutron' and self.jump_range() <= 0:
            # LANG: Plot error
            problem = plugin_tl("Couldn't work out your jump range. Set a range override in Options.")
        if problem:
            self.panel.show_status(problem, error=True)
            return

        # Read everything here: the worker thread must not touch EDMC or tkinter
        loadout, cargo = self.loadout, self.cargo()
        if self.plotter == 'exact':
            options = settings.exact_options()
            logger.info(f"Exact plot: cargo={cargo} options={options}")

            def _work():
                return spansh.plot_exact(source, destination, loadout, options, cargo)
        else:
            range_ly, efficiency = self.jump_range(), settings.efficiency()
            multiplier = ship.supercharge_multiplier(loadout)
            options = {**settings.exact_options(), 'use_supercharge': True}
            # The Exact Plotter can't use a range that was typed in
            plot_instead = None if settings.range_override() else lambda: spansh.plot_exact(
                source, destination, loadout, options, cargo, max_wait=spansh.SECOND_MAX_WAIT)
            logger.info(f"Neutron plot: range={range_ly:.2f} multiplier={multiplier} efficiency={efficiency}")

            def _work():
                return spansh.plot_neutron_checked(source, destination, range_ly, multiplier, efficiency, plot_instead)

        self.panel.destination.set_error(False)
        self._get_route(_work, lambda start, end: spansh.plot_detour(start, end, loadout, cargo))

    def _get_route(self, work, plot_leg=None):
        """Run work() in the background and follow the route it returns, kept out of permit-locked systems.

        plot_leg(start, end) plots one leg again, jump by jump.
        """
        skip = settings.skip_locked()
        self.plotting = True
        self.panel.show_status('')
        self.refresh()
        run_in_background(self.panel, lambda: self._check_permits(work(), skip, plot_leg), self._plot_finished)

    def _check_permits(self, route, skip, plot_leg):
        """(route, what was found or None if it could not be checked). Runs in the worker thread."""
        found = {'removed': [], 'detours': 0, 'crossing': [], 'destination': ''}
        if not skip:
            return route, found
        try:
            locked = self.locked.get()
        except Exception as e:
            logger.warning(f"Could not get the permit list: {e}")
            return route, None
        if plot_leg:
            found['detours'], found['crossing'] = detour(route, locked, plot_leg)
        found['removed'] = route.remove_systems(locked)
        if route.waypoints[-1].system.lower() in locked:
            found['destination'] = route.waypoints[-1].system
        logger.info(f"Permit check: {found}")
        return route, found

    @staticmethod
    def _jumps_message(route):
        """What the CMDR should know about a neutron route that took far too many jumps. Empty when it didn't."""
        if route.jumps_saved_from:
            # LANG: Shown when an exact route replaced a neutron route. {jumps} is how many jumps that one took
            return plugin_tl("The neutron route took {jumps} jumps, so this is a shorter exact one.").replace(
                '{jumps}', str(route.jumps_saved_from))
        if route.wandering:
            # LANG: Shown when a neutron route has far more jumps than flying straight there
            return plugin_tl("This route takes many more jumps than flying straight. Try the Exact tab.")
        return ''

    @staticmethod
    def _permit_message(route, found):
        """What the CMDR should know about permits on this route. Empty when there is nothing."""
        if found is None:
            # LANG: Shown when the list of permit-locked systems could not be downloaded
            return plugin_tl("Couldn't check this route for permit-locked systems.")
        removed, destination = found['removed'], found['destination']
        lines = []
        if removed:
            names = ', '.join(removed[:5]) + (f" +{len(removed) - 5}" if len(removed) > 5 else '')
            # LANG: Followed by the names of the systems that were left out of the route
            lines.append(f"{plugin_tl('Permit-locked systems skipped')}: {names}")
            # LANG: Shown when permit-locked systems were left out of a route
            lines.append(plugin_tl("Let the Galaxy Map plot the way past them. It can take extra jumps."))
            if 'Refuel' in route.columns:
                # LANG: Shown when permit-locked systems were left out of a route with fuel stops
                lines.append(plugin_tl("Keep your tank full there, as the fuel stops no longer match exactly."))
        if found['detours']:
            # LANG: Shown when part of a neutron route was plotted again
            lines.append(plugin_tl("Part of this route is listed jump by jump, to go around permit-locked space."))
        for start, end in found['crossing'][:2]:
            # LANG: Shown when no way around locked space was found, followed by two system names
            lines.append(f"{plugin_tl('Permit-locked space on the way')}: {start} → {end}")
        if destination:
            # LANG: Shown when the destination is permit-locked, after its name
            lines.append(f"{destination}: {plugin_tl('this system needs a permit.')}")
        return '\n'.join(lines)

    def _plot_finished(self, result, error):
        self.plotting = False
        if error:
            if not isinstance(error, spansh.PlotError):
                logger.error("Route plotting failed", exc_info=error)
                # LANG: Plot error for unexpected problems
                error = plugin_tl("Error while trying to plot a route, please try again.")
            elif error.bad_destination:
                self.panel.destination.set_error(True)
            self.panel.show_status(str(error), error=True)
            self.refresh()
            return
        messages = (self._jumps_message(result[0]), self._permit_message(*result))
        self.panel.show_status('\n'.join(m for m in messages if m))
        self._start_route(result[0])

    #   -- Route --

    def _start_route(self, route):
        """Follow a new route, starting after the current system if it is on it."""
        self.route = route
        route.arrived_at(self.current_system)
        logger.info(f"Route loaded: {route.kind}, {len(route)} waypoints, {route.jumps_left} jumps")
        self.save_route()
        self.refresh()

    def import_route(self):
        owner = dialog_parent(self.panel)
        with temporary_topmost(owner):
            filename = filedialog.askopenfilename(parent=owner, initialdir=os.path.expanduser('~'), filetypes=[
                ('Routes', '*.csv *.txt'), ('CSV files', '*.csv'), ('Text files', '*.txt')])
        if not filename:
            return
        try:
            route = Route.load(filename)
        except (OSError, ValueError) as e:
            logger.warning(f"Could not import {filename}: {e}")
            route = None
        if not route:
            # LANG: Shown when an imported file could not be read
            self.panel.show_status(plugin_tl("No route found in that file."), error=True)
            return
        self._get_route(lambda: route)

    def step_route(self, step):
        self.route.move(step)
        self._route_moved()

    def _route_moved(self):
        self.copy_waypoint()
        self.save_route()
        self.refresh()

    @property
    def route_finished(self):
        """True once the CMDR is in the final system. The route is kept until it is cleared."""
        return bool(self.route and self.route.at_last_waypoint and self.current_system
                    and self.current_system.lower() == self.route.waypoints[-1].system.lower())

    def progress_lines(self):
        """Lines shown under the waypoint button."""
        route = self.route
        if self.route_finished:
            return [plugin_tl("Finished")]
        waypoint = route.current
        lines = []
        if route.offset == 0:
            lines.append(plugin_tl("Start of the journey"))
        else:
            leg = []
            if waypoint.distance:
                leg.append(f"{waypoint.distance:.2f} LY")
            if waypoint.jumps > 1:
                leg.append(f"{waypoint.jumps} {plugin_tl('jumps')}")
            if leg:
                lines.append('  ·  '.join(leg))
        # LANG: Total jumps left on the route
        left = f"{plugin_tl('Estimated jumps left: ').strip()} {route.jumps_left}"
        if waypoint.distance_remaining is not None:
            left += f"  ·  {waypoint.distance_remaining + (waypoint.distance or 0):.0f} LY"
        lines.append(left)
        fuel_stop = route.jumps_to_fuel_stop()
        if fuel_stop:
            # LANG: Jumps left until the next fuel stop
            lines.append(f"{plugin_tl('Next Fuel stop')}: {fuel_stop} {plugin_tl('jumps')}")
        return lines

    def ask_clear_route(self):
        # LANG: Confirmation dialog for clearing route
        if askyesno(self.panel, "Side-Kick", plugin_tl("Are you sure you want to clear the current route?")):
            self.route = Route()
            self.panel.show_status('')
            self.save_route()
            self.refresh()

    def copy_waypoint(self):
        """Put the next system on the clipboard."""
        if not self.route:
            return
        name = self.route.current.system
        if sys.platform == 'linux':
            command = (os.getenv('EDMC_GALAXYGPS_XCLIP') or 'xclip -selection c').split()
            try:
                subprocess.run(command, input=name.encode('utf-8'), timeout=2)
            except (OSError, subprocess.SubprocessError) as e:
                logger.debug(f"Linux clipboard failed: {e}")
            return
        self.panel.clipboard_clear()
        self.panel.clipboard_append(name)
        self.panel.update_idletasks()

    def save_route(self):
        """Keep the route and position for the next EDMC start."""
        try:
            if self.route:
                self.route.save(self.route_path)
                with open(self.offset_path, 'w', encoding='utf-8') as fh:
                    fh.write(str(self.route.offset))
            else:
                for path in (self.route_path, self.offset_path):
                    if os.path.exists(path):
                        os.remove(path)
        except OSError as e:
            logger.warning(f"Could not save the route: {e}")

    def _load_saved_route(self):
        if not os.path.exists(self.route_path):
            return
        try:
            self.route = Route.load(self.route_path)
            with open(self.offset_path, encoding='utf-8') as fh:
                self.route.set_offset(int(fh.readline()))
        except (OSError, ValueError) as e:
            logger.warning(f"Could not fully restore the saved route: {e}")

    #   -- Windows --

    def show_route_window(self):
        if self.route:
            self.route_window.show(self.route)

    def open_options(self):
        if self._options_window and self._options_window.winfo_exists():
            raise_window(self._options_window)
        else:
            self._options_window = open_options_window(self.panel, self.ship_facts(), self.refresh)
