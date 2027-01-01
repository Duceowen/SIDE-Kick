"""Message boxes in the EDMC theme."""
import tkinter as tk

from .. import _plugin_tl as plugin_tl
from .theming import BorderedButton, create_window, raise_window, show_window

MAX_LINES = 20  # longer messages (changelogs) scroll with the mouse wheel


def _show(parent, title, message, buttons):
    """Modal dialog. `buttons` is [(text, value)]; returns the value clicked, or the last one if closed."""
    window = create_window(parent, title)
    window.resizable(False, False)
    result = [buttons[-1][1]]

    def _close(value):
        result[0] = value
        window.destroy()

    body = tk.Frame(window, padx=20, pady=16)
    body.pack(fill=tk.BOTH, expand=True)
    if message.count('\n') + len(message) // 60 < MAX_LINES:
        tk.Label(body, text=message, justify=tk.LEFT, wraplength=420).pack(anchor=tk.W)
    else:
        text = tk.Text(body, wrap=tk.WORD, width=64, height=MAX_LINES, font='TkDefaultFont')
        text.insert('1.0', message)
        text.configure(state=tk.DISABLED)
        text.pack(fill=tk.BOTH, expand=True)

    row = tk.Frame(body)
    row.pack(anchor=tk.E, pady=(16, 0))
    for label, value in buttons:
        BorderedButton(row, text=label, width=10, command=lambda v=value: _close(v)).pack(side=tk.LEFT, padx=(8, 0))

    show_window(window)
    window.wait_visibility()
    raise_window(window, focus=True)
    window.grab_set()
    window.focus_force()
    window.bind('<Escape>', lambda _event: window.destroy())
    window.wait_window()
    return result[0]


def showmessage(parent, title, message):
    # LANG: OK button in dialogs
    _show(parent, title, message, [(plugin_tl("OK"), None)])


def askyesno(parent, title, message):
    # LANG: Yes button in confirmation dialogs
    # LANG: No button in confirmation dialogs
    return _show(parent, title, message, [(plugin_tl("Yes"), True), (plugin_tl("No"), False)])
