"""Colours and themed building blocks. All of Side-Kick's colours come from here.

EDMC only themes the widgets of its main window, and it leaves alone any widget whose colours
were already set. So nothing here sets a colour until EDMC has loaded its theme.
"""
import sys
import tkinter as tk

from theme import theme  # type: ignore

ERROR_COLOR = '#ff4d4d'

# Role of a widget, read by apply_theme(). Set with set_role().
LINE, DIM, HIGHLIGHT, ERROR, FILL = 'line', 'dim', 'highlight', 'error', 'fill'


def theme_ready():
    return bool(theme.current)


def theme_colors():
    """(background, foreground) of the current EDMC theme."""
    return theme.current.get('background') or 'grey4', theme.current.get('foreground') or 'orange'


def blend(widget, color_a, color_b, amount):
    """Colour a fraction of the way from color_a to color_b."""
    a, b = widget.winfo_rgb(color_a), widget.winfo_rgb(color_b)
    return '#%02x%02x%02x' % tuple(int(x + (y - x) * amount) >> 8 for x, y in zip(a, b))


def border_color(widget):
    return blend(widget, *theme_colors(), 0.35)


def dim_color(widget):
    return blend(widget, *theme_colors(), 0.6)


def set_role(widget, role):
    widget.sidekick_role = role
    return widget


def apply_theme(widget):
    """Colour a widget and everything inside it with the current EDMC theme."""
    if not theme_ready():
        return
    bg, fg = theme_colors()
    role = getattr(widget, 'sidekick_role', None)
    if role == DIM:
        fg = dim_color(widget)
    elif role == ERROR:
        fg = ERROR_COLOR
    elif role == HIGHLIGHT:
        fg = theme.current.get('highlight') or fg

    if isinstance(widget, (tk.Entry, tk.Listbox)):
        edge = border_color(widget)
        widget.configure(bg=bg, fg=fg, relief=tk.FLAT, bd=2, highlightthickness=1, highlightbackground=edge,
                         highlightcolor=fg, selectbackground=fg, selectforeground=bg)
        if isinstance(widget, tk.Entry):
            widget.configure(insertbackground=fg, disabledbackground=bg, disabledforeground=dim_color(widget))
            if hasattr(widget, 'refresh_color'):
                widget.refresh_color()
    elif isinstance(widget, tk.Checkbutton):
        widget.configure(bg=bg, fg=fg, activebackground=bg, activeforeground=fg, selectcolor=bg, highlightthickness=0)
    elif isinstance(widget, tk.Button):
        widget.configure(bg=bg, fg=fg, activebackground=fg, activeforeground=bg, disabledforeground=border_color(widget))
    elif isinstance(widget, tk.Text):
        widget.configure(bg=bg, fg=fg, relief=tk.FLAT, highlightthickness=0)
    elif isinstance(widget, tk.Label):
        widget.configure(bg=bg, fg=fg)
    elif isinstance(widget, (tk.Frame, tk.Toplevel)):
        color = {LINE: border_color(widget), FILL: fg, ERROR: fg}.get(role, bg)
        widget.configure(bg=color, highlightthickness=0)

    for child in widget.winfo_children():
        if not isinstance(child, tk.Toplevel):
            apply_theme(child)


class BorderedButton(tk.Frame):
    """A flat button with a thin border in the theme colour. Native button borders stay white on dark themes."""

    _BUTTON_OPTIONS = ('text', 'state', 'command')

    def __init__(self, parent, padx=6, pady=3, **options):
        super().__init__(parent, padx=1, pady=1)
        set_role(self, LINE)
        self.button = tk.Button(self, relief=tk.FLAT, overrelief=tk.FLAT, bd=0, highlightthickness=0,
                                padx=padx, pady=pady, **options)
        self.button.pack(fill=tk.BOTH, expand=True)

    def set(self, **options):
        """Change the button's text, state or command."""
        self.button.configure(**options)


def line(parent):
    """A thin horizontal divider."""
    return set_role(tk.Frame(parent, height=1), LINE)


class Bar(tk.Frame):
    """A thin horizontal gauge with a border."""

    def __init__(self, parent, height=8):
        super().__init__(parent, padx=1, pady=1)
        set_role(self, LINE)
        self.trough = tk.Frame(self, height=height)
        self.trough.pack(fill=tk.X, expand=True)
        self.fill = set_role(tk.Frame(self.trough), FILL)

    def set(self, fraction, low=False):
        """Fill the bar from 0 to 1. `low` turns it red."""
        self.fill.place(relwidth=max(0.0, min(fraction, 1.0)), relheight=1)
        set_role(self.fill, ERROR if low else FILL)
        apply_theme(self.fill)


def add_tooltip(widget, text):
    tip = []

    def _show(_event):
        if tip or not theme_ready():
            return
        window = tk.Toplevel(widget)
        window.wm_overrideredirect(True)
        window.wm_geometry(f"+{widget.winfo_rootx() + 20}+{widget.winfo_rooty() + widget.winfo_height() + 2}")
        window.attributes('-topmost', True)
        border = set_role(tk.Frame(window, padx=1, pady=1), LINE)
        border.pack()
        tk.Label(border, text=text, justify=tk.LEFT, wraplength=320, padx=6, pady=4).pack()
        apply_theme(window)
        tip.append(window)

    def _hide(_event):
        while tip:
            tip.pop().destroy()

    for target in (widget, *widget.winfo_children()):
        target.bind('<Enter>', _show, add='+')
        target.bind('<Leave>', _hide, add='+')
        target.bind('<Button-1>', _hide, add='+')
        target.bind('<Destroy>', _hide, add='+')


def _dark_title_bar(window):
    """Ask Windows for a dark title bar when the theme is dark (Windows 10 20H1 and later)."""
    if sys.platform != 'win32' or sum(window.winfo_rgb(theme_colors()[0])) > 3 * 0x7fff:
        return
    try:
        import ctypes
        DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        window.update_idletasks()
        handle = ctypes.windll.user32.GetParent(window.winfo_id())
        enabled = ctypes.c_int(1)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            handle, DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(enabled), ctypes.sizeof(enabled))
    except Exception:
        pass  # Older Windows: the title bar just stays light


def create_window(parent, title):
    """A hidden window, ready to fill. Call show_window() once its widgets are in place."""
    window = tk.Toplevel(parent)
    window.withdraw()
    window.title(title)
    window.transient(parent.winfo_toplevel())
    return window


def show_window(window, geometry=None):
    """Theme and show a window from create_window(), over the EDMC window unless `geometry` is given."""
    apply_theme(window)
    window.update_idletasks()
    if not geometry:
        root = window.master.winfo_toplevel()
        x = root.winfo_rootx() + (root.winfo_width() - window.winfo_reqwidth()) // 2
        y = root.winfo_rooty() + 60
        geometry = f"+{max(0, min(x, window.winfo_screenwidth() - window.winfo_reqwidth()))}+{max(0, y)}"
    window.geometry(geometry)
    _dark_title_bar(window)
    window.deiconify()
    window.lift()
