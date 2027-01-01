"""Window stacking: parent, transient, and always-on-top inheritance.

These need Tk. Run: python3 -m unittest tests.test_windows
"""
import os
import sys
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_config = sys.modules.get('config')
if not isinstance(_config, types.ModuleType) or not hasattr(_config, 'config'):
    _config = types.ModuleType('config')
    sys.modules['config'] = _config
_config.appname = getattr(_config, 'appname', 'EDMC')
_config.user_agent = getattr(_config, 'user_agent', 'test')
if not hasattr(_config, 'config'):
    _config.config = types.SimpleNamespace(shutting_down=False, get_str=lambda *a, **k: '')
sys.modules.setdefault('timeout_session', types.ModuleType('timeout_session'))
_monitor = sys.modules.get('monitor')
if not isinstance(_monitor, types.ModuleType) or not hasattr(_monitor, 'monitor'):
    _monitor = types.ModuleType('monitor')
    _monitor.monitor = types.SimpleNamespace(state={})
    sys.modules['monitor'] = _monitor
_theme = sys.modules.get('theme')
if not isinstance(_theme, types.ModuleType) or not hasattr(_theme, 'theme'):
    _theme = types.ModuleType('theme')
    _theme.theme = types.SimpleNamespace(current=None)
    sys.modules['theme'] = _theme
_package = types.ModuleType('sidekick')
_package.__path__ = [os.path.join(ROOT, 'sidekick')]
_package._plugin_tl = lambda text: text
sys.modules['sidekick'] = _package

from sidekick.ui import dialogs, theming  # noqa: E402
from sidekick.ui.entries import SystemEntry  # noqa: E402


def _same_window(widget, other):
    return str(widget) == str(other)


def _tk_root():
    import tkinter as tk
    try:
        root = tk.Tk()
    except tk.TclError as exc:
        raise unittest.SkipTest(f'Tk display unavailable: {exc}') from exc
    root.withdraw()
    return root


