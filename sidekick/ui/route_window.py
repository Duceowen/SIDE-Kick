"""The Route View window: the whole route as a table, with the next waypoint highlighted."""
import tkinter as tk
import urllib.parse
import webbrowser
from tkinter import font as tkfont
from tkinter import ttk

from .. import _plugin_tl as plugin_tl
from . import look
from .theming import blend, create_window, dim_color, raise_window, show_window, theme_colors

HIDDEN_COLUMNS = {'tritium in tank', 'tritium in market'}
TICK_COLUMNS = {'refuel', 'neutron star', 'is terraformable', 'icy ring', 'pristine', 'restock tritium'}
INARA_URL = "https://inara.cz/elite/starsystem/?search="
EDSM_URL = "https://www.edsm.net/en/system?systemName="


def _translated(header):
    known = {
        "System Name": plugin_tl("System Name"),
        "Distance": plugin_tl("Distance"),
        "Distance To Arrival": plugin_tl("Distance To Arrival"),
        "Distance Remaining": plugin_tl("Distance Remaining"),
        "Jumps": plugin_tl("Jumps"),
        "Fuel Left": plugin_tl("Fuel Left"),
        "Fuel Used": plugin_tl("Fuel Used"),
        "Refuel": plugin_tl("Refuel"),
        "Neutron Star": plugin_tl("Neutron Star"),
        "Icy Ring": plugin_tl("Icy Ring"),
        "Pristine": plugin_tl("Pristine"),
        "Restock Tritium": plugin_tl("Restock Tritium"),
        "Body Name": plugin_tl("Body Name"),
        "Body Subtype": plugin_tl("Body Subtype"),
        "Is Terraformable": plugin_tl("Is Terraformable"),
        "Estimated Scan Value": plugin_tl("Estimated Scan Value"),
        "Estimated Mapping Value": plugin_tl("Estimated Mapping Value"),
    }
    return known.get(header, header)


