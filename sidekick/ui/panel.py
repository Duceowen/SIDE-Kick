"""Side-Kick's panel in the EDMC main window. It shows state and passes clicks on; plugin.py does the work."""
import tkinter as tk

from .. import _plugin_tl as plugin_tl
from ..fuel_alert import FUEL_WARN_PERCENT
from . import look
from .entries import SystemEntry
from .theming import DIM, ERROR, Bar, BorderedButton, add_tooltip, apply_theme, set_role, theme_ready


class WaypointCard(look.Drawn):
    """The next system on the route. A click copies its name."""

    def __init__(self, parent, command):
        super().__init__(parent)
        self.command = command
        self.heading = self.system = self.note = ''
        self.configure(height=round(look.fonts(self)['u'] * 2.4))

    def set(self, heading, system, note):
        self.heading, self.system, self.note = heading, system, note
        self.refresh()

    def shown(self):
        return self.heading, self.system, self.note

    def draw(self, p, f, width):
        u, hot = f['u'], self.hot == 'copy'
        tall = self.winfo_height()
        self.create_rectangle(0, 0, width - 1, tall - 1, fill=p['accent_tint'] if hot else p['tint'],
                              outline=p['accent'] if hot else p['edge'])
        x, right = u * 0.5, width - u * 0.5
        heading = look.fit(self.heading.upper(), f['head'], width * 0.6)
        self.create_text(x, u * 0.62, text=heading, font=f['head'], fill=p['dim'], anchor=tk.W)
        self.create_text(right, u * 0.62, text=look.fit(self.note, f['small'], right - x - f['head'].measure(heading) - u),
                         font=f['small'], fill=p['text'], anchor=tk.E)
        self.create_text(x, u * 1.6, text=look.fit(self.system.upper(), f['name'], right - x - u * 1.3), font=f['name'],
                         fill=p['accent'] if hot else p['text'], anchor=tk.W)
        look.GLYPHS['copy'](self, right - u * 0.35, u * 1.6, u * 0.4, p['accent'], max(1, round(u * 0.08)))
        self.zones.append((0, 0, width, tall, 'copy', self.command, ''))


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
        self.header = look.Header(self, "Side-Kick", 'route')

        # The route being followed
        self.route_frame = tk.Frame(self)
        self.route_frame.columnconfigure(1, weight=1)
        self.prev_btn = BorderedButton(self.route_frame, text="◀", width=2, command=lambda: plugin.step_route(-1))
        self.waypoint = WaypointCard(self.route_frame, plugin.copy_waypoint)
        self.next_btn = BorderedButton(self.route_frame, text="▶", width=2, command=lambda: plugin.step_route(1))
        self.prev_btn.grid(row=0, column=0, sticky=tk.NS)
        self.waypoint.grid(row=0, column=1, sticky=tk.EW, padx=4)
        self.next_btn.grid(row=0, column=2, sticky=tk.NS)
        self.route_bar = Bar(self.route_frame, height=3)
        self.route_bar.grid(row=1, column=0, columnspan=3, sticky=tk.EW, pady=(5, 0))
        self.progress_lbl = tk.Label(self.route_frame, justify=tk.LEFT, anchor=tk.W)
        self.progress_lbl.grid(row=2, column=0, columnspan=3, sticky=tk.W, pady=(3, 0))
        self.refuel_lbl = set_role(tk.Label(self.route_frame), ERROR)
        self.refuel_lbl.grid(row=3, column=0, columnspan=3, sticky=tk.W)

        # Plotting a new route
        self.search_frame = tk.Frame(self)
        self.search_frame.columnconfigure(0, weight=1)
        self.destination = SystemEntry(self.search_frame, plugin_tl("Destination"), on_submit=plugin.plot_route)
        self.plot_btn = BorderedButton(self.search_frame, command=plugin.plot_route, primary=True)
        self.destination.grid(row=0, column=0, sticky=tk.NSEW)
        self.plot_btn.grid(row=0, column=1, sticky=tk.NS, padx=(4, 0))
        self.plotters = look.Tabs(self, plugin.choose_plotter)

        self.status_lbl = tk.Label(self, justify=tk.LEFT, wraplength=360)

        # Shown in place of the plotter when the ship has no fuel scoop
        self.gauge_frame = tk.Frame(self)
        self.gauge_frame.columnconfigure(1, weight=1)
        self.gauge_range_lbl = tk.Label(self.gauge_frame)
        self.gauge_fuel_lbl = tk.Label(self.gauge_frame)
        self.gauge_jumps_lbl = tk.Label(self.gauge_frame)
        self.fuel_bar = Bar(self.gauge_frame)
        self.gauge_range_lbl.grid(row=0, column=0, sticky=tk.W)
        self.gauge_fuel_lbl.grid(row=0, column=1, sticky=tk.E)
        self.fuel_bar.grid(row=1, column=0, columnspan=2, sticky=tk.EW, pady=(2, 3))
        self.gauge_jumps_lbl.grid(row=2, column=0, columnspan=2, sticky=tk.W)

        wide = dict(column=0, columnspan=2, padx=4, sticky=tk.EW)
        self.header.grid(row=0, pady=(3, 0), **wide)
        self.route_frame.grid(row=1, pady=(5, 3), **wide)
        self.plotters.grid(row=2, **wide)
        self.search_frame.grid(row=3, pady=(4, 5), **wide)
        self.status_lbl.grid(row=8, **wide)
        self.gauge_frame.grid(row=9, pady=(3, 4), **wide)
        self.show_status('')

    def set_language(self):
        """Set all fixed text. Called again when the EDMC language changes."""
        self.destination.set_placeholder(plugin_tl("Destination"))
        # LANG: Shown on a waypoint where the route says to refuel
        self.refuel_lbl.configure(text=plugin_tl("Time to scoop some fuel"))
        self.refresh_header()

    def refresh_header(self):
        """The ship's range, or what is going on, and the buttons that fit the moment."""
        plugin = self.plugin
        if plugin.route:
            buttons = (
                # LANG: Button to open the route table
                ('view', plugin_tl("View route"), plugin.show_route_window, ''),
                # LANG: Button to clear the current route
                ('clear', plugin_tl("Clear route"), plugin.ask_clear_route, ''),
            )
        elif plugin.has_fuel_scoop is False:
            buttons = ()
        else:
            buttons = (
                # LANG: Button to import a route from a CSV file
                ('import', plugin_tl("Import CSV"), plugin.import_route, ''),
                # LANG: Button to open the Options window
                ('options', plugin_tl("Options"), plugin.open_options, ''),
            )
        if plugin.plotting:
            # LANG: Shown while a route is being calculated
            sub = plugin_tl("Calculating. This can take a few minutes.")
        elif plugin.has_fuel_scoop is False:
            # LANG: Shown over the fuel gauge when the ship has no fuel scoop
            sub = plugin_tl("No fuel scoop, plotting is off")
        else:
            sub = plugin.ship_summary()
        self.header.set(buttons=buttons, sub=sub)
        # LANG: Short name of the Exact Plotter, on its tab
        # LANG: Short name of the Neutron Plotter, on its tab
        self.plotters.set((('exact', plugin_tl("Exact")), ('neutron', plugin_tl("Neutron"))), plugin.plotter)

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
        has_scoop = plugin.has_fuel_scoop is not False  # None = loadout not known yet
        can_plot = has_scoop and not route  # While following a route, the plotter only takes up space

        _show(self.route_frame, route)
        _show(self.gauge_frame, not has_scoop)
        for widget in (self.search_frame, self.plotters):
            _show(widget, can_plot)
        if not can_plot:
            self.destination.hide_suggestions()
        if not has_scoop:
            self.refresh_gauge()

        self.refresh_header()
        # LANG: Button that calculates a route
        self.plot_btn.set(text=plugin_tl("Plot route"), state=tk.DISABLED if plugin.plotting else tk.NORMAL)

        if route:
            # LANG: Label above the next system on the route
            note, *progress = plugin.progress_lines()
            self.waypoint.set(plugin_tl('Next waypoint: ').strip().rstrip(':'), route.current.system, note)
            self.route_bar.set(route.offset / max(1, len(route) - 1))
            self.prev_btn.set(state=tk.NORMAL if route.offset else tk.DISABLED)
            self.next_btn.set(state=tk.DISABLED if route.at_last_waypoint else tk.NORMAL)
            self.progress_lbl.configure(text='\n'.join(progress))
            _show(self.progress_lbl, progress)
            _show(self.refuel_lbl, route.current.refuel and not plugin.route_finished)

    def refresh_gauge(self):
        """Jump range and fuel. Called on every fuel change, so it only touches the gauge."""
        plugin = self.plugin
        self.gauge_range_lbl.configure(text=f"{plugin_tl('Range')}: {plugin.range_now():.2f} LY")
        fuel, capacity = plugin.fuel_level()
        known = fuel is not None and capacity
        # LANG: Label for the fuel left in the main tank
        self.gauge_fuel_lbl.configure(text=f"{plugin_tl('Fuel')}: {fuel:.1f} / {capacity:g} t" if known else '')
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
