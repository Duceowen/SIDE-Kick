"""The destination box: a text entry with a placeholder and system name suggestions."""
import tkinter as tk

from .. import spansh
from ..background import run_in_background
from ..log import logger
from .theming import ERROR_COLOR, apply_theme, dim_color, raise_popup, temporary_topmost, theme_colors, theme_ready

MIN_LETTERS = 3
TYPING_PAUSE_MS = 300
MAX_SUGGESTIONS = 8


class SystemEntry(tk.Entry):
    """System name entry. Suggestions drop down over the window, so the window keeps its size."""

    def __init__(self, parent, placeholder, on_submit=None):
        self.var = tk.StringVar()
        super().__init__(parent, textvariable=self.var)
        self.placeholder = placeholder
        self._showing_placeholder = False
        self._error = False
        self._on_submit = on_submit
        self._pending = None
        owner = self.winfo_toplevel()
        self._popup = tk.Toplevel(owner)
        self._popup.withdraw()
        self._popup.wm_overrideredirect(True)
        self._popup.transient(owner)
        self.suggestions = tk.Listbox(self._popup, activestyle='none', exportselection=False)
        self.suggestions.pack(fill=tk.BOTH, expand=True)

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
        self.suggestions.bind('<Button-1>', self._clicked)
        self._window = self.winfo_toplevel()
        for event in ('<Configure>', '<Unmap>'):  # The list would stay behind when the window moves or closes
            self._window.bind(event, self._window_changed, add='+')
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
        with temporary_topmost(self):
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
        if not self.winfo_ismapped() or not names or [n.lower() for n in names] == [self.text().lower()]:
            self.hide_suggestions()
            return
        self.suggestions.delete(0, tk.END)
        self.suggestions.insert(tk.END, *names)
        self.suggestions.configure(height=len(names))
        apply_theme(self.suggestions)
        self._popup.update_idletasks()
        height = self.suggestions.winfo_reqheight()
        y = self.winfo_rooty() + self.winfo_height()
        if y + height > self.winfo_screenheight():  # No room below
            y = self.winfo_rooty() - height
        self._popup.wm_geometry(f"{self.winfo_width()}x{height}+{self.winfo_rootx()}+{y}")
        raise_popup(self._popup, self.winfo_toplevel())

    def hide_suggestions(self):
        self._popup.withdraw()

    def _window_changed(self, event):
        if event.widget is self._window and self._popup.winfo_exists():
            self.hide_suggestions()

    def _clicked(self, event):
        self.suggestions.selection_clear(0, tk.END)
        self.suggestions.selection_set(self.suggestions.nearest(event.y))
        self._accept()
        return 'break'  # Keeps the focus in the entry

    def _select(self, step):
        if self._popup.winfo_ismapped():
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
        if not (self._popup.winfo_ismapped() and self._accept()) and self._on_submit:
            self._on_submit()
