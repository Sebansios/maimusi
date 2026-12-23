import json
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wordbook as w
try:
    from settings_store import SettingsStore
except ImportError:
    SettingsStore = None


def _concurrent_edit(path, prefix):
    store = SettingsStore(path)
    for index in range(20):
        w.add_word(store, prefix + str(index))
        if index % 5 == 0: w.sync_now(store)

class Store:
    def __init__(self): self.data = {}
    def load(self): return self.data.copy()
    def update(self, edit): edit(self.data); return self.data.copy()

class WordbookTests(unittest.TestCase):
    def test_learning_and_tombstones(self):
        s = Store(); w.add_word(s, '매무시')
        w.remember_learning(s, [{'compact': '먹어버렸다', 'spaced': '먹어 버렸다'}], ['새단어'])
        w.forget_last_learning(s)
        self.assertEqual(s.data['userWords'], ['매무시'])
        self.assertTrue(s.data['wordbookStamps']['w:새단어']['removed'])
        self.assertTrue(s.data['wordbookStamps']['b:먹어버렸다']['removed'])
    def test_atomic_manual_edits(self):
        s = Store(); w.add_word(s, '매무시'); w.replace_word(s, '매무시', '새단어')
        self.assertEqual(s.data['userWords'], ['새단어'])
        self.assertTrue(s.data['wordbookStamps']['w:매무시']['removed'])
        s.data['rememberBoundaries'] = False
        w.set_boundary(s, '먹어버렸다', '먹어 버렸다')
        w.replace_boundary(s, '먹어버렸다', '가져왔다', '가져 왔다')
        self.assertEqual(s.data['learnedBoundaries'], [{'compact':'가져왔다', 'spaced':'가져 왔다'}])
        self.assertTrue(s.data['wordbookStamps']['b:먹어버렸다']['removed'])
        with self.assertRaises(ValueError): w.replace_word(s, '없는단어', '새로운단어')
    def test_roundtrip_and_merge(self):
        a = Store(); w.add_word(a, '매무시'); w.remove_word(a, '매무시')
        data = w.encode(w.local_state(a.data), '1234abcd', True)
        state, device = w.decode(data)
        self.assertEqual(device, '1234abcd'); self.assertTrue(state['words']['매무시']['removed'])
        b = {'words': {'매무시': {'at': state['words']['매무시']['at'], 'removed': False}}, 'boundaries': {}}
        self.assertFalse(w.merge(state, b)['words']['매무시']['removed'])
    def test_import_sync_and_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Store(), Store(); w.add_word(a, '매무시')
            p = Path(d) / 'export.json'; w.export_file(a, p)
            self.assertEqual(w.import_file(b, p), (1, 0))
            a.data['syncFolder'] = d; b.data['syncFolder'] = d
            w.sync_now(a); w.add_word(b, '새단어'); w.sync_now(b); w.sync_now(a)
            self.assertIn('새단어', a.data['userWords'])
            link = Path(d) / 'link'; link.symlink_to(p)
            with self.assertRaises(OSError): w.import_file(b, link)
            with self.assertRaises(ValueError): w.export_file(a, link)
    def test_invalid_items_filtered(self):
        data = {'format':'maimusi-wordbook','version':1,'words':[{'word':'한 글자','at':''}], 'boundaries':[]}
        self.assertFalse(w.decode(json.dumps(data).encode())[0]['words'])
        data['version'] = 2
        with self.assertRaises(ValueError): w.decode(json.dumps(data).encode())
    def test_unicode_combining_marks_and_invalid_timestamp(self):
        self.assertTrue(w.valid('a\u0301b'))
        data = {'format': 'maimusi-wordbook', 'version': 1,
                'words': [{'word': '매무시', 'at': 42}], 'boundaries': []}
        self.assertEqual(w.decode(json.dumps(data).encode())[0]['words']['매무시']['at'], 0)
    def test_rejects_oversize_nonregular_and_invalid_json(self):
        with self.assertRaises(ValueError): w.decode(b' ' * (w.MAX_FILE + 1))
        with self.assertRaises(ValueError): w.decode(b'{')
        with tempfile.TemporaryDirectory() as d:
            fifo = Path(d) / 'pipe'; os.mkfifo(fifo)
            with self.assertRaises(ValueError): w.import_file(Store(), fifo)
    def test_capacity_keeps_existing_entries(self):
        s = Store(); w.add_word(s, '매무시')
        with patch.object(w, 'MAX_WORDS', 1):
            with self.assertRaises(ValueError): w.add_word(s, '새단어')
            self.assertEqual(s.data['userWords'], ['매무시'])
            with tempfile.TemporaryDirectory() as d:
                path = Path(d) / 'other.json'; other = Store(); w.set_boundary(other, '먹어버렸다', '먹어 버렸다')
                other.data['userWords'] = ['새단어']; w.export_file(other, path)
                with self.assertRaises(ValueError): w.import_file(s, path)
            self.assertEqual(s.data['userWords'], ['매무시'])
            self.assertNotIn('learnedBoundaries', s.data)

    def test_full_wordbook_keeps_learning_and_syncing(self):
        s = Store()
        with patch.object(w, 'MAX_WORDS', 2), patch.object(w, 'MAX_BOUNDARIES', 2):
            for compact, spaced, word in (('가나', '가 나', '하나'), ('다라', '다 라', '두울'), ('마바', '마 바', '세엣')):
                w.remember_learning(s, [{'compact': compact, 'spaced': spaced}], [word])
            self.assertEqual([b['compact'] for b in s.data['learnedBoundaries']], ['다라', '마바'])
            self.assertEqual(s.data['userWords'], ['두울', '세엣'])
            state = {'words': {k: {'at': i, 'removed': False} for i, k in enumerate(('하나', '두울', '세엣'))}, 'boundaries': {}}
            w.apply_state(s.data, state)
            self.assertEqual(s.data['userWords'], ['두울', '세엣'])

    def test_out_of_range_time_does_not_block_the_merge(self):
        for text in ('1969-12-31T00:00:00Z', '9999-12-31T23:59:59-01:00'):
            data = {'format': 'maimusi-wordbook', 'version': 1, 'boundaries': [], 'words': [{'word': '매무시', 'at': text}]}
            at = w.decode(json.dumps(data).encode())[0]['words']['매무시']['at']
            self.assertTrue(0 <= at <= 253402300799, text)

    def test_unchanged_sync_leaves_files_alone_and_missing_folder_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            real = Path(d) / 'real'; real.mkdir()
            link = Path(d) / 'link'; link.symlink_to(real, target_is_directory=True)
            s = Store(); s.data['syncFolder'] = str(link); w.add_word(s, '매무시')
            w.sync_now(s)
            own = next(real.glob('Maimusi/maimusi-wordbook-*.json'))
            before = own.stat().st_ino
            w.sync_now(s)
            self.assertEqual(own.stat().st_ino, before)
            w.add_word(s, '새단어'); w.sync_now(s)
            self.assertIn('새단어', own.read_text(encoding='utf-8'))
            s.data['syncFolder'] = str(Path(d) / 'gone')
            with self.assertRaises(ValueError): w.sync_now(s)
            self.assertFalse((Path(d) / 'gone').exists())

    @unittest.skipIf(SettingsStore is None, 'settings worker not integrated')
    def test_real_settings_two_processes_and_sync(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); store = SettingsStore(root / 'settings.json')
            store.update(lambda s: s.update({'syncFolder': d}))
            processes = [multiprocessing.Process(target=_concurrent_edit, args=(root / 'settings.json', prefix)) for prefix in ('가나다', '라마바')]
            for process in processes: process.start()
            for process in processes:
                process.join(30)
                self.assertEqual(process.exitcode, 0)
            self.assertEqual(len(store.load()['userWords']), 40)
            w.sync_now(store)
            own = next((root / 'Maimusi').glob('maimusi-wordbook-*.json'))
            state, _ = w.decode(own.read_bytes())
            self.assertEqual(len(state['words']), 40)
