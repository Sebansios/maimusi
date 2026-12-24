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


def shell_state():
    try:
        return json.loads(Path(os.environ['TEST_SHELL_STATE']).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def wait_for(condition, what, seconds=8):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(0.1)
    raise AssertionError(f'{what}: {shell_state()}')


def shell_request(kind, value):
    path = Path(os.environ['TEST_SHELL_STATE'] + kind)
    part = path.with_name(path.name + '.part')
    part.write_text(value, encoding='utf-8')
    part.rename(path)


def capture_shell(variable):
    target = Path(os.environ[variable])
    shell_request('.shot', str(target))
    wait_for(target.is_file, 'No picture of the shell')


def check_mode_switch(key):
    result = Path(os.environ['TEST_RESULT'])
    before = result.read_text(encoding='utf-8')
    wait_for(lambda: shell_state().get('indicator') == '가', 'Indicator in Hangul mode')
    key(0xffea)  # Right Alt alone
    wait_for(lambda: shell_state().get('indicator') == 'A', 'Indicator in English mode')
    capture_shell('TEST_INDICATOR_SCREENSHOT')
    for character in 'rk':
        key(ord(character))
    # In a shortcut Right Alt stays a modifier: the app gets Alt+x, not x.
    key(0xffea, True); key(ord('x')); key(0xffea, False)
    key(0xffea)
    wait_for(lambda: shell_state().get('indicator') == '가', 'Indicator back in Hangul mode')
    for character in 'rk':
        key(ord(character))
    key(0xff0d)
    wait_for(lambda: result.read_text(encoding='utf-8') == before + 'rk가', 'Text typed around Right Alt')
    print('PASS Right Alt switches modes and the GNOME indicator follows')


def check_update_notice():
    # The shipped notice code against the real shell, without a published update.
    code = '''
import sys, time
sys.path.insert(0, sys.argv[1])
from gi.repository import GLib
from settings_store import SettingsStore
from update_notice import UpdateNotice
loop = GLib.MainLoop()
def opened(token):
    print('opened', bool(token), flush=True)
    loop.quit()
UpdateNotice(SettingsStore(), opened, lambda: 0).offer('0.5.4', 99)
GLib.timeout_add_seconds(25, loop.quit)
loop.run()
time.sleep(0.5)
'''
    app = subprocess.Popen(['/usr/bin/python3', '-c', code, os.environ['TEST_RUNTIME']], stdout=subprocess.PIPE, text=True)
    try:
        expected = {'title': '매무시 0.5.4 판이 나왔습니다', 'body': '설정 › 업데이트에서 바뀐 점을 보고 받을 수 있습니다.',
                    'actions': ['업데이트', '나중에', '이 버전 건너뛰기']}
        wait_for(lambda: expected in shell_state().get('notices', []), 'New-version notice', 12)
        time.sleep(0.6)
        capture_shell('TEST_NOTICE_SCREENSHOT')
        shell_request('.press', '업데이트')
        # GNOME hands out a token to raise the window only for an installed application.
        installed = Path('/usr/share/applications/maimusi-preferences.desktop').exists()
        answer = app.communicate(timeout=15)[0].strip()
        if answer != f'opened {installed}':
            raise AssertionError(f'The update button did not reach the input method: {answer!r}')
        print('PASS GNOME shows the new-version notice and its button opens the update page')
    finally:
        if app.poll() is None:
            app.kill()


def main():
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    destination = 'org.gnome.Mutter.RemoteDesktop'
    path = bus.call_sync(destination, '/org/gnome/Mutter/RemoteDesktop', destination,
                         'CreateSession', None, None, Gio.DBusCallFlags.NONE, 20000, None).unpack()[0]
    interface = destination + '.Session'

    def call(method, arguments=None):
        return bus.call_sync(destination, path, interface, method, arguments, None,
                             Gio.DBusCallFlags.NONE, 10000, None)

    def key(keysym, *only):
        for pressed in only or (True, False):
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
        check_mode_switch(key)
        check_update_notice()
    finally:
        if app.poll() is None:
            app.terminate()
        app.wait(timeout=5)
        call('Stop')


if __name__ == '__main__':
    main()
