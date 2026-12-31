"""Cross-platform wordbook; settings changes go through SettingsStore.update."""
import datetime as dt
import fcntl
import json
import os
from pathlib import Path
import re
import secrets
import stat
import tempfile
import time
import unicodedata

MAX_FILE = 32 * 1024 * 1024
MAX_WORDS, MAX_BOUNDARIES = 5000, 2000
PREFIX = 'maimusi-wordbook-'


def valid(word):
    return isinstance(word, str) and 2 <= len(word) <= 40 and all(c.isalnum() or unicodedata.category(c).startswith('M') or c in "-·’'" for c in word)


def valid_boundary(compact, spaced):
    return valid(compact) and isinstance(spaced, str) and spaced.replace(' ', '') == compact and '  ' not in spaced


def _stamp(s, keys, removed, now=None):
    now = time.time() if now is None else now
    stamps = s.setdefault('wordbookStamps', {})
    for k in keys:
        stamps[k] = {'at': now, 'removed': removed}
    s['wordbookStamps'] = {k: v for k, v in stamps.items() if not (v.get('removed') and v.get('at', 0) < now - 365 * 86400)}


def add_word(store, word):
    word = word.strip() if isinstance(word, str) else word
    if not valid(word):
        raise ValueError('Invalid word')
    def edit(s):
        words = s.setdefault('userWords', [])
        if word not in words:
            if len(words) >= MAX_WORDS: raise ValueError('Wordbook exceeds capacity')
            words.append(word)
            _stamp(s, ['w:' + word], False)
    return store.update(edit)


def remove_word(store, word):
    if not valid(word): raise ValueError('Invalid word')
    def edit(s):
        s['userWords'] = [w for w in s.get('userWords', []) if w != word]
        _stamp(s, ['w:' + word], True)
    return store.update(edit)


def replace_word(store, old, new):
    if isinstance(new, str): new = new.strip()
    if not valid(old) or not valid(new): raise ValueError('Invalid word')
    def edit(s):
        words = s.get('userWords', [])
        if old not in words: raise ValueError('Word not found')
        if old == new: return
        if new in words: raise ValueError('Word already exists')
        s['userWords'] = [new if word == old else word for word in words]
        now = time.time()
        _stamp(s, ['w:' + old], True, now)
        _stamp(s, ['w:' + new], False, now)
    return store.update(edit)


def set_boundary(store, compact, spaced):
    if not valid_boundary(compact, spaced): raise ValueError('Invalid boundary')
    def edit(s):
        cases = list(s.get('learnedBoundaries', []))
        if not any(b.get('compact') == compact for b in cases) and len(cases) >= MAX_BOUNDARIES:
            raise ValueError('Wordbook exceeds capacity')
        s['learnedBoundaries'] = [b for b in cases if b.get('compact') != compact] + [{'compact': compact, 'spaced': spaced}]
        _stamp(s, ['b:' + compact], False)
    return store.update(edit)


def replace_boundary(store, old, compact, spaced):
    if not valid(old) or not valid_boundary(compact, spaced): raise ValueError('Invalid boundary')
    def edit(s):
        cases = s.get('learnedBoundaries', [])
        if not any(b.get('compact') == old for b in cases): raise ValueError('Boundary not found')
        if old != compact and any(b.get('compact') == compact for b in cases): raise ValueError('Boundary already exists')
        s['learnedBoundaries'] = [{'compact': compact, 'spaced': spaced} if b.get('compact') == old else b for b in cases]
        now = time.time()
        if old != compact: _stamp(s, ['b:' + old], True, now)
        _stamp(s, ['b:' + compact], False, now)
    return store.update(edit)


def remove_boundary(store, compact):
    if not valid(compact): raise ValueError('Invalid boundary')
    def edit(s):
        s['learnedBoundaries'] = [b for b in s.get('learnedBoundaries', []) if b.get('compact') != compact]
        _stamp(s, ['b:' + compact], True)
    return store.update(edit)


def clear_boundaries(store):
    def edit(s):
        _stamp(s, ['b:' + b['compact'] for b in s.get('learnedBoundaries', []) if valid(b.get('compact'))], True)
        s['learnedBoundaries'] = []
        s.pop('lastLearned', None)
    return store.update(edit)


