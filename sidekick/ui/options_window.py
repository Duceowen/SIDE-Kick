"""The plotting settings, as Side-Kick's own Options window and as a tab in EDMC's settings.

Both are views of settings.SettingsForm, so there is one set of values.
"""
import tkinter as tk
from tkinter import ttk

import myNotebook as nb  # type: ignore

from .. import _plugin_tl as plugin_tl
from .. import settings
from .dialogs import showmessage
from .theming import DIM, BorderedButton, create_window, line, set_role, show_window


def show_problems(parent, problems):
    # LANG: Added to the warning shown when some options could not be saved
    showmessage(parent, "Side-Kick", "\n".join(problems) + "\n\n" + plugin_tl("The previous values were kept."))


def open_options_window(parent, ship_facts, on_saved):
    """Open the Options window. `ship_facts` is [(label, value)] shown at the top."""
    form = settings.SettingsForm()
    # LANG: Title of the Options window
    window = create_window(parent, plugin_tl("Side-Kick Options"))
    window.resizable(False, False)

    frame = tk.Frame(window, padx=20, pady=16)
    frame.pack(fill=tk.BOTH, expand=True)
    frame.columnconfigure(1, weight=1, minsize=150)
    rows = iter(range(100))

    def _heading(text, first=False):
        tk.Label(frame, text=text, font=('TkDefaultFont', 11, 'bold')).grid(
            row=next(rows), columnspan=2, sticky=tk.W, pady=(0 if first else 20, 4))
        line(frame).grid(row=next(rows), columnspan=2, sticky=tk.EW, pady=(0, 8))

    # LANG: Options window heading above what was detected about the ship
    _heading(plugin_tl("Your ship"), first=True)
    for label, value in ship_facts:
        row = next(rows)
        set_role(tk.Label(frame, text=label), DIM).grid(row=row, column=0, sticky=tk.W, pady=2, padx=(0, 24))
        tk.Label(frame, text=value).grid(row=row, column=1, sticky=tk.W, pady=2)

    # LANG: Heading for the options that apply to every route
    _heading(plugin_tl("All routes"))
    for name, label in settings.route_fields():
        tk.Checkbutton(frame, text=label, variable=form.vars[name], anchor=tk.W, bd=0).grid(
            row=next(rows), columnspan=2, sticky=tk.W, pady=3)

    _heading(plugin_tl("Neutron Plotter"))
    for name, label in settings.neutron_fields():
        row = next(rows)
        tk.Label(frame, text=label).grid(row=row, column=0, sticky=tk.W, pady=4, padx=(0, 24))
        tk.Entry(frame, textvariable=form.vars[name], width=10).grid(row=row, column=1, sticky=tk.W, pady=4)
    set_role(tk.Label(frame, text=settings.range_hint(), justify=tk.LEFT, wraplength=340), DIM).grid(
        row=next(rows), columnspan=2, sticky=tk.W)

    _heading(plugin_tl("Exact Plotter"))
    for name, label in settings.exact_fields():
        tk.Checkbutton(frame, text=label, variable=form.vars[name], anchor=tk.W, bd=0).grid(
            row=next(rows), columnspan=2, sticky=tk.W, pady=3)

    def _save(_event=None):
        problems = form.save()
        on_saved()
        if problems:
            show_problems(window, problems)
        else:
            window.destroy()

    buttons = tk.Frame(frame)
    buttons.grid(row=next(rows), columnspan=2, sticky=tk.E, pady=(24, 0))
    # LANG: Options window button that saves the settings
    BorderedButton(buttons, text=plugin_tl("Save"), width=10, command=_save).pack(side=tk.LEFT, padx=(0, 8))
    BorderedButton(buttons, text=plugin_tl("Cancel"), width=10, command=window.destroy).pack(side=tk.LEFT)
    window.bind('<Return>', _save)
    window.bind('<Escape>', lambda _event: window.destroy())
    show_window(window)
    return window


def build_settings_tab(parent, version):
    """The Side-Kick tab in EDMC's settings. Returns (frame, form)."""
    form = settings.SettingsForm()
    frame = nb.Frame(parent)
    frame.columnconfigure(1, weight=1)
    rows = iter(range(1, 100))
    padx, pady = 10, 3

    def _wide(widget, **grid):
        widget.grid(row=next(rows), columnspan=2, padx=padx, sticky=tk.W, **{'pady': pady, **grid})

    _wide(nb.Label(frame, text=f"Side-Kick {version}"))
    # LANG: Settings tab, says that the Options window shows the same settings
    _wide(nb.Label(frame, text=plugin_tl("These are the same settings as the Options button in the main window.")))

    ttk.Separator(frame, orient=tk.HORIZONTAL).grid(row=next(rows), columnspan=2, padx=padx, pady=8, sticky=tk.EW)
    _wide(nb.Label(frame, text=plugin_tl("All routes")))
    for name, label in settings.route_fields():
        _wide(nb.Checkbutton(frame, text=label, variable=form.vars[name]))

    ttk.Separator(frame, orient=tk.HORIZONTAL).grid(row=next(rows), columnspan=2, padx=padx, pady=8, sticky=tk.EW)
    # LANG: Settings heading for Neutron Plotter options
    _wide(nb.Label(frame, text=plugin_tl("Neutron Plotter")))
    for name, label in settings.neutron_fields():
        row = next(rows)
        nb.Label(frame, text=label).grid(row=row, column=0, padx=padx, pady=pady, sticky=tk.W)
        nb.EntryMenu(frame, textvariable=form.vars[name], width=10).grid(
            row=row, column=1, padx=padx, pady=pady, sticky=tk.W)
    _wide(nb.Label(frame, text=settings.range_hint()))

    ttk.Separator(frame, orient=tk.HORIZONTAL).grid(row=next(rows), columnspan=2, padx=padx, pady=8, sticky=tk.EW)
    # LANG: Settings heading for Exact Plotter options
    _wide(nb.Label(frame, text=plugin_tl("Exact Plotter")))
    for name, label in settings.exact_fields():
        _wide(nb.Checkbutton(frame, text=label, variable=form.vars[name]))
    return frame, form
