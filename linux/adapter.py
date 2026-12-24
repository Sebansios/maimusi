"""IBus front end for the shared Rust session and isolated Python engine."""
import ctypes as C
import json
import os
import selectors
import subprocess
import threading
import time
from pathlib import Path

import gi
gi.require_version('IBus', '1.0')
from gi.repository import IBus, GLib, GObject

ROOT = Path(__file__).resolve().parent
LIB = C.CDLL(os.environ.get('MAIMUSI_CORE', str(ROOT / 'libhangul_core.so')))

class Output(C.Structure):
    _fields_ = [('consumed', C.c_bool), ('commit', C.c_char_p), ('preedit', C.c_char_p),
                ('preedit_utf16_len', C.c_uint32), ('highlight_start', C.c_int32),
                ('highlight_len', C.c_int32), ('candidate_count', C.c_uint32),
                ('candidate_index', C.c_int32)]

Callback = C.CFUNCTYPE(C.c_void_p, C.c_void_p, C.c_char_p)
class Backend(C.Structure):
    _fields_ = [('ctx', C.c_void_p), ('space', Callback), ('candidates', Callback)]

LIB.hc_session_new.restype = C.c_void_p
LIB.hc_session_free.argtypes = [C.c_void_p]
LIB.hc_session_set_option.argtypes = [C.c_void_p, C.c_char_p, C.c_char_p]
LIB.hc_session_set_option.restype = C.c_bool
LIB.hc_session_take_learning.argtypes = [C.c_void_p]
LIB.hc_session_take_learning.restype = C.c_char_p
LIB.hc_session_edit_selection.argtypes = [C.c_void_p, C.c_char_p, C.POINTER(Output)]
LIB.hc_session_segment_actions.argtypes = [C.c_void_p]
LIB.hc_session_segment_actions.restype = C.c_uint32
LIB.hc_spacer_load.argtypes = [C.c_char_p]
LIB.hc_spacer_load.restype = C.c_void_p
LIB.hc_spacer_space.argtypes = [C.c_void_p, C.c_char_p]
LIB.hc_spacer_space.restype = C.c_void_p
LIB.hc_spacer_free.argtypes = [C.c_void_p]
LIB.hc_string_free.argtypes = [C.c_void_p]
LIB.hc_session_key.argtypes = [C.c_void_p, C.c_uint32, C.c_uint32, C.POINTER(Backend), C.POINTER(Output)]
LIB.hc_session_commit.argtypes = [C.c_void_p, C.POINTER(Backend), C.POINTER(Output)]
LIB.hc_session_reset.argtypes = [C.c_void_p, C.POINTER(Output)]
LIB.hc_session_select_candidate.argtypes = [C.c_void_p, C.c_uint32, C.POINTER(Output)]
LIB.hc_session_candidate.argtypes = [C.c_void_p, C.c_uint32]
LIB.hc_session_candidate.restype = C.c_char_p
LIB.hc_session_candidate_note.argtypes = [C.c_void_p, C.c_uint32]
LIB.hc_session_candidate_note.restype = C.c_char_p

