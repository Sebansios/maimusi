"""Tell the user about a new version through the desktop's notification service.

A notification never takes the keyboard focus. It still waits for a pause in
typing, and every D-Bus call is asynchronous: this runs on the input method's
main loop, where a blocked call would hold up the user's keys.
"""
import time

from gi.repository import Gio, GLib

SERVICE = 'org.freedesktop.Notifications'
PATH = '/org/freedesktop/Notifications'
QUIET_SECONDS = 4
ACTIONS = ['default', '업데이트 열기', 'update', '업데이트', 'later', '나중에', 'skip', '이 버전 건너뛰기']


class UpdateNotice:
    def __init__(self, store, open_updates, last_key):
        self.store = store
        self.open_updates = open_updates  # called with an activation token or None
        self.last_key = last_key          # returns the time.monotonic() of the last key press
        self.bus = None
        self.timer = None
        self.id = 0
        self.build = 0
        self.version = ''
        self.token = None

    def offer(self, version, build):
        """Show the notice at the next pause in typing. Call on the main loop."""
        self.version, self.build = version, build
        if self.timer is None:
            self.timer = GLib.timeout_add_seconds(2, self._when_quiet)
        return False

    def _when_quiet(self):
        if time.monotonic() - self.last_key() < QUIET_SECONDS:
            return True
        self.timer = None
        if self.bus is None:
            Gio.bus_get(Gio.BusType.SESSION, None, self._connected)
        else:
            self._show()
        return False

    def _connected(self, _source, result):
        try:
            self.bus = Gio.bus_get_finish(result)
        except GLib.Error:
            return  # No session bus: the settings window still shows the new version.
        for signal, handler in (('ActivationToken', self._activation_token), ('ActionInvoked', self._action),
                                ('NotificationClosed', self._closed)):
            self.bus.signal_subscribe(SERVICE, SERVICE, signal, PATH, None, Gio.DBusSignalFlags.NONE, handler)
        self._show()

    def _show(self):
        # The body stands on its own: some desktops show no buttons.
        body = '설정 › 업데이트에서 바뀐 점을 보고 받을 수 있습니다.'
        hints = {'desktop-entry': GLib.Variant('s', 'maimusi-preferences')}
        arguments = GLib.Variant('(susssasa{sv}i)', ('매무시', self.id, 'input-keyboard', f'매무시 {self.version} 판이 나왔습니다',
                                                     body, ACTIONS, hints, -1))
        self.bus.call(SERVICE, PATH, SERVICE, 'Notify', arguments, GLib.VariantType('(u)'),
                      Gio.DBusCallFlags.NONE, 10000, None, self._shown)

    def _shown(self, bus, result):
        try:
            self.id = bus.call_finish(result).unpack()[0]
        except GLib.Error:
            self.id = 0

    def _activation_token(self, _bus, _sender, _path, _interface, _signal, parameters):
        notice, token = parameters.unpack()
        if notice == self.id and self.id:
            self.token = token

    def _action(self, _bus, _sender, _path, _interface, _signal, parameters):
        notice, action = parameters.unpack()
        if notice != self.id or not self.id:
            return
        token, self.token = self.token, None
        if action in ('default', 'update'):
            self.open_updates(token)
        elif action == 'skip':
            build = self.build
            try:
                self.store.update(lambda data: data.update(updateSkippedBuild=build))
            except (OSError, ValueError):
                pass
        # 'later' needs nothing: the next daily check offers the version again.
        self.bus.call(SERVICE, PATH, SERVICE, 'CloseNotification', GLib.Variant('(u)', (notice,)), None,
                      Gio.DBusCallFlags.NONE, 10000, None, None)

    def _closed(self, _bus, _sender, _path, _interface, _signal, parameters):
        if parameters.unpack()[0] == self.id:
            self.id = 0
