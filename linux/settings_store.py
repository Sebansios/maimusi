"""Private, concurrent settings storage shared by the IBus engine and UI."""
import copy
import fcntl
import json
import os
from pathlib import Path
import re
import stat
import unicodedata

MAX_BYTES = 4 * 1024 * 1024
MAX_WORDS = 5000
MAX_LEARNED = 2000
DEFAULTS = {
    'convertOnSpace': True, 'spaceInConversion': 'cycle',
    'enterPassesThrough': False, 'spaceImplicitCommits': True, 'candidatesEnabled': True,
    'rejoinAfterBackspace': True,
    'hanjaForms': 'education', 'hanjaPresentation': 'hanja', 'symbolConsonants': False,
    'romanRevised': 'pronunciation', 'romanMcCune': '1939', 'romanYale': 'wu',
    'hanjaGlossSearch': False, 'idleUnloadMinutes': 20, 'rule.auxiliaries': 'separate',
    'rule.compound': 'model', 'rule.number_units': 'model', 'rule.existing_spaces': 'preserve',
    'rememberBoundaries': True, 'candidatePreset': 'glass', 'candidateTextSize': 'normal',
    'fontAutoDownload': True, 'updateAutoCheck': True, 'userWords': [], 'learnedBoundaries': [],
    'wordbookStamps': {}, 'lastLearned': {}, 'syncFolder': '', 'deviceID': '', 'syncLast': 0,
    'syncError': '', 'updateLastCheck': 0, 'updateStatus': '', 'updateError': '',
    # Many Korean laptops send Right Alt for their 한/영 key, and no Linux driver
    # translates it as the Windows one does. So this is on here, off on Windows.
    'rightAltToggles': True, 'updateSkippedBuild': 0,
}
_ENUMS = {
    'spaceInConversion': {'cycle', 'commit'},
    'hanjaForms': {'education', 'ks'},
    'hanjaPresentation': {'hanja', 'hangul_hanja', 'hanja_hangul', 'hangulhanja'},
    'romanRevised': {'pronunciation', 'hyphen', 'spelling'},
    'romanMcCune': {'1939', '1984', '1984plain', 'north'},
    'romanYale': {'wu', 'u'},
    'rule.auxiliaries': {'separate', 'join', 'join_all', 'model'}, 'rule.compound': {'separate', 'join', 'model'},
    'rule.number_units': {'separate', 'join', 'model'}, 'rule.existing_spaces': {'preserve', 'normalize'},
    'candidatePreset': {'glass', 'lacquer', 'hanji', 'ink', 'celadon', 'strip', 'quiet', 'classic', 'custom'},
    'candidateTextSize': {'normal', 'large', 'xlarge'},
    'updateStatus': {'', 'available', 'up_to_date', 'unavailable', 'error'},
}

class SettingsError(ValueError):
    """Settings are unsafe, malformed, or unavailable; no data was replaced."""