class Helper:
    def __init__(self):
        self.proc = None
        self.seq = 0
        self.buffer = b''
        self.ready = False
        self.retry_at = 0
        self.options = None
        self.configured = False
        self.last_use = time.monotonic()
        self.start()

    def start(self):
        # Idle time counts from here, or the idle timer would stop it right away.
        self.started_at = self.last_use = time.monotonic()
        self.configured = False
        try:
            self.proc = subprocess.Popen([str(ROOT / 'kiwi-python'), str(ROOT / 'engine/hangul_engine_main.py')],
                                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                         close_fds=True, bufsize=0)
            os.set_blocking(self.proc.stdout.fileno(), False)
            os.set_blocking(self.proc.stdin.fileno(), False)
        except OSError:
            self.proc = None

    def stop(self):
        if self.proc:
            self.proc.kill()
            self.proc.wait()
            self.proc.stdin.close()
            self.proc.stdout.close()
            self.proc = None
        self.ready = False
        self.buffer = b''
        self.retry_at = time.monotonic() + 2

    def line(self, deadline):
        if time.monotonic() >= deadline:
            raise TimeoutError
        if b'\n' not in self.buffer:
            with selectors.DefaultSelector() as sel:
                sel.register(self.proc.stdout, selectors.EVENT_READ)
                while b'\n' not in self.buffer:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError
                    if not sel.select(remaining):
                        raise TimeoutError
                    chunk = os.read(self.proc.stdout.fileno(), 65536)
                    if not chunk or len(self.buffer) + len(chunk) > 1048576:
                        raise ValueError
                    self.buffer += chunk
        if time.monotonic() >= deadline:
            raise TimeoutError
        line, self.buffer = self.buffer.split(b'\n', 1)
        result = json.loads(line)
        if time.monotonic() >= deadline:
            raise TimeoutError
        return result

    def set_options(self, options):
        if self.options != options:
            self.options = options
            self.configured = False

    def request(self, op, text=None, **fields):
        if not self.proc:
            if time.monotonic() >= self.retry_at:
                self.start()
                self.retry_at = time.monotonic() + 2
            return None
        try:
            if not self.ready:
                if time.monotonic() - self.started_at > 30:
                    self.stop()
                    return None
                with selectors.DefaultSelector() as sel:
                    sel.register(self.proc.stdout, selectors.EVENT_READ)
                    if not sel.select(0):
                        return None
                ready = self.line(time.monotonic() + 0.1)
                if ready.get('op') != 'ready' or not ready.get('ok'):
                    self.stop()
                    return None
                self.ready = True
            if op != 'configure' and getattr(self, 'options', None) is not None and not self.configured:
                if self.request('configure', **self.options) is None:
                    return None
                self.configured = True
            deadline = time.monotonic() + 2.0
            self.seq += 1
            req = {'id': self.seq, 'op': op, **fields}
            if text is not None:
                req['text' if op == 'space' else 'word'] = text
            data = (json.dumps(req, ensure_ascii=False) + '\n').encode()
            with selectors.DefaultSelector() as sel:
                sel.register(self.proc.stdin, selectors.EVENT_WRITE)
                while data:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError
                    if not sel.select(remaining):
                        raise TimeoutError
                    try:
                        data = data[os.write(self.proc.stdin.fileno(), data):]
                    except BlockingIOError:
                        continue
            while True:
                if time.monotonic() >= deadline:
                    raise TimeoutError
                reply = self.line(deadline)
                if time.monotonic() >= deadline:
                    raise TimeoutError
                if reply.get('id') == self.seq:
                    self.last_use = time.monotonic()
                    return reply if reply.get('ok') else None
                if reply.get('op') != 'ready':
                    raise ValueError
        except (OSError, ValueError, TimeoutError, BrokenPipeError):
            self.stop()
            return None

def light_model_path():
    data_dir = os.environ.get('XDG_DATA_HOME') or str(Path.home() / '.local/share')
    return Path(data_dir) / 'maimusi' / 'spacing.hspm'


def light_model_available():
    path = light_model_path()
    if not path.is_file():
        return False
    spacer = LIB.hc_spacer_load(os.fsencode(path))
    if not spacer:
        return False
    LIB.hc_spacer_free(spacer)
    return True


