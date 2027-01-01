"""Colours and themed building blocks. All of Side-Kick's colours come from here.

EDMC only themes the widgets of its main window, and it leaves alone any widget whose colours
were already set. So nothing here sets a colour until EDMC has loaded its theme.
"""
import sys
import tkinter as tk

from theme import theme  # type: ignore

from . import look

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
    if isinstance(widget, look.Drawn):
        widget.refresh()
        return
    if isinstance(widget, BorderedButton):
        look.style_button(widget.button, widget, widget.primary)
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
        look.style_tick(widget)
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
    """A flat, lightly filled button with a thin border. Native button borders stay white on dark themes."""

    def __init__(self, parent, padx=8, pady=3, primary=False, **options):
        super().__init__(parent, padx=1, pady=1)
        self.primary = primary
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


def window_is_topmost(window):
    """True when this toplevel is in the always-on-top band."""
    try:
        value = window.attributes('-topmost')
    except (tk.TclError, AttributeError):
        return False
    if isinstance(value, str):
        return value.lower() in ('1', 'true', 'yes')
    return bool(value)


def _iter_toplevels(widget):
    """Every mapped or withdrawn toplevel that belongs to this Tk application."""
    try:
        root = widget._root()
    except (tk.TclError, AttributeError):
        return
    stack = [root]
    seen = set()
    while stack:
        current = stack.pop()
        ident = str(current)
        if ident in seen:
            continue
        seen.add(ident)
        try:
            if current is root or isinstance(current, tk.Toplevel):
                yield current
            stack.extend(current.winfo_children())
        except tk.TclError:
            continue


def stacking_needed(owner, window=None):
    """True when a child must join the always-on-top band to stay visible.

    A normal window cannot sit above an always-on-top window, even with
    transient() and lift(). That includes EDMC's Always on top, this plugin's
    own windows, and another plugin's stay-on-top window in the same process.
    """
    try:
        if owner is not None and window_is_topmost(owner.winfo_toplevel()):
            return True
    except tk.TclError:
        pass
    start = owner if owner is not None else window
    if start is None:
        return False
    for top in _iter_toplevels(start):
        if window is not None and top is window:
            continue
        try:
            if top.winfo_viewable() and window_is_topmost(top):
                return True
        except tk.TclError:
            continue
    return False


def dialog_parent(widget, exclude=None):
    """The window a dialog should sit on.

    A modal window that currently holds the grab (EDMC Settings, or one of our
    own dialogs) wins, so a confirmation is not parented to the main window
    while Settings is in front of it. `exclude` is the window being placed, so
    a dialog that already holds the grab is not made transient to itself.
    """
    try:
        grab = widget.grab_current()
        if grab is not None:
            top = grab.winfo_toplevel()
            if top is not exclude and top.winfo_viewable():
                return top
    except tk.TclError:
        pass
    try:
        top = widget.winfo_toplevel()
    except tk.TclError:
        return widget
    return widget if top is exclude else top


def apply_stacking(window, owner=None):
    """Own `window` to `owner` and match the always-on-top band when needed."""
    preferred = owner if owner is not None else window.master
    owner = dialog_parent(preferred, exclude=window)
    if owner is window:
        owner = window.master.winfo_toplevel()
        if owner is window:
            owner = window.master
    try:
        window.transient(owner)
    except tk.TclError:
        pass
    try:
        window.attributes('-topmost', stacking_needed(owner, window))
    except tk.TclError:
        pass
    window._sidekick_owner = owner
    return owner


def raise_window(window, owner=None, focus=False):
    """Bring a window in front of its owner and any always-on-top window."""
    owner = apply_stacking(window, owner or getattr(window, '_sidekick_owner', None) or window.master)
    try:
        if not window.winfo_viewable():
            window.deiconify()
    except tk.TclError:
        return owner
    apply_stacking(window, owner)  # Some window managers drop -topmost while withdrawn
    try:
        window.lift(owner)
    except tk.TclError:
        try:
            window.lift()
        except tk.TclError:
            return owner
    if focus:
        try:
            window.focus_force()
        except tk.TclError:
            try:
                window.focus_set()
            except tk.TclError:
                pass
    return owner


