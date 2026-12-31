"""Offers a new release when EDMC starts, and installs it if accepted."""
import tkinter as tk

from .. import _plugin_tl as plugin_tl
from ..background import run_in_background
from ..log import logger
from ..updater import find_update
from .dialogs import askyesno, showmessage
from .theming import create_window, show_window


def check_for_update(panel, installed_version, plugin_dir):
    def _checked(update, error):
        if error:
            logger.warning(f"Update check failed: {error}")
        elif update:
            _offer(panel, update)

    run_in_background(panel, lambda: find_update(installed_version, plugin_dir), _checked)


def _offer(panel, update):
    # LANG: Update notification dialog
    message = plugin_tl("New Side-Kick update available!") + f" ({update.version})\n"
    # LANG: Update installation instructions
    message += plugin_tl("If you choose to install it, you will have to restart EDMC for it to take effect.")
    # LANG: Prompt to install update
    message += (f"\n\n{update.changelog}" if update.changelog else "") + "\n\n" + plugin_tl("Install?")
    if not askyesno(panel, "Side-Kick", message):
        return

    waiting = create_window(panel, "Side-Kick")
    waiting.resizable(False, False)
    # LANG: Status text while update is downloading and installing
    tk.Label(waiting, text=plugin_tl("Downloading and installing update, please wait…"), padx=24, pady=16).pack()
    show_window(waiting)

    def _installed(_result, error):
        waiting.destroy()
        if error:
            logger.error("Side-Kick update failed", exc_info=error)
            # LANG: Shown when update download/install failed
            showmessage(panel, "Side-Kick", plugin_tl("Update failed. Check the EDMC log for details."))
            return
        # LANG: Shown after update install, before EDMC is closed
        showmessage(panel, "Side-Kick", plugin_tl("Update installed. EDMC will now close."))
        panel.winfo_toplevel().event_generate('<<Quit>>')  # EDMC's normal shutdown

    run_in_background(panel, update.install, _installed)
