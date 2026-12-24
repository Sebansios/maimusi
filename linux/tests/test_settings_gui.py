"""Run under Xvfb with the system Python and GTK 3."""
import os
from pathlib import Path
import sys
import tempfile
import unittest
import time
from subprocess import CompletedProcess
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk
from settings_store import SettingsStore, session_options
from preferences import Preferences

class SettingsGuiTest(unittest.TestCase):
    def test_extension_requires_explicit_enable(self):
        with tempfile.TemporaryDirectory() as directory:
            state = {'enabled': False}
            calls = []
            def fake_run(args, **kwargs):
                calls.append(args)
                if args[1] == 'enable':
                    state['enabled'] = True
                    return CompletedProcess(args, 0, '', '')
                text = 'maimusi@sebansios.com\n' if '--enabled' not in args or state['enabled'] else ''
                return CompletedProcess(args, 0, text, '')
            with patch('shutil.which', return_value='/fake/gnome-extensions'), patch('subprocess.run', side_effect=fake_run):
                window = Preferences(store=SettingsStore(Path(directory) / 'settings.json'))
                window.show_all()
                while Gtk.events_pending(): Gtk.main_iteration()
                self.assertEqual(calls, [])
                window.check_extension()
                deadline = time.monotonic() + 3
                while not window.extension_enable_button.get_sensitive() and time.monotonic() < deadline:
                    while Gtk.events_pending(): Gtk.main_iteration()
                    time.sleep(.01)
                self.assertTrue(window.extension_enable_button.get_sensitive())
                self.assertFalse(any(a[1] == 'enable' for a in calls))
                window.extension_enable_button.clicked()
                deadline = time.monotonic() + 3
                while '활성화되어 있습니다' not in window.extension_label.get_text() and time.monotonic() < deadline:
                    while Gtk.events_pending(): Gtk.main_iteration()
                    time.sleep(.01)
                self.assertIn('활성화되어 있습니다', window.extension_label.get_text())
                self.assertEqual([a for a in calls if a[1] == 'enable'], [['/fake/gnome-extensions', 'enable', 'maimusi@sebansios.com']])
                window.destroy()

    def test_unavailable_light_model_can_return_to_kiwi(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / 'settings.json')
            store.update(lambda data: data.update(engine='light'))
            with patch.dict(sys.modules, {'adapter': SimpleNamespace(light_model_available=lambda: False)}):
                window = Preferences(store=store)
            window.show_all()
            self.assertEqual(window.controls['engine'].get_active_id(), 'light')
            window.controls['engine'].set_active_id('kiwi')
            self.assertEqual(store.load()['engine'], 'kiwi')
            window.destroy()

    def test_update_page_shows_the_version_and_opens_the_package(self):
        import platform_services
        found = {'status': 'available', 'version': '0.5.4', 'build': 40, 'notes': ['첫째 줄'], 'release': object()}
        def pump(done):
            deadline = time.monotonic() + 3
            while not done() and time.monotonic() < deadline:
                while Gtk.events_pending(): Gtk.main_iteration()
                time.sleep(.01)
        with tempfile.TemporaryDirectory() as directory, patch.object(platform_services, 'check_update', return_value=found), \
             patch.object(platform_services, 'download_update', return_value=Path(directory) / 'maimusi 1.deb'):
            window = Preferences(store=SettingsStore(Path(directory) / 'settings.json'), updates=True)
            window.show_all()
            pump(lambda: window.download_button.get_sensitive())
            self.assertEqual(window.notebook.get_current_page(), window.notebook.get_n_pages() - 1)
            self.assertIn('0.5.4', window.update_label.get_text()); self.assertIn('첫째 줄', window.update_label.get_text())
            self.assertFalse(window.install_button.get_sensitive())
            window.refresh_update()
            self.assertIn('0.5.4', window.update_label.get_text())
            window.pick_path = lambda *_: directory
            window.download_button.clicked()
            pump(lambda: window.install_button.get_sensitive())
            self.assertIn("sudo apt install '", window.update_label.get_text())
            with patch('preferences.Gio.AppInfo.launch_default_for_uri') as launch:
                window.install_button.clicked()
                self.assertTrue(launch.call_args.args[0].endswith('maimusi%201.deb'))
            window.destroy()
            while Gtk.events_pending(): Gtk.main_iteration()

    def test_window_save_and_runtime_projection(self):
        with tempfile.TemporaryDirectory() as directory:
            store = SettingsStore(Path(directory) / 'settings' / 'settings.json')
            window = Preferences(store=store, words=True)
            window.show_all()
            while Gtk.events_pending(): Gtk.main_iteration()
            self.assertEqual(window.notebook.get_current_page(), 1)
            self.assertTrue(window.controls['rightAltToggles'].get_active())
            window.controls['rightAltToggles'].set_active(False)
            self.assertFalse(store.load()['rightAltToggles'])
            window.controls['convertOnSpace'].set_active(False)
            while Gtk.events_pending(): Gtk.main_iteration()
            self.assertEqual(session_options(store.load())['convert_on_space'], '0')
            self.assertEqual(store.path.stat().st_mode & 0o777, 0o600)
            window.controls['rule.auxiliaries'].set_active_id('join')
            while Gtk.events_pending(): Gtk.main_iteration()
            self.assertEqual(store.load()['rule.auxiliaries'], 'join')
            store.update(lambda data: data.update({'convertOnSpace': True}))
            window.poll_settings()
            self.assertTrue(window.controls['convertOnSpace'].get_active())
            window.new_word.set_text('학교')
            window.word_add_button.clicked()
            self.assertIn('학교', store.load()['userWords'])
            window.words_view.get_selection().select_path(0)
            window.input_dialog = lambda _title, _fields: ['학교생활']
            window.edit_word()
            self.assertIn('학교생활', store.load()['userWords'])
            self.assertNotIn('학교', store.load()['userWords'])
            window.input_dialog = lambda _title, _fields: ['나는학교', '나는 학교']
            window.add_case()
            self.assertEqual(store.load()['learnedBoundaries'][0]['spaced'], '나는 학교')
            window.cases_view.get_selection().select_path(0)
            window.input_dialog = lambda _title, _fields: ['나는학교', '나 는학교']
            window.edit_case()
            self.assertEqual(store.load()['learnedBoundaries'][0]['spaced'], '나 는학교')
            window.controls['candidatePreset'].set_active_id('hanji')
            window.theme_widgets['padding'].set_value(11)
            while Gtk.events_pending(): Gtk.main_iteration()
            self.assertEqual(store.load()['candidatePreset'], 'custom')
            self.assertEqual(store.load()['candidateTheme']['padding'], 11)
            self.assertEqual(store.load()['candidateTheme']['corner'], 'square')
            window.theme_widgets['fontFamily'].set_active_id('')
            self.assertIsNone(store.load()['candidateTheme']['fontFamily'])
            window.notebook.set_current_page(0)
            while Gtk.events_pending(): Gtk.main_iteration()
            output = os.environ.get('MAIMUSI_SETTINGS_SCREENSHOT')
            if output:
                screen = window.get_window()
                image = Gdk.pixbuf_get_from_window(screen, 0, 0, window.get_allocated_width(), window.get_allocated_height())
                self.assertIsNotNone(image)
                image.savev(output, 'png', [], [])
            window.destroy()
            while Gtk.events_pending(): Gtk.main_iteration()

if __name__ == '__main__': unittest.main()
