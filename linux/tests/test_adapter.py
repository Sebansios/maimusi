"""Run with MAIMUSI_CORE=... /usr/bin/python3 -m unittest discover -s linux/tests."""
import os
import sys
import unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import adapter

class NoHelper:
    def request(self, *args):
        return None

class AdapterTest(unittest.TestCase):
    def setUp(self):
        self.session = adapter.Session(NoHelper())

    def tearDown(self):
        self.session.close()

    def key(self, key, ch=0):
        return self.session.call('key', key, ch)

    def test_composition_backspace_commit(self):
        for c in 'rksk':
            out = self.key(0, ord(c))
        self.assertEqual(out.preedit.decode(), '가나')
        out = self.key(3)
        self.assertEqual(out.preedit.decode(), '가ㄴ')
        out = self.session.call('commit')
        self.assertEqual(out.commit.decode(), '가ㄴ')
        self.assertEqual(self.session.call('commit').commit, b'')

    def test_space_fallback_and_candidate_navigation(self):
        for c in 'rksk': self.key(0, ord(c))
        self.key(1)
        out = self.key(1)
        self.assertGreater(out.candidate_count, 0)
        self.assertGreaterEqual(out.candidate_index, 0)
        self.assertTrue(adapter.LIB.hc_session_candidate(self.session.ptr, 0))

    def test_shortcut_commits_then_passes(self):
        self.key(0, ord('r'))
        out = self.key(11)
        self.assertFalse(out.consumed)
        self.assertEqual(out.commit.decode(), 'ㄱ')

    def test_utf16_offsets(self):
        self.assertEqual([adapter.utf16_to_index('가😀나', x) for x in (0, 1, 3, 4)], [0, 1, 2, 3])


class DeadlineTest(unittest.TestCase):
    def test_buffered_line_after_deadline(self):
        from unittest.mock import MagicMock, patch
        helper = adapter.Helper.__new__(adapter.Helper)
        helper.proc = MagicMock()
        helper.buffer = b'{"op":"ready"}\n'
        with patch.object(adapter.time, 'monotonic', return_value=2):
            with self.assertRaises(TimeoutError):
                helper.line(1)

    def test_complete_buffer_does_not_register_selector(self):
        from unittest.mock import MagicMock, patch
        helper = adapter.Helper.__new__(adapter.Helper)
        helper.proc = MagicMock()
        helper.buffer = b'{"ok":true}\n'
        with patch.object(adapter.selectors, 'DefaultSelector', side_effect=AssertionError('selector used')), \
             patch.object(adapter.time, 'monotonic', return_value=0):
            self.assertEqual(helper.line(1), {'ok': True})

    def test_continuously_readable_pipe_obeys_deadline(self):
        from unittest.mock import MagicMock, patch
        helper = adapter.Helper.__new__(adapter.Helper)
        helper.proc = MagicMock()
        helper.buffer = b''
        selector = MagicMock()
        selector.__enter__.return_value = selector
        selector.select.return_value = [True]
        with patch.object(adapter.selectors, 'DefaultSelector', return_value=selector), \
             patch.object(adapter.os, 'read', return_value=b'x'), \
             patch.object(adapter.time, 'monotonic', side_effect=[0, 0.5, 1]):
            with self.assertRaises(TimeoutError):
                helper.line(1)

    def test_repeated_ready_responses_obey_deadline(self):
        from unittest.mock import MagicMock, patch
        helper = adapter.Helper.__new__(adapter.Helper)
        helper.proc = MagicMock()
        helper.ready = True
        helper.seq = 0
        helper.stop = MagicMock()
        helper.line = MagicMock(return_value={'op': 'ready'})
        selector = MagicMock()
        selector.__enter__.return_value = selector
        selector.select.return_value = [True]
        with patch.object(adapter.selectors, 'DefaultSelector', return_value=selector), \
             patch.object(adapter.os, 'write', side_effect=lambda fd, data: len(data)), \
             patch.object(adapter.time, 'monotonic', side_effect=[0, 0, 0.5, 1, 2]):
            self.assertIsNone(helper.request('space', '가'))
        helper.stop.assert_called_once()

    def test_always_writable_pipe_obeys_deadline(self):
        from unittest.mock import MagicMock, patch
        helper = adapter.Helper.__new__(adapter.Helper)
        helper.proc = MagicMock()
        helper.ready = True
        helper.seq = 0
        helper.stop = MagicMock()
        selector = MagicMock()
        selector.__enter__.return_value = selector
        selector.select.return_value = [True]
        with patch.object(adapter.selectors, 'DefaultSelector', return_value=selector), \
             patch.object(adapter.os, 'write', side_effect=BlockingIOError), \
             patch.object(adapter.time, 'monotonic', side_effect=[0, 0.5, 1, 2]):
            self.assertIsNone(helper.request('space', '가'))
        helper.stop.assert_called_once()

if __name__ == '__main__': unittest.main()
