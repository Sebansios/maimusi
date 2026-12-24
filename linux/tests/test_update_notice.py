"""The new-version notice against a stand-in notification service on a private bus."""
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gi.repository import Gio, GLib
import update_notice
from settings_store import SettingsStore

INTERFACE = '''<node><interface name="org.freedesktop.Notifications">
<method name="Notify"><arg type="s" direction="in"/><arg type="u" direction="in"/><arg type="s" direction="in"/>
<arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="as" direction="in"/>
<arg type="a{sv}" direction="in"/><arg type="i" direction="in"/><arg type="u" direction="out"/></method>
<method name="CloseNotification"><arg type="u" direction="in"/></method></interface></node>'''


class NoticeTest(unittest.TestCase):
    def setUp(self):
        dbus = subprocess.Popen(['dbus-daemon', '--session', '--nofork', '--print-address'], stdout=subprocess.PIPE, text=True)
        self.addCleanup(lambda: (dbus.terminate(), dbus.wait(), dbus.stdout.close()))
        address = dbus.stdout.readline().strip()
        flags = Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION
        def connect(): return Gio.DBusConnection.new_for_address_sync(address, flags, None, None)
        self.server, client = connect(), connect()
        for bus in (self.server, client): self.addCleanup(bus.close_sync, None)
        self.shown, self.closed, self.opened = [], [], []
        def called(_bus, _sender, _path, _interface, method, parameters, invocation):
            if method == 'Notify':
                self.shown.append(parameters.unpack())
                invocation.return_value(GLib.Variant('(u)', (7,)))
            else:
                self.closed.append(parameters.unpack()[0])
                invocation.return_value(None)
        node = Gio.DBusNodeInfo.new_for_xml(INTERFACE)
        self.server.register_object(update_notice.PATH, node.interfaces[0], called, None, None)
        Gio.bus_own_name_on_connection(self.server, update_notice.SERVICE, Gio.BusNameOwnerFlags.NONE, None, None)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = SettingsStore(Path(directory.name) / 'settings.json')
        self.last_key = time.monotonic()
        self.notice = update_notice.UpdateNotice(self.store, self.opened.append, lambda: self.last_key)
        # Gio keeps one shared session connection per process; give the notice its own.
        for name, value in (('bus_get', lambda _type, _cancel, done: done(None, None)), ('bus_get_finish', lambda _result: client)):
            patcher = patch.object(update_notice.Gio, name, value)
            patcher.start(); self.addCleanup(patcher.stop)

    def pump(self, done, seconds=6):
        context, deadline = GLib.MainContext.default(), time.monotonic() + seconds
        while not done() and time.monotonic() < deadline:
            while context.iteration(False): pass
            time.sleep(.01)
        return done()

    def emit(self, signal, *values):
        self.server.emit_signal(None, update_notice.PATH, update_notice.SERVICE, signal, GLib.Variant('(us)', values))

    def show(self):
        self.last_key = 0
        self.notice.offer('0.5.4', 40)
        self.assertTrue(self.pump(lambda: self.notice.id == 7))

    def test_waits_for_a_pause_in_typing(self):
        self.last_key = time.monotonic() + 60
        self.notice.offer('0.5.4', 40)
        self.assertFalse(self.pump(lambda: self.shown, 2.6))
        self.last_key = 0
        self.assertTrue(self.pump(lambda: self.shown))
        name, _replaces, _icon, title, _body, actions, hints, _timeout = self.shown[0]
        self.assertEqual((name, title), ('매무시', '매무시 0.5.4 판이 나왔습니다'))
        self.assertEqual(actions[::2], ['default', 'update', 'later', 'skip'])
        self.assertEqual(hints['desktop-entry'], 'maimusi-preferences')

    def test_buttons(self):
        self.show()
        self.emit('ActionInvoked', 8, 'update')  # another program's notification
        self.emit('ActivationToken', 7, 'token-1')
        self.emit('ActionInvoked', 7, 'update')
        self.assertTrue(self.pump(lambda: self.closed == [7]))
        self.assertEqual(self.opened, ['token-1'])
        self.emit('ActionInvoked', 7, 'later')
        self.assertTrue(self.pump(lambda: len(self.closed) == 2))
        self.assertEqual(self.store.load()['updateSkippedBuild'], 0)
        self.emit('ActionInvoked', 7, 'skip')
        self.assertTrue(self.pump(lambda: len(self.closed) == 3))
        self.assertEqual(self.store.load()['updateSkippedBuild'], 40)
        self.assertEqual(self.opened, ['token-1'])


if __name__ == '__main__': unittest.main()