class Session:
    def __init__(self, helper):
        self.ptr = LIB.hc_session_new()
        self.helper = helper
        self.buffers = []
        self.settings = {}
        self.spacer = None
        self.model_path = None
        self.space_cb = Callback(self.space)
        self.candidates_cb = Callback(self.candidates)
        self.backend = Backend(None, self.space_cb, self.candidates_cb)

    def configure(self, options):
        for key, value in options.items():
            if not LIB.hc_session_set_option(self.ptr, key.encode(), (str(value).lower() if isinstance(value, bool) else str(value)).encode()):
                raise ValueError('unsupported session option')

    def set_settings(self, settings):
        self.settings = settings
        model = light_model_path()
        if self.model_path != str(model):
            if self.spacer:
                LIB.hc_spacer_free(self.spacer)
            self.model_path = str(model)
            self.spacer = LIB.hc_spacer_load(os.fsencode(model)) if model.is_file() else None
        elif self.spacer is None and model.is_file():
            self.spacer = LIB.hc_spacer_load(os.fsencode(model))

    def light_space(self, text):
        if not self.spacer:
            return None
        result = LIB.hc_spacer_space(self.spacer, text.encode('utf-8'))
        if not result:
            return None
        try:
            return C.string_at(result).decode('utf-8')
        finally:
            LIB.hc_string_free(result)

    def take_learning(self):
        raw = LIB.hc_session_take_learning(self.ptr)
        if not raw:
            return None
        value = raw.decode('utf-8')
        return value.split('\x1f', 1) if '\x1f' in value else None

    def edit_selection(self, text):
        out = Output()
        LIB.hc_session_edit_selection(self.ptr, text.encode('utf-8'), C.byref(out))
        return out

    def close(self):
        if self.spacer:
            LIB.hc_spacer_free(self.spacer)
            self.spacer = None
        if self.ptr:
            LIB.hc_session_free(self.ptr)
            self.ptr = None

    def result(self, text):
        self.buffers.append(C.create_string_buffer(text.encode('utf-8')))
        return C.addressof(self.buffers[-1])

    def space(self, _ctx, raw):
        try:
            text = raw.decode('utf-8')
            reply = None
            if self.settings.get('engine') != 'light' or not self.spacer:
                reply = self.helper.request('space', text)
            spaced = reply['text'] if reply else self.light_space(text)
            return self.result(spaced if spaced is not None else text)
        except Exception:
            return None

    def candidates(self, _ctx, raw):
        try:
            if not self.settings.get('candidatesEnabled', True) or (self.settings.get('engine') == 'light' and self.spacer):
                return None
            reply = self.helper.request('candidates', raw.decode('utf-8'))
            if not reply:
                return None
            return self.result('\n'.join(x + '\t' + n for x, n in zip(reply['items'], reply['notes'])))
        except Exception:
            return None

    def call(self, method, *args):
        self.buffers.clear()
        out = Output()
        if method == 'key':
            LIB.hc_session_key(self.ptr, *args, C.byref(self.backend), C.byref(out))
        elif method == 'commit':
            LIB.hc_session_commit(self.ptr, C.byref(self.backend), C.byref(out))
        elif method == 'reset':
            LIB.hc_session_reset(self.ptr, C.byref(out))
        else:
            LIB.hc_session_select_candidate(self.ptr, *args, C.byref(out))
        return out

def utf16_to_index(text, offset):
    units = 0
    for index, char in enumerate(text):
        if units >= offset:
            return index
        units += 2 if ord(char) > 0xffff else 1
    return len(text)

