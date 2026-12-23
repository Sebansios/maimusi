"""Send compositor input to a real GTK client in the private Wayland session."""
import json
import os
from pathlib import Path
import subprocess
import time

import gi
gi.require_version('IBus', '1.0')
gi.require_version('GdkPixbuf', '2.0')
from gi.repository import GdkPixbuf, Gio, GLib, IBus


def main():
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    destination = 'org.gnome.Mutter.RemoteDesktop'
    path = bus.call_sync(destination, '/org/gnome/Mutter/RemoteDesktop', destination,
                         'CreateSession', None, None, Gio.DBusCallFlags.NONE, 20000, None).unpack()[0]
    interface = destination + '.Session'

    def call(method, arguments=None):
        return bus.call_sync(destination, path, interface, method, arguments, None,
                             Gio.DBusCallFlags.NONE, 10000, None)

    def key(keysym):
        for pressed in (True, False):
            call('NotifyKeyboardKeysym', GLib.Variant('(ub)', (keysym, pressed)))
        time.sleep(0.09)

    call('Start')
    app = subprocess.Popen(['/usr/bin/python3', 'linux/tests/desktop_gtk.py'])
    try:
        time.sleep(6)
        if app.poll() is not None:
            raise RuntimeError('Wayland GTK client exited before input')
        key(0xff1b)  # Close the isolated shell's initial overview.
        IBus.init()
        ibus = IBus.Bus.new()
        if not ibus.is_connected() or not ibus.set_global_engine('maimusi'):
            raise RuntimeError('Cannot select the isolated IBus engine')
        time.sleep(1)
        for character in 'sksmsgkrrydprksek':
            key(ord(character))
        key(0x20)
        time.sleep(3)
        key(0xff0d)
        time.sleep(2)
        result = Path(os.environ['TEST_RESULT']).read_text(encoding='utf-8')
        if result.strip() != '나는 학교에 간다':
            raise AssertionError('Wayland GTK committed unexpected text')
        print('PASS native GTK Wayland automatic spacing')
        for character in 'gkrry':
            key(ord(character))
        key(0x20)
        key(0x20)
        evidence = Path(os.environ['TEST_CANDIDATE_RESULT'])
        for _ in range(30):
            if evidence.is_file():
                candidate = json.loads(evidence.read_text(encoding='utf-8'))
                if (candidate['label'] == '學校'
                        and '#dce8e2' in candidate['style'].lower()
                        and '#f4f1e8' in candidate['selectedStyle'].lower()
                        and '축소' in candidate['actions']):
                    break
            time.sleep(0.2)
        else:
            raise AssertionError('GNOME candidate theme or segment controls were not applied')
        screenshot = Path(os.environ['TEST_CANDIDATE_SCREENSHOT'])
        for _ in range(30):
            if screenshot.exists() and screenshot.stat().st_size > 0:
                break
            time.sleep(0.2)
        else:
            raise AssertionError('Could not capture the open GNOME candidate window')
        image = GdkPixbuf.Pixbuf.new_from_file(str(screenshot))
        pixels = image.get_pixels()
        channels = image.get_n_channels()
        stride = image.get_rowstride()
        if not any(
            pixels[y * stride + x * channels:y * stride + x * channels + 3] == b'\xdc\xe8\xe2'
            for y in range(0, image.get_height(), 3)
            for x in range(0, image.get_width(), 3)
        ):
            raise AssertionError('The visible candidate background did not use the celadon color')
        key(0xff0d)
        for _ in range(20):
            if result + '學校' == Path(os.environ['TEST_RESULT']).read_text(encoding='utf-8'):
                break
            time.sleep(0.1)
        else:
            raise AssertionError('Wayland GTK did not commit the selected candidate')
        print('PASS native GTK Wayland candidate, celadon theme and segment controls')
    finally:
        if app.poll() is None:
            app.terminate()
        app.wait(timeout=5)
        call('Stop')


if __name__ == '__main__':
    main()