def _validate(data):
    if not isinstance(data, dict):
        raise SettingsError('설정은 JSON 객체여야 합니다')
    for key, default in DEFAULTS.items():
        if key not in data: continue
        value = data[key]
        if type(value) is not type(default):
            # syncLast can hold fractional seconds.
            if key not in ('syncLast', 'updateLastCheck') or type(value) not in (int, float):
                raise SettingsError(f'잘못된 설정: {key}')
        if key in _ENUMS and value not in _ENUMS[key]:
            raise SettingsError(f'잘못된 선택: {key}')
    for key in ('syncLast', 'updateLastCheck'):
        if not 0 <= data.get(key, 0) <= 253402300799:
            raise SettingsError('설정 시간 정보가 올바르지 않습니다')
    if not 0 <= data.get('idleUnloadMinutes', 20) <= 1440:
        raise SettingsError('엔진 종료 시간 범위가 잘못되었습니다')
    words = data.get('userWords', [])
    if len(words) > MAX_WORDS or any(type(w) is not str or not 2 <= len(w) <= 40 or not all(c.isalnum() or unicodedata.category(c).startswith("M") or c in "-·’'" for c in w) for w in words):
        raise SettingsError('사용자 사전 형식이나 개수가 올바르지 않습니다')
    cases = data.get('learnedBoundaries', [])
    if len(cases) > MAX_LEARNED:
        raise SettingsError('기억한 경계가 너무 많습니다')
    for c in cases:
        if type(c) is not dict or set(c) != {'compact', 'spaced'}:
            raise SettingsError('기억한 경계 형식이 올바르지 않습니다')
        compact, spaced = c['compact'], c['spaced']
        if (type(compact) is not str or type(spaced) is not str or not 2 <= len(compact) <= 40
                or not all(c.isalnum() or unicodedata.category(c).startswith("M") or c in "-·’'" for c in compact) or spaced.replace(' ', '') != compact
                or '  ' in spaced):
            raise SettingsError('기억한 경계 형식이 올바르지 않습니다')
    stamps = data.get('wordbookStamps', {})
    for key, stamp in stamps.items():
        if (not isinstance(key, str) or not key.startswith(('w:', 'b:'))
                or not isinstance(stamp, dict) or type(stamp.get('removed')) is not bool
                or type(stamp.get('at')) not in (int, float)
                or not 0 <= stamp['at'] <= 253402300799):
            raise SettingsError('사용자 사전 변경 기록이 올바르지 않습니다')
    last = data.get('lastLearned', {})
    for key in ('cases', 'words'):
        items = last.get(key, [])
        if not isinstance(items, list) or len(items) > (MAX_LEARNED if key == 'cases' else MAX_WORDS) or any(type(v) is not str for v in items):
            raise SettingsError('마지막 학습 기록이 올바르지 않습니다')
    theme = data.get('candidateTheme')
    if theme is not None:
        if not isinstance(theme, dict): raise SettingsError('후보창 설정이 올바르지 않습니다')
        enums = {'corner': {'squircle','rounded','square'}, 'backdrop': {'menu','popover','hud','glass','clearGlass','solid'},
                 'selection': {'fill','underline','bar'}, 'layout': {'vertical','horizontal'}}
        colors = {'background','border','text','secondary','selectionColor','selectionText'}
        numbers = {'radius': (0,24), 'fontSize': (12,24), 'padding': (2,16)}
        flags = {'showNumbers','showNotes','showTools','showHint'}
        allowed = set(enums) | colors | set(numbers) | flags | {'fontFamily'}
        if set(theme) - allowed: raise SettingsError('알 수 없는 후보창 설정입니다')
        for k, v in theme.items():
            if k in enums and (type(v) is not str or v not in enums[k]): raise SettingsError('잘못된 후보창 선택입니다')
            if k in colors and v is not None and (type(v) is not str or not re.fullmatch(r'#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?', v)):
                raise SettingsError('후보창 색상이 올바르지 않습니다')
            if k in numbers and (type(v) not in (int,float) or not numbers[k][0] <= v <= numbers[k][1]): raise SettingsError('후보창 크기가 올바르지 않습니다')
            if k in flags and type(v) is not bool: raise SettingsError('후보창 표시 설정이 올바르지 않습니다')
            if k == 'fontFamily' and v is not None and (type(v) is not str or len(v) > 128): raise SettingsError('글꼴 이름이 올바르지 않습니다')
    return data

def session_options(settings):
    return {'layout': 'dubeolsik', 'convert_on_space': '1' if settings.get('convertOnSpace', True) else '0',
            'space_in_conversion': settings.get('spaceInConversion', 'cycle'),
            'enter_passes_through': '1' if settings.get('enterPassesThrough', False) else '0',
            'space_implicit_commits': '1' if settings.get('spaceImplicitCommits', True) else '0',
            'rejoin_after_backspace': '1' if settings.get('rejoinAfterBackspace', True) else '0',
            'roman_revised': settings.get('romanRevised', 'pronunciation'),
            'roman_mccune': settings.get('romanMcCune', '1939'),
            'roman_yale': settings.get('romanYale', 'wu')}

def engine_options(settings):
    return {'spacing': {'auxiliaries': settings.get('rule.auxiliaries', 'separate'),
                        'compound': settings.get('rule.compound', 'model'),
                        'number_units': settings.get('rule.number_units', 'model'),
                        'existing_spaces': settings.get('rule.existing_spaces', 'preserve'),
                        # The engine skips entries it cannot use (SpacingPreferences.from_host).
                        'words': list(settings.get('userWords', [])),
                        'learned': copy.deepcopy(settings.get('learnedBoundaries', []))},
            'hanja_forms': settings.get('hanjaForms', 'education'),
            'hanja_presentation': settings.get('hanjaPresentation', 'hanja'),
            'symbol_consonants': settings.get('symbolConsonants', False),
            'hanja_gloss': settings.get('hanjaGlossSearch', False)}

def rules_text(spacing):
    """`engine_options()['spacing']`을 코어가 읽는 줄(`이름<TAB>값`)로 적는다(core/src/spacing/rules.rs)."""
    lines = [f'{key}\t{value}' for key, value in spacing.items() if type(value) is str]
    lines += [f'word\t{word}' for word in spacing['words']]
    lines += [f"learned\t{case['compact']}\t{case['spaced']}" for case in spacing['learned']]
    return '\n'.join(lines)