def open_preferences(*options, token=None):
    environment = dict(os.environ)
    if token:
        # Lets the window come to the front of a Wayland session.
        environment.update(XDG_ACTIVATION_TOKEN=token, DESKTOP_STARTUP_ID=token)
    try:
        subprocess.Popen([str(ROOT / 'maimusi-preferences'), *options], close_fds=True, env=environment,
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


class BackgroundServices:
    """Network and file synchronization never run on the IBus UI thread."""
    def __init__(self, store, notice=None):
        self.store = store
        self.notice = notice
        self.sync_lock = threading.Lock()
        self.update_lock = threading.Lock()
        self.pending = None
        self.signature = None
        self.update_retry_at = 0

    def observe(self, settings):
        relevant = {k: settings.get(k) for k in ('syncFolder', 'userWords', 'learnedBoundaries', 'wordbookStamps')}
        signature = json.dumps(relevant, sort_keys=True, ensure_ascii=False)
        if signature != self.signature:
            self.signature = signature
            if self.pending:
                GLib.source_remove(self.pending)
                self.pending = None
            if settings.get('syncFolder'):
                self.pending = GLib.timeout_add_seconds(3, self._sync_timeout)

    def _sync_timeout(self):
        self.pending = None
        self.sync()
        return False

    def sync(self):
        if not self.sync_lock.acquire(blocking=False):
            return
        def run():
            try:
                if not self.store.load().get('syncFolder'):
                    return
                from wordbook import sync_now
                updated = sync_now(self.store)
                relevant = {k: updated.get(k) for k in ('syncFolder', 'userWords', 'learnedBoundaries', 'wordbookStamps')}
                self.signature = json.dumps(relevant, sort_keys=True, ensure_ascii=False)
            except Exception as error:
                message = str(error) if type(error) is ValueError else type(error).__name__
                try:
                    self.store.update(lambda data: data.update(syncError=message))
                except Exception:
                    pass
            finally:
                self.sync_lock.release()
        threading.Thread(target=run, daemon=True).start()

    def check_update(self):
        if time.monotonic() < self.update_retry_at or not self.update_lock.acquire(blocking=False):
            return
        def run():
            try:
                settings = self.store.load()
                last = settings.get('updateLastCheck', 0)
                if not settings.get('updateAutoCheck', True) or (type(last) in (int, float) and time.time() - last < 86400):
                    return
                from platform_services import check_update
                version_file = ROOT / 'versions.json'
                build = int(json.loads(version_file.read_text(encoding='utf-8'))['build'])
                result = check_update(build)
                status, error = result['status'], ''
                if self.notice and status == 'available' and result['build'] != settings.get('updateSkippedBuild', 0):
                    GLib.idle_add(self.notice.offer, result['version'], result['build'])
            except Exception as exc:
                status, error = 'error', type(exc).__name__
            finally:
                try:
                    if 'status' in locals():
                        changes = {'updateStatus': status, 'updateError': error}
                        if status == 'error':
                            # Offline at login, for example: try again in three hours, not tomorrow.
                            self.update_retry_at = time.monotonic() + 3 * 3600
                        else:
                            changes['updateLastCheck'] = time.time()
                        self.store.update(lambda data: data.update(changes))
                except Exception:
                    pass
                self.update_lock.release()
        threading.Thread(target=run, daemon=True).start()

    def periodic(self):
        self.sync()
        self.check_update()
        return True

HELPER = None
SETTINGS = None
SERVICES = None
LAST_KEY = 0.0
class Engine(IBus.Engine):
    __gtype_name__ = 'MaimusiEngine'
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.session = Session(HELPER)
        self.settings = None
        self.settings_stamp = None
        self.private = False
        self.korean = True
        self.mode_shown = None
        self.right_alt = None  # 'alone' or 'used' while the key is held
        self.capabilities = 0
        self.converting = False
        self.preedit = ''
        self.candidate_index = -1
        self.candidate_count = 0
        self.cursor_rect = None
        self.candidate_window = None
        self.segment_actions_cache = None
        self.panel_theme_cache = None
        self.refresh_settings()

    def refresh_settings(self):
        if SETTINGS is None:
            return
        from settings_store import session_options, engine_options, SettingsError
        def stamp():
            try:
                st = SETTINGS.path.lstat()
                return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)
            except FileNotFoundError:
                return ('missing',)
        try:
            before = stamp()
            if self.settings is not None and getattr(self, 'settings_stamp', None) == before:
                return
            current = SETTINGS.load()
            after = stamp()
        except (SettingsError, OSError):
            # Do not replace the last known safe settings with malformed data.
            return
        # If a concurrent replace occurred during load, retry on the next key.
        self.settings_stamp = after if before == after else None
        if current != self.settings:
            self.settings = current
            if SERVICES is not None:
                SERVICES.observe(current)
            options = dict(session_options(current))
            if not current.get('candidatesEnabled', True):
                options['space_in_conversion'] = 'commit'
            self.session.configure(options)
            self.session.set_settings(current)
            HELPER.set_options(engine_options(current))
            if current.get('engine') == 'light' and self.session.spacer:
                HELPER.stop()

    def collect_learning(self):
        pair = self.session.take_learning()
        if not pair or self.private or not self.settings or not self.settings.get('rememberBoundaries', True):
            return
        reply = HELPER.request('learn', proposed=pair[0], accepted=pair[1])
        if reply:
            try:
                from wordbook import remember_learning
                remember_learning(SETTINGS, reply.get('cases', []), reply.get('words', []))
                self.refresh_settings()
            except Exception:
                pass

    def display(self, out):
        # Copy first: another call on the session may free these strings.
        commit = (out.commit or b'').decode()
        preedit = (out.preedit or b'').decode()
        if commit:
            self.commit_text(IBus.Text.new_from_string(commit))
        self.preedit = preedit
        self.converting = out.highlight_start >= 0
        marked = IBus.Text.new_from_string(preedit)
        if preedit:
            marked.append_attribute(IBus.AttrType.UNDERLINE, IBus.AttrUnderline.SINGLE, 0, len(preedit))
            if out.highlight_start >= 0 and out.highlight_len > 0:
                start = utf16_to_index(preedit, out.highlight_start)
                end = utf16_to_index(preedit, out.highlight_start + out.highlight_len)
                marked.append_attribute(IBus.AttrType.BACKGROUND, 0xcccccc, start, end)
        self.update_preedit_text_with_mode(marked, len(preedit), bool(preedit), IBus.PreeditFocusMode.COMMIT)
        self.candidate_index = out.candidate_index
        self.candidate_count = out.candidate_count
        items = [(LIB.hc_session_candidate(self.session.ptr, i) or b'').decode() for i in range(out.candidate_count)]
        notes = [(LIB.hc_session_candidate_note(self.session.ptr, i) or b'').decode() for i in range(out.candidate_count)]
        visible = out.candidate_index >= 0 and out.candidate_count > 0
        actions = LIB.hc_session_segment_actions(self.session.ptr) if not self.private else 0
        self.update_segment_actions(actions)
        custom = False
        if visible and self.cursor_rect and os.environ.get('DISPLAY') and not os.environ.get('WAYLAND_DISPLAY'):
            try:
                if self.candidate_window is None:
                    from candidate_window import CandidateWindow
                    self.candidate_window = CandidateWindow(self.select_from_panel, self.panel_action)
                custom = self.candidate_window.show(items, notes, out.candidate_index,
                            actions, self.settings or {}, self.cursor_rect)
            except Exception:
                if self.candidate_window:
                    self.candidate_window.hide()
        elif self.candidate_window:
            self.candidate_window.hide()
        if visible and not custom:
            from candidate_theme import theme_for
            theme = json.dumps(theme_for(self.settings or {}), ensure_ascii=False)
            if theme != self.panel_theme_cache:
                self.panel_theme_cache = theme
                self.update_property(self.panel_theme_property(theme))
        table = IBus.LookupTable.new(9, max(0, out.candidate_index), True, True)
        if not custom:
            for text, note in zip(items, notes):
                table.append_candidate(IBus.Text.new_from_string(text + ('  ' + note if note else '')))
        self.update_lookup_table(table, visible and not custom)
        consumed = bool(out.consumed)
        if commit:
            # After the text is out: the engine may take a moment to answer.
            self.collect_learning()
        return consumed

    def do_process_key_event(self, keyval, keycode, state):
        global LAST_KEY
        if state & IBus.ModifierType.RELEASE_MASK:
            if keyval != IBus.KEY_Alt_R or not self.right_alt:
                return False
            alone, self.right_alt = self.right_alt == 'alone', None
            if alone:
                self.toggle_mode()
            return True
        LAST_KEY = time.monotonic()
        self.refresh_settings()
        if self.private:
            return False
        if keyval == IBus.KEY_Hangul and not state & (IBus.ModifierType.CONTROL_MASK | IBus.ModifierType.MOD1_MASK):
            self.toggle_mode()
            return True
        # Compositors may report the Super key only as its real modifier, Mod4.
        others = IBus.ModifierType.MOD1_MASK | IBus.ModifierType.SUPER_MASK | IBus.ModifierType.META_MASK | IBus.ModifierType.MOD4_MASK
        if (keyval == IBus.KEY_Alt_R and self.settings and self.settings.get('rightAltToggles', True) and
                not state & (others | IBus.ModifierType.CONTROL_MASK | IBus.ModifierType.SHIFT_MASK)):
            # Switches on release, and only when no other key was pressed, so
            # Right Alt still works in shortcuts. The app does not see the key
            # itself: many open their menu bar when Alt is tapped.
            self.right_alt = 'alone'
            return True
        if self.right_alt:
            self.right_alt = 'used'
        if not self.korean:
            return False
        if (keyval in (IBus.KEY_r, IBus.KEY_R) and not self.preedit and
                state & IBus.ModifierType.CONTROL_MASK and state & IBus.ModifierType.SHIFT_MASK and
                not state & others and self.edit_surrounding_selection()):
            return True
        if keyval == IBus.KEY_Hangul_Hanja and self.settings and not self.settings.get('candidatesEnabled', True):
            return False
        if keyval == IBus.KEY_Hangul_Hanja:
            if not self.preedit:
                return False
            if not self.converting:
                self.session.configure({'convert_on_space': '1'})
                self.display(self.session.call('key', 1, 0))
                if self.settings:
                    from settings_store import session_options
                    self.session.configure(session_options(self.settings))
            return self.display(self.session.call('key', 10, 0))
        if keyval in (IBus.KEY_Shift_L, IBus.KEY_Shift_R, IBus.KEY_Control_L, IBus.KEY_Control_R,
                      IBus.KEY_Alt_L, IBus.KEY_Alt_R, IBus.KEY_Super_L, IBus.KEY_Super_R,
                      IBus.KEY_Meta_L, IBus.KEY_Meta_R, IBus.KEY_Caps_Lock):
            return False
        shift = bool(state & IBus.ModifierType.SHIFT_MASK)
        modifiers = state & (IBus.ModifierType.CONTROL_MASK | others)
        keys = {IBus.KEY_space: 2 if shift else 1, IBus.KEY_BackSpace: 3, IBus.KEY_Return: 4,
                IBus.KEY_KP_Enter: 4, IBus.KEY_Tab: 5, IBus.KEY_Escape: 6,
                IBus.KEY_Left: 12 if shift else 7, IBus.KEY_Right: 13 if shift else 8,
                IBus.KEY_Up: 11 if shift else 9, IBus.KEY_Down: 11 if shift else 10}
        if self.converting and self.settings and not self.settings.get('candidatesEnabled', True) and keyval in (IBus.KEY_Up, IBus.KEY_Down):
            self.display(self.session.call('commit'))
            return False
        char = IBus.keyval_to_unicode(keyval)
        if char and state & IBus.ModifierType.LOCK_MASK and char.isascii() and char.isalpha():
            # Caps Lock must not turn 가 into 까; only Shift selects ㄲ, ㄸ, ...
            char = char.swapcase()
        ch = ord(char) if char else 0
        kind = 11 if modifiers else keys.get(keyval, 0 if 32 < ch < 127 else 11)
        return self.display(self.session.call('key', kind, ch if kind == 0 else 0))

    def toggle_mode(self):
        self.display(self.session.call('commit'))
        self.korean = not self.korean
        self.update_mode()

    @staticmethod
    def mode_property(hangul):
        """The key 'InputMode' makes panels show the symbol in place of their icon."""
        label = IBus.Text.new_from_string('영문으로 전환' if hangul else '한글로 전환')
        tooltip = IBus.Text.new_from_string('매무시 · 한글' if hangul else '매무시 · 영문')
        prop = IBus.Property.new('InputMode', IBus.PropType.NORMAL, label, '', tooltip, True, True,
                                 IBus.PropState.UNCHECKED, None)
        prop.set_symbol(IBus.Text.new_from_string('가' if hangul else 'A'))
        return prop

    def update_mode(self):
        # Password fields always receive plain letters.
        hangul = self.korean and not self.private
        if hangul != self.mode_shown:
            self.mode_shown = hangul
            self.update_property(self.mode_property(hangul))

    def edit_surrounding_selection(self):
        if not self.capabilities & IBus.Capabilite.SURROUNDING_TEXT:
            return False
        text, cursor, anchor = self.get_surrounding_text()
        if text is None or cursor == anchor:
            return False
        contents = text.get_text()
        start, end = sorted((cursor, anchor))
        if start < 0 or end > len(contents) or end - start > 4096:
            return False
        selected = contents[start:end]
        if not selected or '\n' in selected or '\r' in selected:
            return False
        out = self.session.edit_selection(selected)
        if not out.consumed:
            return False
        self.delete_surrounding_text(start - cursor, end - start)
        self.display(out)
        return True

    def do_enable(self):
        self.register_menu()

    @staticmethod
    def segment_property(actions):
        return IBus.Property.new('maimusi.segment.actions', IBus.PropType.NORMAL,
                                 IBus.Text.new_from_string(str(actions)), '',
                                 IBus.Text.new_from_string(''), False, False,
                                 IBus.PropState.UNCHECKED, None)

    @staticmethod
    def panel_theme_property(theme):
        return IBus.Property.new('maimusi.candidate.theme', IBus.PropType.NORMAL,
                                 IBus.Text.new_from_string(theme), '',
                                 IBus.Text.new_from_string(''), False, False,
                                 IBus.PropState.UNCHECKED, None)

    def update_segment_actions(self, actions):
        if self.segment_actions_cache != actions:
            self.segment_actions_cache = actions
            self.update_property(self.segment_property(actions))

    def register_menu(self):
        items = IBus.PropList.new()
        self.mode_shown = self.korean and not self.private
        items.append(self.mode_property(self.mode_shown))
        for key, label in [('settings', '매무시 설정'), ('words', '단어 등록'), ('forget', '방금 기억한 것 잊기')]:
            items.append(IBus.Property.new(key, IBus.PropType.NORMAL, IBus.Text.new_from_string(label),
                                           '', IBus.Text.new_from_string(label), True, True,
                                           IBus.PropState.UNCHECKED, None))
        actions = LIB.hc_session_segment_actions(self.session.ptr) if not self.private else 0
        items.append(self.segment_property(actions))
        items.append(self.panel_theme_property(self.panel_theme_cache or '{}'))
        self.segment_actions_cache = actions
        self.register_properties(items)

    def do_property_activate(self, name, state):
        actions = {'maimusi.segment.shrink': (1, 12), 'maimusi.segment.expand': (2, 13),
                   'maimusi.segment.merge_previous': (4, 14), 'maimusi.segment.merge_next': (8, 15)}
        if name in actions:
            mask, key = actions[name]
            if not self.private and LIB.hc_session_segment_actions(self.session.ptr) & mask:
                self.display(self.session.call('key', key, 0))
        elif name == 'InputMode':
            if not self.private:
                self.toggle_mode()
        elif name in ('settings', 'words'):
            open_preferences(*(['--words'] if name == 'words' else []))
        elif name == 'forget' and SETTINGS is not None and not self.private:
            from wordbook import forget_last_learning
            forget_last_learning(SETTINGS)
            self.refresh_settings()

    def do_focus_in(self):
        self.refresh_settings()
        # Another context may have left its own menu and indicator in the panel.
        self.register_menu()
        if not self.private:
            # Subscribe before the shortcut: the first request is asynchronous.
            self.get_surrounding_text()
        if not self.private and (not self.settings or self.settings.get('engine') != 'light' or not self.session.spacer):
            if not HELPER.proc:
                HELPER.start()

    def do_set_capabilities(self, capabilities):
        self.capabilities = capabilities

    def do_set_content_type(self, purpose, hints):
        private = (purpose in (IBus.InputPurpose.PASSWORD, IBus.InputPurpose.PIN)
                   or bool(hints & IBus.InputHints.PRIVATE))
        if private and not self.private:
            self.display(self.session.call('reset'))
            self.session.take_learning()
        self.private = private
        self.update_mode()

    def do_set_cursor_location(self, x, y, w, h):
        self.cursor_rect = (x, y, w, h)

    def select_from_panel(self, index):
        self.display(self.session.call('select', index))
        return False

    def panel_action(self, action, value):
        if action == 'segment':
            self.display(self.session.call('key', value, 0))
        else:
            self.move_panel_cursor(value)
        return False

    def move_panel_cursor(self, target):
        if self.candidate_index < 0 or not 0 <= target < self.candidate_count:
            return
        delta = (target - self.candidate_index) % self.candidate_count
        if delta > self.candidate_count // 2:
            delta -= self.candidate_count
        if delta:
            direction = 10 if delta > 0 else 9
            for _ in range(abs(delta)):
                out = self.session.call('key', direction, 0)
            self.display(out)

    def do_cursor_up(self):
        if self.candidate_count:
            self.move_panel_cursor((self.candidate_index - 1) % self.candidate_count)

    def do_cursor_down(self):
        if self.candidate_count:
            self.move_panel_cursor((self.candidate_index + 1) % self.candidate_count)

    def move_panel_page(self, offset):
        if self.candidate_index < 0:
            return
        current, row = divmod(self.candidate_index, 9)
        pages = (self.candidate_count + 8) // 9
        if pages:
            target = min(((current + offset) % pages) * 9 + row, self.candidate_count - 1)
            self.move_panel_cursor(target)

    def do_page_up(self):
        self.move_panel_page(-1)

    def do_page_down(self):
        self.move_panel_page(1)

    def do_candidate_clicked(self, index, button, state):
        # IBus GTK CandidateArea sends the row within the displayed page.
        # GNOME's on-screen keyboard can send the absolute index.
        absolute = index if index >= 9 else (max(0, self.candidate_index) // 9) * 9 + index
        self.display(self.session.call('select', absolute))

    def do_focus_out(self):
        self.panel_theme_cache = None
        self.right_alt = None  # its release goes to another window
        if self.candidate_window:
            self.candidate_window.hide()
        # IBus has already committed the visible preedit. Only finalise a
        # conversion to extract boundary learning; never commit it twice.
        if self.converting:
            self.session.call('commit')
            self.collect_learning()
        self.display(self.session.call('reset'))

    def do_disable(self):
        self.display(self.session.call('commit'))

    def do_reset(self):
        if self.right_alt:
            self.right_alt = 'used'  # for example a click with Right Alt held
        self.display(self.session.call('reset'))

    def do_destroy(self):
        if self.candidate_window:
            self.candidate_window.close()
        self.session.close()
        super().do_destroy()

def main():
    global HELPER, SETTINGS, SERVICES
    from settings_store import SettingsStore
    SETTINGS = SettingsStore()
    IBus.init()
    HELPER = Helper()
    from update_notice import UpdateNotice
    SERVICES = BackgroundServices(SETTINGS, UpdateNotice(
        SETTINGS, lambda token: open_preferences('--updates', token=token), lambda: LAST_KEY))
    try:
        SERVICES.observe(SETTINGS.load())
    except Exception:
        pass
    # Login is busy and may still be offline.
    GLib.timeout_add_seconds(90, lambda: SERVICES.check_update())
    GLib.timeout_add_seconds(300, SERVICES.periodic)
    bus = IBus.Bus.new()
    if not bus.is_connected():
        HELPER.stop()
        return 1
    loop = GLib.MainLoop()
    bus.connect('disconnected', lambda *_: loop.quit())
    factory = IBus.Factory.new(bus.get_connection())
    factory.add_engine('maimusi', Engine.__gtype__)
    def unload_idle():
        try:
            settings = SETTINGS.load()
            minutes = settings.get('idleUnloadMinutes', 20)
            if type(minutes) is int and minutes > 0 and HELPER.proc and time.monotonic() - HELPER.last_use >= minutes * 60:
                HELPER.stop()
        except (OSError, ValueError):
            pass
        return True
    GLib.timeout_add_seconds(30, unload_idle)
    bus.request_name('org.freedesktop.IBus.Maimusi', 0)
    try:
        loop.run()
    finally:
        HELPER.stop()
    return 0
