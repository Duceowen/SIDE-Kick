"""
Window management utilities for creating windows.
"""

import tkinter as tk
from theme import theme  # type: ignore


def create_themed_window(parent, title, saved_positions=None):
    """
    Create a normal Toplevel window with native OS title bar (close/minimize/maximize).
    """
    window = tk.Toplevel(parent)
    window.title(title)
    window.withdraw()
    try:
        window.resizable(True, True)
    except Exception:
        pass
    try:
        window.transient(parent)
    except Exception:
        pass

    # Restore saved position/size if available
    if saved_positions and title in saved_positions:
        try:
            x, y, width, height = saved_positions[title]
            window.geometry(f'{width}x{height}+{x}+{y}')
        except Exception:
            window.geometry('1100x700')
    else:
        window.geometry('1100x700')

    def _on_close():
        if saved_positions is not None:
            try:
                window.update_idletasks()
                x = window.winfo_x()
                y = window.winfo_y()
                w = window.winfo_width()
                h = window.winfo_height()
                saved_positions[title] = (x, y, w, h)
            except Exception:
                pass
        try:
            window.withdraw()
        except Exception:
            pass
        try:
            window.after(10, window.destroy)
        except Exception:
            try:
                window.destroy()
            except Exception:
                pass

    window.protocol('WM_DELETE_WINDOW', _on_close)
    window._close_func = _on_close

    # Content frame
    content_frame = tk.Frame(window)
    content_frame.pack(fill=tk.BOTH, expand=True)
    try:
        theme.update(content_frame)
    except Exception:
        pass

    window.deiconify()
    try:
        window.lift()
    except Exception:
        pass
    return (window, content_frame)


def restore_window_position(window, title, saved_positions, default_width, default_height):
    """Restore window position/size if saved."""
    if saved_positions and title in saved_positions:
        try:
            x, y, w, h = saved_positions[title]
            window.geometry(f'{w}x{h}+{x}+{y}')
            return
        except Exception:
            pass
    try:
        window.geometry(f'{default_width}x{default_height}')
    except Exception:
        pass


def theme_colors(parent):
    """(background, foreground) of the current EDMC theme, read from a themed label."""
    try:
        probe = tk.Label(parent)
        theme.update(probe)
        bg, fg = probe.cget('background'), probe.cget('foreground')
        probe.destroy()
        return bg, fg
    except Exception:
        return '#1e1e1e', 'orange'


def blend_colors(widget, color_a, color_b, amount):
    """Colour a fraction of the way from color_a to color_b."""
    try:
        ra, ga, ba = (c / 65535 for c in widget.winfo_rgb(color_a))
        rb, gb, bb = (c / 65535 for c in widget.winfo_rgb(color_b))
        mix = lambda a, b: a + (b - a) * amount
        return '#%02x%02x%02x' % (int(mix(ra, rb) * 255), int(mix(ga, gb) * 255), int(mix(ba, bb) * 255))
    except Exception:
        return color_a
