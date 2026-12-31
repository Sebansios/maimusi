import json
import multiprocessing
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from settings_store import SettingsStore, SettingsError, session_options, engine_options, rules_text


def increment(path):
    store = SettingsStore(path)
    for _ in range(25):
        store.update(lambda d: d.__setitem__('testCounter', d.get('testCounter', 0) + 1))

class SettingsTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'config' / 'maimusi' / 'settings.json'
        self.store = SettingsStore(self.path)

    def test_defaults_and_engine_contract(self):
        d = self.store.load()
        self.assertEqual(session_options(d)['convert_on_space'], '1')
        self.assertEqual(session_options(d)['rejoin_after_backspace'], '1')
        self.assertEqual(session_options(dict(d, rejoinAfterBackspace=False))['rejoin_after_backspace'], '0')
        self.assertEqual(session_options(d)['roman_mccune'], '1939')
        self.assertEqual(session_options(dict(d, romanMcCune='north'))['roman_mccune'], 'north')
        self.assertEqual(engine_options(d)['spacing']['auxiliaries'], 'separate')
        self.store.update(lambda s: s.update({'convertOnSpace': False, 'hanjaForms': 'ks'}))
        d = self.store.load()
        self.assertEqual(session_options(d)['convert_on_space'], '0')
        self.assertEqual(engine_options(d)['hanja_forms'], 'ks')
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_rules_for_the_core(self):
        d = dict(self.store.load(), userWords=['찰떡엔진'], learnedBoundaries=[{'compact': '먹어버렸다', 'spaced': '먹어 버렸다'}])
        lines = rules_text(engine_options(d)['spacing']).split('\n')
        self.assertIn('auxiliaries\tseparate', lines)
        self.assertIn('existing_spaces\tpreserve', lines)
        self.assertEqual(lines[-2:], ['word\t찰떡엔진', 'learned\t먹어버렸다\t먹어 버렸다'])

    def test_light_engine_of_older_versions(self):
        self.store.update(lambda s: s.update(engine='light'))
        d = self.store.load()
        self.assertNotIn('engine', d)
        self.assertFalse(d['candidatesEnabled'])

    def test_concurrent_writers(self):
        processes = [multiprocessing.get_context('spawn').Process(target=increment, args=(self.path,)) for _ in range(4)]
        for p in processes: p.start()
        for p in processes:
            p.join(20)
            self.assertEqual(p.exitcode, 0)
        self.assertEqual(self.store.load()['testCounter'], 100)

    def test_corrupt_not_overwritten(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text('{bad', encoding='utf-8')
        with self.assertRaises(SettingsError): self.store.update(lambda _: None)
        self.assertEqual(self.path.read_text(), '{bad')

    def test_symlink_refused(self):
        self.path.parent.mkdir(parents=True)
        target = Path(self.temp.name) / 'outside'
        target.write_text('{}')
        self.path.symlink_to(target)
        with self.assertRaises(SettingsError): self.store.update(lambda _: None)
        self.assertEqual(target.read_text(), '{}')

    def test_settings_work_behind_a_symlinked_config_directory(self):
        real = Path(self.temp.name) / 'dotfiles'
        real.mkdir()
        self.path.parent.parent.symlink_to(real, target_is_directory=True)
        store = SettingsStore(self.path)
        store.update(lambda d: d.update(convertOnSpace=False))
        self.assertFalse(store.load()['convertOnSpace'])
        self.assertTrue((real / 'maimusi' / 'settings.json').is_file())

    def test_unchanged_update_does_not_rewrite_the_file(self):
        self.store.update(lambda d: d.update(convertOnSpace=False))
        before = self.path.stat().st_ino
        self.store.update(lambda d: d.update(convertOnSpace=False))
        self.assertEqual(self.path.stat().st_ino, before)

    def test_unicode_wordbook_is_preserved(self):
        self.store.update(lambda d: d.update({'userWords': ['學校', '-학교', '학교', 'a\u0301']}))
        settings = self.store.load()
        self.assertEqual(settings['userWords'], ['學校', '-학교', '학교', 'a\u0301'])

    def test_unsafe_directory_and_oversize(self):
        other = Path(self.temp.name) / 'outside'
        other.mkdir()
        self.path.parent.parent.mkdir()
        self.path.parent.symlink_to(other, target_is_directory=True)
        with self.assertRaises(SettingsError): self.store.update(lambda _: None)
        self.path.parent.unlink()
        self.path.parent.mkdir()
        self.path.write_bytes(b' ' * (4 * 1024 * 1024 + 1))
        with self.assertRaises(SettingsError): self.store.load()

    def test_nonfinite_timestamp_is_rejected(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text('{"syncLast":1e999}')
        with self.assertRaises(SettingsError): self.store.load()
        self.assertIn('1e999', self.path.read_text())

    def test_invalid_bookkeeping_preserved(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text('{"wordbookStamps":{"w:학교":{"at":[],"removed":false}}}')
        with self.assertRaises(SettingsError): self.store.update(lambda _: None)
        self.assertIn('"at":[]', self.path.read_text())

    def test_invalid_theme_preserved(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_text('{"candidateTheme":{"text":"<bad>"}}')
        with self.assertRaises(SettingsError): self.store.load()

    def test_limits_do_not_replace_existing_data(self):
        self.store.update(lambda d: d.update({'userWords': ['학교']}))
        original = self.path.read_bytes()
        with self.assertRaises(SettingsError):
            self.store.update(lambda d: d.update({'userWords': [f'단어{i}' for i in range(5001)]}))
        with self.assertRaises(SettingsError):
            self.store.update(lambda d: d.update({'learnedBoundaries': [{'compact': f'단어{i}', 'spaced': f'단어{i}'} for i in range(2001)]}))
        self.assertEqual(self.path.read_bytes(), original)

    def test_validation_no_replace(self):
        self.store.update(lambda d: d.update({'userWords': ['학교']}))
        before = self.path.read_bytes()
        with self.assertRaises(SettingsError): self.store.update(lambda d: d.update({'userWords': ['a b']}))
        self.assertEqual(self.path.read_bytes(), before)

if __name__ == '__main__': unittest.main()