def keep_window_in_front(window, owner=None):
    """Re-raise after map: always-on-top windows often restack a moment later."""
    if getattr(window, '_sidekick_keep_front', False):
        return
    window._sidekick_keep_front = True
    owner = owner or getattr(window, '_sidekick_owner', None)

    def _raise(event=None):
        if event is not None and getattr(event, 'widget', window) is not window:
            return
        if getattr(window, '_sidekick_raising', False):
            return
        try:
            if window.winfo_exists() and window.winfo_viewable():
                window._sidekick_raising = True
                try:
                    raise_window(window, owner)
                finally:
                    window._sidekick_raising = False
        except tk.TclError:
            pass

    window.bind('<Map>', _raise, add='+')
    window.bind('<FocusIn>', _raise, add='+')
    jobs = [window.after_idle(_raise), window.after(120, _raise)]

    def _cancel(event=None):
        if event is not None and getattr(event, 'widget', window) is not window:
            return
        for job in jobs:
            try:
                window.after_cancel(job)
            except tk.TclError:
                pass

    window.bind('<Destroy>', _cancel, add='+')


def raise_popup(popup, owner):
    """Show a borderless popup above its owner, matching always-on-top only when needed."""
    apply_stacking(popup, owner)
    try:
        popup.deiconify()
        popup.lift(owner.winfo_toplevel())
    except tk.TclError:
        try:
            popup.lift()
        except tk.TclError:
            pass


class temporary_topmost:
    """Pin `owner` for a native dialog or menu, then restore its previous state."""

    def __init__(self, owner):
        self.owner = dialog_parent(owner)
        self.previous = window_is_topmost(self.owner)
        self.changed = False

    def __enter__(self):
        if stacking_needed(self.owner) and not self.previous:
            try:
                self.owner.attributes('-topmost', True)
                self.owner.update_idletasks()
                self.owner.lift()
                self.changed = True
            except tk.TclError:
                pass
        try:
            self.owner.lift()
        except tk.TclError:
            pass
        return self.owner

    def __exit__(self, *_exc):
        try:
            if self.owner.winfo_exists():
                if self.changed:
                    self.owner.attributes('-topmost', self.previous)
                self.owner.lift()
        except tk.TclError:
            pass
        return False


def add_tooltip(widget, text):
    tip = []

    def _show(_event):
        if tip or not theme_ready():
            return
        owner = widget.winfo_toplevel()
        window = tk.Toplevel(owner)
        window.wm_overrideredirect(True)
        window.wm_geometry(f"+{widget.winfo_rootx() + 20}+{widget.winfo_rooty() + widget.winfo_height() + 2}")
        border = set_role(tk.Frame(window, padx=1, pady=1), LINE)
        border.pack()
        tk.Label(border, text=text, justify=tk.LEFT, wraplength=320, padx=6, pady=4).pack()
        apply_theme(window)
        raise_popup(window, owner)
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
    owner = dialog_parent(parent)
    window = tk.Toplevel(parent)
    window.withdraw()
    window.title(title)
    window.transient(owner)
    window._sidekick_owner = owner
    return window


def show_window(window, geometry=None):
    """Theme and show a window from create_window(), over its owner unless `geometry` is given."""
    apply_theme(window)
    window.update_idletasks()
    owner = getattr(window, '_sidekick_owner', None) or dialog_parent(window.master)
    if not geometry:
        x = owner.winfo_rootx() + (owner.winfo_width() - window.winfo_reqwidth()) // 2
        y = owner.winfo_rooty() + 60
        geometry = f"+{max(0, min(x, window.winfo_screenwidth() - window.winfo_reqwidth()))}+{max(0, y)}"
    window.geometry(geometry)
    _dark_title_bar(window)
    raise_window(window, owner)
    keep_window_in_front(window, owner)