class WindowStackingTest(unittest.TestCase):
    def setUp(self):
        self.root = _tk_root()
        self.root.deiconify()
        self.root.geometry('320x200+40+40')
        self.panel = __import__('tkinter').Frame(self.root)
        self.panel.pack()
        self.root.update()

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def _topmost_peer(self, title='Salty'):
        import tkinter as tk
        peer = tk.Toplevel(self.root)
        peer.title(title)
        peer.geometry('180x80+60+60')
        peer.attributes('-topmost', True)
        peer.lift()
        self.root.update()
        return peer

    def test_create_window_is_transient_to_the_owner(self):
        window = theming.create_window(self.panel, 'Side-Kick Options')
        self.assertTrue(_same_window(window.transient(), self.root))
        window.destroy()

    def test_plain_windows_are_not_always_on_top(self):
        window = theming.create_window(self.panel, 'Route View')
        theming.show_window(window)
        self.root.update()
        self.assertFalse(theming.window_is_topmost(window))
        window.destroy()

    def test_windows_join_the_topmost_band_when_edmc_is_always_on_top(self):
        self.root.attributes('-topmost', True)
        window = theming.create_window(self.panel, 'Side-Kick Options')
        theming.show_window(window)
        self.root.update()
        self.assertTrue(theming.window_is_topmost(window))
        self.assertTrue(_same_window(window.transient(), self.root))
        window.destroy()

    def test_windows_join_the_topmost_band_when_another_plugin_window_is(self):
        peer = self._topmost_peer()
        window = theming.create_window(self.panel, 'Side-Kick Options')
        theming.show_window(window)
        self.root.update()
        self.assertTrue(theming.stacking_needed(self.root, window))
        self.assertTrue(theming.window_is_topmost(window))
        peer.destroy()
        window.destroy()

    def test_confirmation_from_options_inherits_stacking(self):
        peer = self._topmost_peer()
        options = theming.create_window(self.panel, 'Side-Kick Options')
        theming.show_window(options)
        self.root.update()
        self.assertTrue(theming.window_is_topmost(options))

        seen = {}

        def _inspect():
            dialog = self.root.grab_current()
            seen['dialog'] = dialog
            if dialog is not None:
                top = dialog.winfo_toplevel()
                seen['topmost'] = theming.window_is_topmost(top)
                seen['transient'] = top.transient()
                top.destroy()

        self.root.after(80, _inspect)
        self.root.after(2000, lambda: seen.get('dialog') and seen['dialog'].winfo_exists() and seen['dialog'].destroy())
        dialogs.askyesno(options, 'Side-Kick', 'Clear the current route?')
        self.root.update()
        self.assertTrue(seen.get('topmost'))
        self.assertTrue(_same_window(seen.get('transient'), options))
        peer.destroy()
        options.destroy()

    def test_dialog_parents_to_the_grabbed_settings_window(self):
        import tkinter as tk
        settings = tk.Toplevel(self.root)
        settings.title('Settings')
        settings.geometry('240x160+80+80')
        settings.transient(self.root)
        settings.deiconify()
        settings.grab_set()
        self.root.update()
        self.assertEqual(theming.dialog_parent(self.panel), settings)

        window = theming.create_window(self.panel, 'Side-Kick')
        self.assertEqual(window._sidekick_owner, settings)
        self.assertTrue(_same_window(window.transient(), settings))
        window.destroy()
        settings.grab_release()
        settings.destroy()

    def test_raise_window_does_not_make_a_dialog_transient_to_itself(self):
        window = theming.create_window(self.panel, 'Side-Kick')
        theming.show_window(window)
        window.grab_set()
        theming.raise_window(window, focus=True)
        self.root.update()
        self.assertNotEqual(window.transient(), window)
        window.grab_release()
        window.destroy()

    def test_suggestions_popup_is_not_always_on_top_by_default(self):
        import tkinter as tk
        entry = SystemEntry(self.panel, 'Destination')
        entry.pack()
        self.root.update()
        self.assertFalse(theming.window_is_topmost(entry._popup))
        self.assertTrue(_same_window(entry._popup.transient(), self.root))
        entry._popup.destroy()

    def test_suggestions_popup_matches_a_topmost_peer(self):
        peer = self._topmost_peer()
        entry = SystemEntry(self.panel, 'Destination')
        entry.pack()
        self.root.update()
        entry._showing_placeholder = False
        entry.var.set('Sol')
        entry._show_suggestions(['Sol', 'Solati'])
        self.root.update()
        self.assertTrue(entry._popup.winfo_ismapped())
        self.assertTrue(theming.window_is_topmost(entry._popup))
        peer.destroy()
        entry._popup.destroy()

    def test_temporary_topmost_restores_the_owner(self):
        peer = self._topmost_peer()
        self.assertFalse(theming.window_is_topmost(self.root))
        with theming.temporary_topmost(self.panel):
            for _ in range(10):
                self.root.update()
                if theming.window_is_topmost(self.root):
                    break
            self.assertTrue(theming.window_is_topmost(self.root))
        for _ in range(10):
            self.root.update()
            if not theming.window_is_topmost(self.root):
                break
        self.assertFalse(theming.window_is_topmost(self.root))
        peer.destroy()

    def test_file_dialog_uses_the_owner_toplevel(self):
        sys.modules.setdefault('myNotebook', types.ModuleType('myNotebook'))
        from sidekick import plugin as plugin_mod

        captured = {}

        def _fake_open(**kwargs):
            captured.update(kwargs)
            return ''

        dummy = types.SimpleNamespace(panel=self.panel)
        with mock.patch.object(plugin_mod.filedialog, 'askopenfilename', side_effect=_fake_open):
            plugin_mod.SideKick.import_route(dummy)
        self.assertTrue(_same_window(captured.get('parent'), self.root))


class StackingHelperTest(unittest.TestCase):
    def test_window_is_topmost_reads_string_flags(self):
        widget = mock.Mock()
        widget.attributes.return_value = '1'
        self.assertTrue(theming.window_is_topmost(widget))
        widget.attributes.return_value = 0
        self.assertFalse(theming.window_is_topmost(widget))


if __name__ == '__main__':
    unittest.main()