def remember_learning(store, cases, words):
    def edit(s):
        if not s.get('rememberBoundaries', True): return
        boundaries = list(s.get('learnedBoundaries', []))
        added_words, compacts = [], []
        for case in cases:
            if not isinstance(case, dict): continue
            c, p = case.get('compact'), case.get('spaced')
            if not valid_boundary(c, p): continue
            boundaries[:] = [b for b in boundaries if b.get('compact') != c]
            boundaries.append({'compact': c, 'spaced': p})
            compacts.append(c)
        current = list(s.get('userWords', []))
        for word in words:
            if isinstance(word, str): word = word.strip()
            if valid(word) and word not in current:
                current.append(word); added_words.append(word)
        # A full wordbook keeps learning: the oldest entries make room.
        s['learnedBoundaries'] = boundaries[-MAX_BOUNDARIES:]
        s['userWords'] = current[-MAX_WORDS:]
        if compacts or added_words:
            _stamp(s, ['b:' + c for c in compacts] + ['w:' + w for w in added_words], False)
            s['lastLearned'] = {'cases': compacts, 'words': added_words}
    return store.update(edit)


def forget_last_learning(store):
    def edit(s):
        last = s.pop('lastLearned', {})
        cases, words = last.get('cases', []), last.get('words', [])
        s['learnedBoundaries'] = [b for b in s.get('learnedBoundaries', []) if b.get('compact') not in cases]
        s['userWords'] = [w for w in s.get('userWords', []) if w not in words]
        _stamp(s, ['b:' + c for c in cases if valid(c)] + ['w:' + w for w in words if valid(w)], True)
    return store.update(edit)


def local_state(s):
    stamps = s.get('wordbookStamps', {})
    out = {'words': {}, 'boundaries': {}}
    for w in s.get('userWords', []):
        if valid(w): out['words'][w] = {'at': stamps.get('w:' + w, {}).get('at', 0), 'removed': False}
    for b in s.get('learnedBoundaries', []):
        c, p = b.get('compact'), b.get('spaced')
        if valid_boundary(c, p): out['boundaries'][c] = {'at': stamps.get('b:' + c, {}).get('at', 0), 'removed': False, 'spaced': p}
    for k, v in stamps.items():
        if len(k) < 3 or not isinstance(v, dict) or not v.get('removed') or not valid(k[2:]): continue
        kind = {'w:': 'words', 'b:': 'boundaries'}.get(k[:2])
        if kind and k[2:] not in out[kind]: out[kind][k[2:]] = {'at': v.get('at', 0), 'removed': True}
    return out


def merge(a, b):
    out = {kind: dict(a[kind]) for kind in ('words', 'boundaries')}
    for kind in out:
        for key, item in b[kind].items():
            old = out[kind].get(key)
            if old is None or item['at'] > old['at'] or (item['at'] == old['at'] and old['removed'] and not item['removed']): out[kind][key] = item.copy()
    return out


def apply_state(s, state):
    """Keep the newest entries when two devices together exceed the capacity."""
    stamps = {}
    for kind, prefix in [('words', 'w:'), ('boundaries', 'b:')]:
        for k, v in state[kind].items(): stamps[prefix + k] = {'at': v['at'], 'removed': v['removed']}
    s['wordbookStamps'] = stamps
    live = lambda kind: sorted(((k, v) for k, v in state[kind].items() if not v['removed']), key=lambda kv: (kv[1]['at'], kv[0]))
    s['userWords'] = [k for k, _ in live('words')][-MAX_WORDS:]
    s['learnedBoundaries'] = [{'compact': k, 'spaced': v['spaced']} for k, v in live('boundaries') if 'spaced' in v][-MAX_BOUNDARIES:]