class SettingsStore:
    def __init__(self, path=None):
        config = os.environ.get('XDG_CONFIG_HOME')
        if not config or not os.path.isabs(config):
            config = str(Path.home() / '.config')
        self.path = Path(path) if path is not None else Path(config) / 'maimusi' / 'settings.json'
        if not self.path.is_absolute() or '..' in self.path.parts:
            raise SettingsError('설정 경로는 절대 경로여야 합니다')
        # The user may keep ~/.config behind a symlink (dotfile managers, moved
        # home). Follow links up to there, never for our own directory or file.
        parent = self.path.parent
        self.path = Path(os.path.realpath(parent.parent)) / parent.name / self.path.name

    def _directory(self, create):
        fd = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
        try:
            for part in self.path.parent.parts[1:]:
                try:
                    child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                except FileNotFoundError:
                    if not create: raise
                    try: os.mkdir(part, 0o700, dir_fd=fd)
                    except FileExistsError: pass
                    child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
                os.close(fd)
                fd = child
            return fd
        except BaseException:
            os.close(fd)
            raise

    def _exists(self, directory):
        try:
            os.stat(self.path.name, dir_fd=directory, follow_symlinks=False)
            return True
        except FileNotFoundError:
            return False

    def _read(self, directory):
        try:
            fd = os.open(self.path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)
        except FileNotFoundError:
            return copy.deepcopy(DEFAULTS)
        try:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_BYTES:
                raise SettingsError('안전하지 않거나 너무 큰 설정 파일입니다')
            with os.fdopen(fd, 'rb', closefd=False) as stream:
                raw = stream.read(MAX_BYTES + 1)
            if len(raw) > MAX_BYTES: raise SettingsError('설정 파일이 너무 큽니다')
            try:
                data = json.loads(raw.decode('utf-8'), parse_constant=lambda _: (_ for _ in ()).throw(ValueError('nonfinite')))
            except (UnicodeError, ValueError, RecursionError) as exc:
                raise SettingsError('설정 파일을 읽을 수 없습니다') from exc
            _validate(data)
            # 0.5.4까지 있던 「경량 엔진」은 변환 후보 프로그램을 띄우지 않는 선택이었다. 그 뜻만 이어받는다.
            if data.pop('engine', None) == 'light':
                data['candidatesEnabled'] = False
            result = copy.deepcopy(DEFAULTS)
            result.update(data)
            return result
        finally:
            os.close(fd)

    def load(self):
        try:
            directory = self._directory(False)
        except FileNotFoundError:
            return copy.deepcopy(DEFAULTS)
        except OSError as exc:
            raise SettingsError('설정 경로를 열 수 없습니다') from exc
        try:
            return self._read(directory)
        except OSError as exc:
            raise SettingsError('설정 파일을 열 수 없습니다') from exc
        finally:
            os.close(directory)

    def _open_lock(self, directory):
        flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
        # Processes creating the file at the same moment can get ENOENT (seen on macOS); it exists on the next try.
        for _ in range(20):
            try: return os.open('.settings.lock', flags, 0o600, dir_fd=directory)
            except FileNotFoundError: pass
        return os.open('.settings.lock', flags, 0o600, dir_fd=directory)

    def update(self, edit):
        try:
            directory = self._directory(True)
            try:
                lock = self._open_lock(directory)
                try:
                    info = os.fstat(lock)
                    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1: raise SettingsError('안전하지 않은 잠금 파일입니다')
                    os.fchmod(lock, 0o600)
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    data = self._read(directory)
                    before = copy.deepcopy(data)
                    changed = edit(data)
                    if changed is not None:
                        if type(changed) is not dict: raise SettingsError('설정 수정 결과가 올바르지 않습니다')
                        data = changed
                    _validate(data)
                    if data == before and self._exists(directory): return data
                    payload = (json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',', ':')) + '\n').encode('utf-8')
                    if len(payload) > MAX_BYTES: raise SettingsError('설정 파일이 너무 큽니다')
                    # Random exclusive file, opened relative to the already checked directory.
                    name = '.settings-' + os.urandom(16).hex()
                    temp = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=directory)
                    try:
                        with os.fdopen(temp, 'wb') as stream:
                            stream.write(payload); stream.flush(); os.fsync(stream.fileno())
                        os.replace(name, self.path.name, src_dir_fd=directory, dst_dir_fd=directory)
                        os.fsync(directory)
                    finally:
                        try: os.unlink(name, dir_fd=directory)
                        except FileNotFoundError: pass
                    return copy.deepcopy(data)
                finally:
                    os.close(lock)
            finally:
                os.close(directory)
        except OSError as exc:
            raise SettingsError('설정을 저장할 수 없습니다') from exc