class RouteWindow:
    """Reused while open: refresh() moves the highlight, and reloads the table if the route changed."""

    def __init__(self, parent):
        self.parent = parent
        self.window = None
        self.tree = None
        self._route = None
        self._geometry = None
        self._shown_offset = None

    def is_open(self):
        return bool(self.window and self.window.winfo_exists())

    def show(self, route):
        if self.is_open():
            self.refresh(route)
            raise_window(self.window)
            return
        # LANG: Title of the route table window
        self.window = create_window(self.parent, plugin_tl("Route View"))
        self.window.protocol('WM_DELETE_WINDOW', self.close)
        self._load(route)
        show_window(self.window, self._geometry)
        self._highlight()

    def close(self):
        if self.is_open():
            self._geometry = self.window.geometry()
            self.window.destroy()
        self.window = self.tree = self._route = None

    def refresh(self, route):
        """Follow the route. Does nothing when the window is closed."""
        if not self.is_open():
            return
        if not route:
            self.close()
        elif route is self._route:
            if route.offset != self._shown_offset:
                self._highlight()
        else:
            self._load(route)
            self._highlight()

    def _load(self, route):
        self._route = route
        for child in self.window.winfo_children():
            child.destroy()
        self._style()

        columns = [c for c in route.columns if c.lower() not in HIDDEN_COLUMNS]
        frame = tk.Frame(self.window)
        frame.pack(fill=tk.BOTH, expand=True)
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        self.tree = tree = ttk.Treeview(frame, columns=['#', *columns, 'EDSM'], show='headings', height=24,
                                        selectmode='browse', style='SideKick.Treeview')
        tree.grid(row=0, column=0, sticky=tk.NSEW)
        for orient, command, option, place in (
            ('vertical', tree.yview, 'yscrollcommand', dict(row=0, column=1, sticky=tk.NS)),
            ('horizontal', tree.xview, 'xscrollcommand', dict(row=1, column=0, sticky=tk.EW)),
        ):
            bar = ttk.Scrollbar(frame, orient=orient, command=command, style=f'SideKick.{orient.title()}.TScrollbar')
            bar.grid(**place)
            tree.configure(**{option: lambda first, last, b=bar: _auto_hide(b, first, last)})

        previous = None
        for number, waypoint in enumerate(route.waypoints, start=1):
            values = [number]
            for column in columns:
                key = column.lower()
                value = waypoint.data.get(key, '')
                if key == 'system name':
                    value = '' if waypoint.system == previous else waypoint.system
                elif key in TICK_COLUMNS:
                    value = '✓' if str(value).strip().lower() in ('yes', 'true', '1') else ''
                values.append(value)
            previous = waypoint.system
            tree.insert('', tk.END, iid=str(number - 1), values=[*values, 'EDSM ↗'])

        measure = tkfont.nametofont('TkDefaultFont').measure
        for index, column in enumerate(tree['columns']):
            title = _translated(column)
            cells = (str(tree.set(item, column)) for item in tree.get_children()[:500])
            width = max([measure(title), *map(measure, cells)]) + 24
            key = column.lower()
            anchor = tk.CENTER if key in TICK_COLUMNS or key == 'edsm' else \
                tk.E if key == '#' or any(w in key for w in ('distance', 'fuel', 'jumps', 'value')) else tk.W
            tree.heading(column, text=title.upper(), anchor=anchor)
            tree.column(column, width=width, minwidth=width, anchor=anchor, stretch=key == 'system name')

        tree.bind('<Button-1>', self._clicked)
        tree.bind('<Motion>', lambda e: tree.configure(cursor='hand2' if self._link_at(e) else ''))

    def _style(self):
        """Styles for the table. Built from the 'clam' parts, as the native Windows ones ignore colours."""
        window, style = self.window, ttk.Style()
        bg, fg = theme_colors()
        head, thumb = blend(window, bg, fg, 0.12), blend(window, bg, fg, 0.4)
        if 'SideKick.Heading.cell' not in style.element_names():
            style.element_create('SideKick.Heading.cell', 'from', 'clam', 'Treeheading.cell')
            for name in ('Vertical', 'Horizontal'):
                for part in ('trough', 'thumb'):
                    style.element_create(f'SideKick.{name}.{part}', 'from', 'clam', f'{name}.Scrollbar.{part}')
        # Layouts belong to the active ttk theme, so set them every time
        style.layout('SideKick.Treeview', [('Treeview.treearea', {'sticky': 'nswe'})])
        style.layout('SideKick.Treeview.Heading', [
            ('SideKick.Heading.cell', {'sticky': 'nswe'}),
            ('Treeheading.padding', {'sticky': 'nswe', 'children': [('Treeheading.text', {'sticky': 'we'})]})])
        for name, sticky in (('Vertical', 'ns'), ('Horizontal', 'we')):
            style.layout(f'SideKick.{name}.TScrollbar', [(f'SideKick.{name}.trough', {'sticky': sticky, 'children': [
                (f'SideKick.{name}.thumb', {'expand': '1', 'sticky': 'nswe'})]})])
            style.configure(f'SideKick.{name}.TScrollbar', background=thumb, troughcolor=bg, bordercolor=bg,
                            lightcolor=thumb, darkcolor=thumb, gripcount=0)
            style.map(f'SideKick.{name}.TScrollbar', background=[('active', fg)])
        rowheight = tkfont.nametofont('TkDefaultFont').metrics('linespace') + 8
        style.configure('SideKick.Treeview', background=bg, fieldbackground=bg, foreground=fg, borderwidth=0,
                        rowheight=rowheight)
        style.map('SideKick.Treeview', background=[('selected', head)], foreground=[('selected', fg)])
        style.configure('SideKick.Treeview.Heading', background=bg, foreground=dim_color(window), bordercolor=bg,
                        lightcolor=bg, darkcolor=bg, borderwidth=1, padding=(4, 5), font=look.fonts(window)['head'])
        style.map('SideKick.Treeview.Heading', background=[('active', bg)])

    def _highlight(self):
        self._shown_offset = self._route.offset
        bg, fg = theme_colors()
        self.tree.tag_configure('passed', foreground=dim_color(self.window))
        accent = look.colors(self.window)
        self.tree.tag_configure('current', background=accent['accent_tint'], foreground=accent['accent'])
        for index in range(len(self._route)):
            tag = 'passed' if index < self._route.offset else 'current' if index == self._route.offset else ''
            self.tree.item(str(index), tags=(tag,) if tag else ())
        self.tree.see(str(self._route.offset))

    #   -- Links --

    def _link_at(self, event):
        """URL for the cell under the mouse, or None."""
        row, column = self.tree.identify_row(event.y), self.tree.identify_column(event.x)
        if not row or self.tree.identify_region(event.x, event.y) != 'cell':
            return None
        base = {'system name': INARA_URL, 'edsm': EDSM_URL}.get(self.tree.column(column, 'id').lower())
        return base + urllib.parse.quote(self._route.waypoints[int(row)].system) if base else None

    def _clicked(self, event):
        url = self._link_at(event)
        if url:
            webbrowser.open(url)


def _auto_hide(bar, first, last):
    if float(first) <= 0 and float(last) >= 1:
        bar.grid_remove()
    else:
        bar.grid()
    bar.set(first, last)