def _iso(t):
    return dt.datetime.fromtimestamp(t, dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def encode(state, device=None, include_removed=False):
    obj = {'format': 'maimusi-wordbook', 'version': 1, 'updated': _iso(time.time()), 'words': [], 'boundaries': []}
    if device is not None: obj['device'] = device
    for kind in ('words', 'boundaries'):
        for k, v in sorted(state[kind].items()):
            if v['removed'] and not include_removed: continue
            item = {'word' if kind == 'words' else 'compact': k, 'at': _iso(v['at'])}
            if kind == 'boundaries': item['spaced'] = v.get('spaced', k)
            if v['removed']: item['removed'] = True
            obj[kind].append(item)
    return (json.dumps(obj, ensure_ascii=False, indent=2) + '\n').encode()


def decode(data):
    if len(data) > MAX_FILE: raise ValueError('Wordbook too large')
    obj = json.loads(data)
    if not isinstance(obj, dict) or obj.get('format') != 'maimusi-wordbook' or type(obj.get('version')) is not int or obj['version'] > 1 or obj['version'] < 1: raise ValueError('Unsupported wordbook')
    state = {'words': {}, 'boundaries': {}}
    for kind in state:
        entries = obj.get(kind)
        if not isinstance(entries, list): raise ValueError('Invalid wordbook')
        for item in entries:
            if not isinstance(item, dict): continue
            k = item.get('word' if kind == 'words' else 'compact')
            if not valid(k) or (kind == 'boundaries' and not valid_boundary(k, item.get('spaced'))): continue
            try:
                date = dt.datetime.fromisoformat(item['at'].replace('Z', '+00:00'))
                at = date.timestamp() if date.tzinfo is not None else 0
            except (ValueError, TypeError, KeyError, OverflowError, AttributeError, OSError): at = 0
            at = min(max(at, 0), 253402300799)  # the range settings accept
            v = {'at': at, 'removed': item.get('removed') is True}
            if kind == 'boundaries': v['spaced'] = item['spaced']
            state[kind][k] = v
    return state, obj.get('device')


def _read(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        if not stat.S_ISREG(os.fstat(f.fileno()).st_mode): raise ValueError('Not a regular file')
        return f.read(MAX_FILE + 1)


def _write(path, data):
    path = Path(path)
    if path.is_symlink(): raise ValueError('Symlink destination')
    fd, name = tempfile.mkstemp(prefix='.maimusi-', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(name, path)
    finally:
        if os.path.exists(name): os.unlink(name)


def _same_entries(path, payload):
    """Only the write time differs: leave the file alone so cloud folders do not upload it again."""
    try:
        old, new = json.loads(_read(path)), json.loads(payload)
        old.pop('updated', None); new.pop('updated', None)
        return old == new
    except (OSError, ValueError, AttributeError, RecursionError):
        return False


def export_file(store, path):
    _write(path, encode(local_state(store.load())))


def import_file(store, path):
    incoming, _ = decode(_read(path))
    counts = [0, 0]
    def edit(s):
        state = local_state(s); now = time.time()
        for index, kind in enumerate(('words', 'boundaries')):
            for key, item in incoming[kind].items():
                old = state[kind].get(key)
                if item['removed']: continue
                if old is None or old['removed'] or (kind == 'boundaries' and old.get('spaced') != item.get('spaced') and item['at'] > old['at']):
                    state[kind][key] = dict(item, at=now); counts[index] += 1
        # An import must not push out the words that were already here.
        for kind, limit in (('words', MAX_WORDS), ('boundaries', MAX_BOUNDARIES)):
            if sum(not item['removed'] for item in state[kind].values()) > limit:
                raise ValueError('사용자 사전 한도(단어 %d개, 띄어쓰기 %d개)를 넘어 가져오지 않았습니다' % (MAX_WORDS, MAX_BOUNDARIES))
        apply_state(s, state)
    store.update(edit)
    return tuple(counts)


def sync_now(store):
    s = store.load(); folder = s.get('syncFolder', '')
    if not folder: raise ValueError('Sync folder not selected')
    root = Path(folder)
    if not root.is_absolute() or not root.is_dir(): raise ValueError('선택한 폴더를 찾을 수 없습니다')
    root = root.resolve()
    directory = root / 'Maimusi'
    directory.mkdir(exist_ok=True)
    if directory.is_symlink() or not directory.is_dir(): raise ValueError('Invalid sync directory')
    # Serialize local processes independently of the settings lock.
    lockfd = os.open(directory / '.maimusi-sync.lock', os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        info = os.fstat(lockfd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1: raise ValueError('Unsafe synchronization lock')
        fcntl.flock(lockfd, fcntl.LOCK_EX)
        def assign(s):
            if not re.fullmatch(r'[0-9a-f]{8}', str(s.get('deviceID', ''))): s['deviceID'] = secrets.token_hex(4)
        s = store.update(assign); device = s['deviceID']
        state = local_state(s); own = PREFIX + device + '.json'
        for path in directory.glob(PREFIX + '*.json'):
            if path.name == own: continue
            try: state = merge(state, decode(_read(path))[0])
            except (OSError, ValueError, TypeError, json.JSONDecodeError): continue
        # Merge once more under the store lock, then write the exact resulting state.
        def edit(s):
            if s.get('syncFolder') != folder or s.get('deviceID') != device:
                raise ValueError('Sync folder or device changed during synchronization')
            merged = merge(state, local_state(s)); apply_state(s, merged)
        final = store.update(edit)
        payload = encode(local_state(final), device, True)
        if not _same_entries(directory / own, payload): _write(directory / own, payload)
        def succeeded(s):
            s['syncLast'] = time.time(); s['syncError'] = ''
        return store.update(succeeded)
    finally:
        os.close(lockfd)
