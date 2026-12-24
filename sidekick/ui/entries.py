"""The destination box: a text entry with a placeholder and system name suggestions."""
import tkinter as tk

from .. import spansh
from ..background import run_in_background
from ..log import logger
from .theming import ERROR_COLOR, apply_theme, dim_color, theme_colors, theme_ready

MIN_LETTERS = 3
TYPING_PAUSE_MS = 300
MAX_SUGGESTIONS = 8


class SystemEntry(tk.Entry):
    """System name entry. Suggestions appear in `self.suggestions`, a Listbox the owner must grid."""

    def __init__(self, parent, placeholder, on_submit=None):
        self.var = tk.StringVar()
        super().__init__(parent, textvariable=self.var)
        self.placeholder = placeholder
        self._showing_placeholder = False
        self._error = False
        self._on_submit = on_submit
        self._pending = None
        self.suggestions = tk.Listbox(parent, activestyle='none', exportselection=False)

        self.menu = tk.Menu(self, tearoff=False)
        for label in ('Cut', 'Copy', 'Paste'):
            self.menu.add_command(label=label, command=lambda name=label: self.event_generate(f'<<{name}>>'))

        self.bind('<FocusIn>', self._focus_in)
        self.bind('<FocusOut>', self._focus_out)
        self.bind('<Button-3>', self._show_menu)
        self.bind('<KeyRelease>', self._typed)
        self.bind('<<Paste>>', lambda _event: self.after_idle(self._typed))
        self.bind('<Down>', lambda _event: self._select(1))
        self.bind('<Up>', lambda _event: self._select(-1))
        self.bind('<Return>', self._submit)
        self.bind('<Escape>', lambda _event: self.hide_suggestions())
        self.suggestions.bind('<ButtonRelease-1>', lambda _event: self._accept())
        self._show_placeholder()

    #   -- Text and colour --

    def text(self):
        """What the CMDR typed, or '' while the placeholder is showing."""
        return '' if self._showing_placeholder else self.var.get().strip()

    def set_placeholder(self, placeholder):
        self.placeholder = placeholder
        if self._showing_placeholder:
            self.var.set(placeholder)

    def set_error(self, error):
        self._error = error
        self.refresh_color()

    def refresh_color(self):
        if not theme_ready():
            return  # EDMC would take a colour set now as final and stop theming this box
        color = ERROR_COLOR if self._error else dim_color(self) if self._showing_placeholder else theme_colors()[1]
        self.configure(fg=color)

    def _show_placeholder(self):
        self._showing_placeholder = True
        self.var.set(self.placeholder)
        self.refresh_color()

    def _focus_in(self, _event=None):
        if self._showing_placeholder:
            self._showing_placeholder = False
            self.var.set('')
        self.set_error(False)

    def _focus_out(self, _event=None):
        self.after(150, self.hide_suggestions)  # Late enough for a click on the list to land first
        if not self.var.get().strip():
            self._show_placeholder()

    def _show_menu(self, event):
        self.focus_set()
        self.menu.tk_popup(event.x_root, event.y_root)

    #   -- Suggestions --

    def _typed(self, event=None):
        if event is not None and event.keysym in ('Up', 'Down', 'Return', 'Escape', 'Tab', 'Left', 'Right'):
            return
        self.set_error(False)
        if self._pending:
            self.after_cancel(self._pending)
        self._pending = self.after(TYPING_PAUSE_MS, self._look_up)

    def _look_up(self):
        self._pending = None
        text = self.text()
        if len(text) < MIN_LETTERS:
            self.hide_suggestions()
            return

        def _done(names, error):
            if error:
                logger.warning(f"System lookup failed: {error}")
            elif text == self.text() and self.focus_get() is self:
                self._show_suggestions(names)

        run_in_background(self, lambda: spansh.find_systems(text), _done, poll_ms=100)

    def _show_suggestions(self, names):
        names = list(dict.fromkeys(names))[:MAX_SUGGESTIONS]
        if not names or [n.lower() for n in names] == [self.text().lower()]:
            self.hide_suggestions()
            return
        self.suggestions.delete(0, tk.END)
        self.suggestions.insert(tk.END, *names)
        self.suggestions.configure(height=len(names))
        self.suggestions.grid()
        apply_theme(self.suggestions)

    def hide_suggestions(self):
        self.suggestions.grid_remove()

    def _select(self, step):
        if self.suggestions.winfo_ismapped():
            current = self.suggestions.curselection()
            index = current[0] + step if current else 0
            index = max(0, min(index, self.suggestions.size() - 1))
            self.suggestions.selection_clear(0, tk.END)
            self.suggestions.selection_set(index)
        return 'break'

    def _accept(self):
        chosen = self.suggestions.curselection()
        if chosen:
            self._showing_placeholder = False
            self.var.set(self.suggestions.get(chosen[0]))
            self.set_error(False)
            self.icursor(tk.END)
        self.hide_suggestions()
        return bool(chosen)

    def _submit(self, _event):
        if not (self.suggestions.winfo_ismapped() and self._accept()) and self._on_submit:
            self._on_submit()
