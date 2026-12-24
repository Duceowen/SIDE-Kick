"""Side-Kick's panel in the EDMC main window. It shows state and passes clicks on; plugin.py does the work."""
import tkinter as tk

from .. import _plugin_tl as plugin_tl
from ..fuel_alert import FUEL_WARN_PERCENT
from .entries import SystemEntry
from .theming import DIM, ERROR, Bar, BorderedButton, add_tooltip, apply_theme, set_role, theme_ready


class Panel(tk.Frame):
    def __init__(self, parent, plugin):
        super().__init__(parent)
        self.plugin = plugin
        self.columnconfigure(0, weight=1, uniform='main')
        self.columnconfigure(1, weight=1, uniform='main')
        self._build()
        self.set_language()
        self._theme_when_ready()

    def _build(self):
        plugin = self.plugin

        # The route being followed
        self.route_frame = tk.Frame(self)
        self.route_frame.columnconfigure(1, weight=1)
        self.prev_btn = BorderedButton(self.route_frame, text="◀", width=2, command=lambda: plugin.step_route(-1))
        self.waypoint_btn = BorderedButton(self.route_frame, command=plugin.copy_waypoint)
        self.next_btn = BorderedButton(self.route_frame, text="▶", width=2, command=lambda: plugin.step_route(1))
        self.prev_btn.grid(row=0, column=0, sticky=tk.NS)
        self.waypoint_btn.grid(row=0, column=1, sticky=tk.NSEW, padx=4)
        self.next_btn.grid(row=0, column=2, sticky=tk.NS)
        self.progress_lbl = tk.Label(self.route_frame, justify=tk.CENTER)
        self.progress_lbl.grid(row=1, column=0, columnspan=3, pady=(4, 0))
        self.refuel_lbl = set_role(tk.Label(self.route_frame), ERROR)
        self.refuel_lbl.grid(row=2, column=0, columnspan=3)

        # Plotting a new route
        self.from_lbl = tk.Label(self, anchor=tk.W)
        self.destination = SystemEntry(self, plugin_tl("Destination"), on_submit=plugin.plot_route)
        self.exact_btn = BorderedButton(self, command=lambda: plugin.choose_plotter('exact'))
        self.neutron_btn = BorderedButton(self, command=lambda: plugin.choose_plotter('neutron'))
        self.ship_lbl = set_role(tk.Label(self, anchor=tk.W), DIM)
        self.plot_btn = BorderedButton(self, command=plugin.plot_route)

        # Everything else
        self.tools_frame = tk.Frame(self)
        self.import_btn = BorderedButton(self.tools_frame, command=plugin.import_route)
        self.view_btn = BorderedButton(self.tools_frame, command=plugin.show_route_window)
        self.clear_btn = BorderedButton(self.tools_frame, command=plugin.ask_clear_route)
        self.options_btn = BorderedButton(self.tools_frame, command=plugin.open_options)
        for column, button in enumerate((self.import_btn, self.view_btn, self.clear_btn, self.options_btn)):
            button.grid(row=0, column=column, sticky=tk.EW, padx=(0 if column == 0 else 4, 0))
            self.tools_frame.columnconfigure(column, weight=1)

        self.status_lbl = tk.Label(self, justify=tk.LEFT, wraplength=360)

        # Shown in place of the plotter when the ship has no fuel scoop
        self.gauge_frame = tk.Frame(self)
        self.gauge_frame.columnconfigure(1, weight=1)
        self.gauge_name_lbl = tk.Label(self.gauge_frame)
        self.gauge_range_lbl = tk.Label(self.gauge_frame)
        self.gauge_fuel_lbl = tk.Label(self.gauge_frame)
        self.gauge_jumps_lbl = tk.Label(self.gauge_frame)
        self.fuel_bar = Bar(self.gauge_frame)
        self.no_scoop_lbl = set_role(tk.Label(self.gauge_frame), DIM)
        self.gauge_name_lbl.grid(row=0, column=0, sticky=tk.W, padx=(0, 12))
        self.gauge_range_lbl.grid(row=0, column=1, sticky=tk.E)
        self.gauge_jumps_lbl.grid(row=1, column=0, sticky=tk.W, padx=(0, 12))
        self.gauge_fuel_lbl.grid(row=1, column=1, sticky=tk.E)
        self.fuel_bar.grid(row=2, column=0, columnspan=2, sticky=tk.EW, pady=(2, 3))
        self.no_scoop_lbl.grid(row=3, column=0, columnspan=2, sticky=tk.W)

        wide = dict(column=0, columnspan=2, padx=4, sticky=tk.EW)
        self.route_frame.grid(row=0, pady=(4, 4), **wide)
        self.from_lbl.grid(row=1, pady=(4, 0), **wide)
        self.destination.grid(row=2, pady=(2, 4), **wide)
        self.destination.suggestions.grid(row=3, pady=(0, 4), **wide)
        self.destination.hide_suggestions()
        self.exact_btn.grid(row=4, column=0, padx=(4, 2), pady=(0, 4), sticky=tk.EW)
        self.neutron_btn.grid(row=4, column=1, padx=(2, 4), pady=(0, 4), sticky=tk.EW)
        self.ship_lbl.grid(row=5, **wide)
        self.plot_btn.grid(row=6, pady=4, **wide)
        self.tools_frame.grid(row=7, pady=(0, 4), **wide)
        self.status_lbl.grid(row=8, **wide)
        self.gauge_frame.grid(row=9, pady=(2, 4), **wide)
        self.show_status('')

    def set_language(self):
        """Set all fixed text. Called again when the EDMC language changes."""
        self.destination.set_placeholder(plugin_tl("Destination"))
        # LANG: Button to import a route from a CSV file
        self.import_btn.set(text=plugin_tl("Import CSV"))
        # LANG: Button to open the route table
        self.view_btn.set(text=plugin_tl("View route"))
        # LANG: Button to clear the current route
        self.clear_btn.set(text=plugin_tl("Clear route"))
        # LANG: Button to open the Options window
        self.options_btn.set(text=plugin_tl("Options"))
        # LANG: Shown on a waypoint where the route says to refuel
        self.refuel_lbl.configure(text=plugin_tl("Time to scoop some fuel"))
        # LANG: Shown under the fuel gauge when the ship has no fuel scoop
        self.no_scoop_lbl.configure(text=plugin_tl("No fuel scoop, plotting is off"))
        if not hasattr(self, '_tooltips'):
            self._tooltips = True
            # LANG: Exact Plotter button tooltip
            add_tooltip(self.exact_btn, plugin_tl(
                "Plots every jump using your exact ship build and fuel. "
                "Only scoop at the marked fuel stops, or the route will no longer match your fuel."))
            # LANG: Neutron Plotter button tooltip
            add_tooltip(self.neutron_btn, plugin_tl(
                "Plots from neutron star to neutron star using your ship's full-tank jump range."))

    #   -- Theme --

    def _theme_when_ready(self):
        # EDMC loads its theme after creating the plugins, and again each time its window is restored
        if theme_ready():
            self.apply_theme()
            self.winfo_toplevel().bind('<Map>', self._window_restored, add='+')
        else:
            self.after(50, self._theme_when_ready)

    def _window_restored(self, event):
        if event.widget is self.winfo_toplevel():
            self.after(100, self.apply_theme)

    def apply_theme(self):
        apply_theme(self)

    #   -- State --

    def refresh(self):
        """Show the plugin's current state."""
        plugin, route = self.plugin, self.plugin.route
        can_plot = plugin.has_fuel_scoop is not False  # None = loadout not known yet

        _show(self.route_frame, route)
        _show(self.gauge_frame, not can_plot)
        _show(self.tools_frame, can_plot or route)
        for widget in (self.from_lbl, self.destination, self.exact_btn, self.neutron_btn, self.ship_lbl, self.plot_btn):
            _show(widget, can_plot)
        if not can_plot:
            self.destination.hide_suggestions()
            self.refresh_gauge()

        # LANG: Label for the CMDR's current system, where the route starts
        # LANG: Shown when the CMDR's current system is not known
        self.from_lbl.configure(text=f"{plugin_tl('From:')} {plugin.current_system or plugin_tl('Unknown')}")
        self.ship_lbl.configure(text=plugin.ship_summary())
        for button, name, label in ((self.exact_btn, 'exact', plugin_tl("Exact Plotter")),
                                    (self.neutron_btn, 'neutron', plugin_tl("Neutron Plotter"))):
            button.set(text=f"{'●' if plugin.plotter == name else '○'} {label}")
        # LANG: Button text while a route is being calculated
        # LANG: Button that calculates a route
        self.plot_btn.set(text=plugin_tl("Calculating...") if plugin.plotting else plugin_tl("Plot route"),
                          state=tk.DISABLED if plugin.plotting else tk.NORMAL)
        for button in (self.view_btn, self.clear_btn):
            button.set(state=tk.NORMAL if route else tk.DISABLED)

        if route:
            # LANG: Label above the next system on the route
            self.waypoint_btn.set(text=f"{plugin_tl('Next waypoint: ').strip()}\n{route.current.system}")
            self.prev_btn.set(state=tk.NORMAL if route.offset else tk.DISABLED)
            self.next_btn.set(state=tk.DISABLED if route.at_last_waypoint else tk.NORMAL)
            self.progress_lbl.configure(text='\n'.join(plugin.progress_lines()))
            _show(self.refuel_lbl, route.current.refuel and not plugin.route_finished)

    def refresh_gauge(self):
        """Ship name, jump range and fuel. Called on every fuel change, so it only touches the gauge."""
        plugin = self.plugin
        self.gauge_name_lbl.configure(text=plugin.ship_name())
        self.gauge_range_lbl.configure(text=f"{plugin_tl('Range')}: {plugin.range_now():.2f} LY")
        fuel, capacity = plugin.fuel_level()
        known = fuel is not None and capacity
        # LANG: Label for the fuel left in the main tank
        self.gauge_fuel_lbl.configure(text=f"{plugin_tl('Fuel')}: {fuel:.1f} / {capacity:g} t" if known else '')
        _show(self.gauge_fuel_lbl, known)
        _show(self.fuel_bar, known)
        jumps = plugin.full_jumps_left()
        # LANG: Number of full-range jumps the remaining fuel is enough for
        self.gauge_jumps_lbl.configure(text=f"{plugin_tl('Full jumps left')}: {jumps}")
        _show(self.gauge_jumps_lbl, jumps is not None)
        if known:
            self.fuel_bar.set(fuel / capacity, low=fuel < capacity * FUEL_WARN_PERCENT / 100)

    def show_status(self, text, error=False):
        """Message under the buttons. Empty text hides it."""
        set_role(self.status_lbl, ERROR if error else None)
        self.status_lbl.configure(text=text)
        apply_theme(self.status_lbl)
        _show(self.status_lbl, text)


def _show(widget, visible):
    if visible:
        widget.grid()
    else:
        widget.grid_remove()
