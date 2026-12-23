"""Integration tests for settings and the independently maintained wordbook."""
import tempfile
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from settings_store import SettingsStore, engine_options
try:
    import wordbook
except ImportError:
    wordbook = None

@unittest.skipIf(wordbook is None, 'wordbook service not present')
class SettingsServicesTest(unittest.TestCase):
    def test_wordbook_learning_export_import_and_sync(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            first = SettingsStore(root / 'first' / 'settings.json')
            second = SettingsStore(root / 'second' / 'settings.json')
            wordbook.add_word(first, '學校')
            wordbook.add_word(first, '학교')
            data = first.load()
            self.assertEqual(engine_options(data)['spacing']['words'], ['學校', '학교'])
            wordbook.remember_learning(first, [{'compact':'나는학교', 'spaced':'나는 학교'}], ['학교생활'])
            self.assertIn('학교생활', first.load()['userWords'])
            wordbook.forget_last_learning(first)
            self.assertNotIn('학교생활', first.load()['userWords'])
            self.assertEqual(first.load()['learnedBoundaries'], [])
            book = root / 'book.json'
            wordbook.export_file(first, book)
            self.assertEqual(wordbook.import_file(second, book), (2, 0))
            self.assertIn('學校', second.load()['userWords'])
            shared = root / 'sync'; shared.mkdir()
            first.update(lambda d: d.update({'syncFolder': str(shared)}))
            second.update(lambda d: d.update({'syncFolder': str(shared)}))
            wordbook.sync_now(first)
            wordbook.sync_now(second)
            self.assertTrue(second.load()['syncLast'] > 0)
            self.assertEqual(second.load()['syncError'], '')
            self.assertIn('學校', second.load()['userWords'])

if __name__ == '__main__': unittest.main()
