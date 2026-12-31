"""Runtime integration tests. MAIMUSI_TEST_MODULES_DIR supplies cooperating modules."""
import os, sys, tempfile, time, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
sys.path.insert(0, os.environ.get('MAIMUSI_TEST_MODULES_DIR', str(root)))
import adapter
from settings_store import SettingsStore

class RuntimeBehavior(unittest.TestCase):
    def setUp(self):
        (root / 'build').mkdir(exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=root / 'build')
        self.store = SettingsStore(Path(self.tmp.name) / 'settings.json')
    def tearDown(self):
        self.tmp.cleanup()

    def test_live_session_and_engine_options(self):
        helper = MagicMock()
        obj = SimpleNamespace(settings=None, session=MagicMock())
        with patch.object(adapter, 'SETTINGS', self.store), patch.object(adapter, 'HELPER', helper):
            adapter.Engine.refresh_settings(obj)
            self.assertEqual(obj.session.configure.call_args.args[0]['convert_on_space'], '1')
            self.store.update(lambda data: data.update(convertOnSpace=False, hanjaForms='ks'))
            adapter.Engine.refresh_settings(obj)
            self.assertEqual(obj.session.configure.call_args.args[0]['convert_on_space'], '0')
            self.assertEqual(helper.set_options.call_args.args[0]['hanja_forms'], 'ks')

    def test_settings_cache_and_atomic_replace(self):
        helper = MagicMock()
        obj = SimpleNamespace(settings=None, settings_stamp=None, session=MagicMock())
        with patch.object(adapter, 'SETTINGS', self.store), patch.object(adapter, 'HELPER', helper), \
             patch.object(self.store, 'load', wraps=self.store.load) as load:
            adapter.Engine.refresh_settings(obj)
            for _ in range(100):
                adapter.Engine.refresh_settings(obj)
            self.assertEqual(load.call_count, 1)
            self.store.update(lambda data: data.update(convertOnSpace=False))
            adapter.Engine.refresh_settings(obj)
            self.assertFalse(obj.settings['convertOnSpace'])
            old = dict(obj.settings)
            self.store.path.write_text('{invalid', encoding='utf-8')
            adapter.Engine.refresh_settings(obj)
            self.assertEqual(obj.settings, old)
            self.store.path.unlink()
            adapter.Engine.refresh_settings(obj)
            self.assertTrue(obj.settings['convertOnSpace'])

    def test_content_type_blocks_password_and_private(self):
        obj = SimpleNamespace(private=False, session=MagicMock(), display=MagicMock(), update_mode=MagicMock(), right_alt=None)
        adapter.Engine.do_set_content_type(obj, adapter.IBus.InputPurpose.PASSWORD, 0)
        self.assertTrue(obj.private)
        obj.session.take_learning.assert_called_once()
        obj.refresh_settings = MagicMock()
        self.assertFalse(adapter.Engine.do_process_key_event(obj, ord('r'), 0, 0))
        adapter.Engine.do_set_content_type(obj, adapter.IBus.InputPurpose.FREE_FORM, adapter.IBus.InputHints.PRIVATE)
        self.assertTrue(obj.private)
        adapter.Engine.do_set_content_type(obj, adapter.IBus.InputPurpose.FREE_FORM, 0)
        self.assertFalse(obj.private)

    def test_learning_and_private_suppression(self):
        session = MagicMock()
        session.take_learning.return_value = ['나는학교', '나는 학교']
        obj = SimpleNamespace(session=session, private=False, settings=self.store.load(), refresh_settings=MagicMock())
        helper = MagicMock()
        helper.request.return_value = {'cases': [{'compact': '나는학교', 'spaced': '나는 학교'}], 'words': ['학교']}
        with patch.object(adapter, 'SETTINGS', self.store), patch.object(adapter, 'HELPER', helper):
            adapter.Engine.collect_learning(obj)
            self.assertEqual(self.store.load()['learnedBoundaries'][0]['spaced'], '나는 학교')
            self.assertIn('학교', self.store.load()['userWords'])
            helper.reset_mock(); obj.private=True
            adapter.Engine.collect_learning(obj)
            helper.request.assert_not_called()

    def test_focus_out_finalizes_learning_without_second_commit(self):
        obj = SimpleNamespace(candidate_window=None, converting=True, session=MagicMock(),
                              display=MagicMock(), collect_learning=MagicMock(), commit_text=MagicMock())
        adapter.Engine.do_focus_out(obj)
        self.assertEqual([call.args[0] for call in obj.session.call.call_args_list], ['commit', 'reset'])
        obj.collect_learning.assert_called_once()
        obj.commit_text.assert_not_called()

    def test_boundary_learning_once_across_commit_paths(self):
        for path in ('enter', 'space', 'focus', 'disable', 'candidate'):
            with self.subTest(path=path):
                session = adapter.Session(MagicMock(request=MagicMock(return_value=None)))
                try:
                    out = session.edit_selection('학교에')
                    self.assertTrue(out.consumed)
                    out = session.call('key', 12, 0)
                    self.assertEqual(out.preedit.decode(), '학교 에')
                    if path == 'candidate':
                        session.call('key', 10, 0)
                        session.call('select', 0)
                    if path == 'space':
                        session.configure({'space_in_conversion': 'commit'})
                        out = session.call('key', 1, 0)
                    elif path in ('focus', 'disable'):
                        out = session.call('commit')
                    else:
                        out = session.call('key', 4, 0)
                    self.assertEqual(out.commit.decode().strip(), '학교 에')
                    self.assertEqual(session.take_learning(), ['학교에', '학교 에'])
                    self.assertIsNone(session.take_learning())
                    self.assertEqual(session.call('commit').commit, b'')
                finally:
                    session.close()

    def test_hidden_segment_mask_property_updates_only_on_change(self):
        p = adapter.Engine.segment_property(15)
        self.assertEqual(p.get_key(), 'maimusi.segment.actions')
        self.assertEqual(p.get_label().get_text(), '15')
        self.assertFalse(p.get_visible())
        obj = SimpleNamespace(segment_actions_cache=None, update_property=MagicMock(),
                              segment_property=adapter.Engine.segment_property)
        adapter.Engine.update_segment_actions(obj, 1)
        adapter.Engine.update_segment_actions(obj, 1)
        adapter.Engine.update_segment_actions(obj, 3)
        self.assertEqual(obj.update_property.call_count, 2)
        self.assertEqual(obj.update_property.call_args.args[0].get_label().get_text(), '3')

    def test_segment_property_checks_available_actions_and_privacy(self):
        session = adapter.Session(MagicMock(request=MagicMock(return_value=None)))
        try:
            session.edit_selection('학교에')
            observed = []
            obj = SimpleNamespace(session=session, private=False,
                                  display=lambda out: observed.append((out.preedit or b'').decode()))
            adapter.Engine.do_property_activate(obj, 'maimusi.segment.shrink', 0)
            self.assertEqual(observed, ['학교 에'])
            obj.private = True
            adapter.Engine.do_property_activate(obj, 'maimusi.segment.expand', 0)
            self.assertEqual(observed, ['학교 에'])
        finally:
            session.close()

    def key_target(self, session, **extra):
        """Just enough of an Engine to route key events to a real session."""
        seen = []
        obj = SimpleNamespace(session=session, settings=None, private=False, korean=True, preedit='', converting=False,
                              refresh_settings=lambda: None, edit_surrounding_selection=MagicMock(return_value=False),
                              seen=seen, right_alt=None, mode_shown=None, update_property=MagicMock(),
                              mode_property=adapter.Engine.mode_property)
        obj.toggle_mode = lambda: adapter.Engine.toggle_mode(obj)
        obj.update_mode = lambda: adapter.Engine.update_mode(obj)
        def display(out):
            obj.preedit = (out.preedit or b'').decode()
            seen.append(((out.commit or b'').decode(), obj.preedit))
            return bool(out.consumed)
        obj.display = display
        obj.__dict__.update(extra)
        return obj

    def press(self, obj, keyval, state=0):
        return adapter.Engine.do_process_key_event(obj, keyval, 0, state)

    def test_selection_shortcut_only_in_hangul_mode_without_composition(self):
        M, K = adapter.IBus.ModifierType, adapter.IBus
        shortcut = M.CONTROL_MASK | M.SHIFT_MASK
        session = adapter.Session(MagicMock(request=MagicMock(return_value=None)))
        try:
            obj = self.key_target(session, korean=False)
            self.assertFalse(self.press(obj, K.KEY_R, shortcut))
            obj.edit_surrounding_selection.assert_not_called()
            obj.korean = True
            obj.edit_surrounding_selection.return_value = True
            self.assertTrue(self.press(obj, K.KEY_R, shortcut))
            for key in (K.KEY_r, K.KEY_k): self.press(obj, key)
            obj.edit_surrounding_selection.reset_mock()
            self.assertFalse(self.press(obj, K.KEY_R, shortcut))
            obj.edit_surrounding_selection.assert_not_called()
            self.assertEqual(obj.seen[-1], ('가', ''))
        finally:
            session.close()

    def test_caps_lock_does_not_double_consonants(self):
        M, K = adapter.IBus.ModifierType, adapter.IBus
        session = adapter.Session(MagicMock(request=MagicMock(return_value=None)))
        try:
            obj = self.key_target(session)
            for key in (K.KEY_R, K.KEY_K): self.press(obj, key, M.LOCK_MASK)
            self.assertEqual(obj.preedit, '가')
            session.call('reset')
            self.press(obj, K.KEY_r, M.LOCK_MASK | M.SHIFT_MASK); self.press(obj, K.KEY_K, M.LOCK_MASK)
            self.assertEqual(obj.preedit, '까')
        finally:
            session.close()

    def test_super_shortcut_and_shifted_arrows_commit_and_pass(self):
        M, K = adapter.IBus.ModifierType, adapter.IBus
        session = adapter.Session(MagicMock(request=MagicMock(return_value=None)))
        try:
            obj = self.key_target(session)
            for key, state in ((K.KEY_e, M.MOD4_MASK), (K.KEY_e, M.SUPER_MASK),
                               (K.KEY_Up, M.SHIFT_MASK), (K.KEY_Down, M.SHIFT_MASK)):
                for letter in (K.KEY_r, K.KEY_k): self.press(obj, letter)
                self.assertFalse(self.press(obj, key, state))
                self.assertEqual(obj.seen[-1], ('가', ''))
        finally:
            session.close()

    def test_right_alt_alone_switches_on_release(self):
        M, K = adapter.IBus.ModifierType, adapter.IBus
        session = adapter.Session(MagicMock(request=MagicMock(return_value=None)))
        try:
            obj = self.key_target(session, settings=self.store.load())
            for letter in (K.KEY_r, K.KEY_k): self.press(obj, letter)
            self.assertTrue(self.press(obj, K.KEY_Alt_R))
            self.assertTrue(obj.korean)
            # Fast typing releases the last letter while Right Alt is down.
            self.assertFalse(self.press(obj, K.KEY_k, M.RELEASE_MASK | M.MOD1_MASK))
            self.assertTrue(self.press(obj, K.KEY_Alt_R, M.RELEASE_MASK | M.MOD1_MASK))
            self.assertFalse(obj.korean)
            self.assertEqual(obj.seen[-1], ('가', ''))
            self.assertFalse(self.press(obj, K.KEY_r))
            self.press(obj, K.KEY_Alt_R); self.press(obj, K.KEY_Alt_R, M.RELEASE_MASK | M.MOD1_MASK)
            self.assertTrue(obj.korean)
        finally:
            session.close()

    def test_right_alt_stays_a_modifier_in_shortcuts(self):
        M, K = adapter.IBus.ModifierType, adapter.IBus
        session = adapter.Session(MagicMock(request=MagicMock(return_value=None)))
        release = M.RELEASE_MASK | M.MOD1_MASK
        try:
            obj = self.key_target(session, settings=self.store.load())
            self.press(obj, K.KEY_Alt_R)
            self.assertFalse(self.press(obj, K.KEY_f, M.MOD1_MASK))
            self.assertTrue(self.press(obj, K.KEY_Alt_R, release))
            self.assertTrue(obj.korean)
            # A click resets the input context.
            self.press(obj, K.KEY_Alt_R); adapter.Engine.do_reset(obj); self.press(obj, K.KEY_Alt_R, release)
            self.assertTrue(obj.korean)
            # Alt+Tab moves the focus before the release arrives.
            obj.panel_theme_cache = obj.candidate_window = None
            self.press(obj, K.KEY_Alt_R); adapter.Engine.do_focus_out(obj)
            self.assertFalse(self.press(obj, K.KEY_Alt_R, release))
            self.assertTrue(obj.korean)
            for state in (M.CONTROL_MASK, M.SHIFT_MASK, M.MOD1_MASK, M.MOD4_MASK):
                self.assertFalse(self.press(obj, K.KEY_Alt_R, state))
                self.assertFalse(self.press(obj, K.KEY_Alt_R, state | release))
            self.assertFalse(self.press(obj, K.KEY_Alt_L)); self.assertFalse(self.press(obj, K.KEY_Alt_L, release))
            obj.settings = dict(obj.settings, rightAltToggles=False)
            self.assertFalse(self.press(obj, K.KEY_Alt_R)); self.assertFalse(self.press(obj, K.KEY_Alt_R, release))
            self.assertTrue(obj.korean)
        finally:
            session.close()

    def test_indicator_follows_mode_and_password_fields(self):
        K = adapter.IBus
        session = adapter.Session(MagicMock(request=MagicMock(return_value=None)))
        def shown(): return obj.update_property.call_args.args[0].get_symbol().get_text()
        try:
            obj = self.key_target(session)
            self.press(obj, K.KEY_Hangul)
            self.assertEqual(shown(), 'A')
            adapter.Engine.do_property_activate(obj, 'InputMode', 0)
            self.assertEqual(shown(), '가')
            self.assertEqual(obj.update_property.call_args.args[0].get_key(), 'InputMode')
            count = obj.update_property.call_count
            adapter.Engine.update_mode(obj)
            self.assertEqual(obj.update_property.call_count, count)
            adapter.Engine.do_set_content_type(obj, K.InputPurpose.PASSWORD, 0)
            self.assertEqual(shown(), 'A')
            adapter.Engine.do_property_activate(obj, 'InputMode', 0)
            adapter.Engine.do_set_content_type(obj, K.InputPurpose.FREE_FORM, 0)
            self.assertEqual(shown(), '가')
            obj.register_properties = MagicMock()
            obj.segment_property, obj.panel_theme_property = adapter.Engine.segment_property, adapter.Engine.panel_theme_property
            obj.panel_theme_cache = None
            adapter.Engine.register_menu(obj)
            first = obj.register_properties.call_args.args[0].get(0)
            self.assertEqual((first.get_key(), first.get_symbol().get_text(), first.get_visible()), ('InputMode', '가', True))
        finally:
            session.close()

    def test_text_is_committed_before_learning(self):
        order = []
        session = MagicMock()
        obj = SimpleNamespace(session=session, private=False, settings=None, candidate_window=None, cursor_rect=None,
                              panel_theme_cache=None, commit_text=lambda t: order.append(('commit', t.get_text())),
                              collect_learning=lambda: order.append(('learn',)), update_segment_actions=MagicMock(),
                              update_preedit_text_with_mode=MagicMock(), update_lookup_table=MagicMock())
        real = adapter.Session(MagicMock(request=MagicMock(return_value=None)))
        try:
            obj.session = real
            real.edit_selection('학교에')
            real.call('key', 12, 0)
            adapter.Engine.display(obj, real.call('key', 4, 0))
        finally:
            real.close()
        self.assertEqual(order, [('commit', '학교 에'), ('learn',)])

    def test_restarted_helper_counts_as_used(self):
        helper = adapter.Helper.__new__(adapter.Helper)
        helper.proc, helper.buffer, helper.ready, helper.last_use = None, b'', False, time.monotonic() - 9999
        with patch.object(adapter.subprocess, 'Popen', side_effect=OSError):
            helper.start()
        self.assertLess(time.monotonic() - helper.last_use, 5)

    def test_failed_update_check_is_retried_after_three_hours(self):
        import platform_services
        services = adapter.BackgroundServices(self.store)
        class Now:
            def __init__(self, target, daemon=None): self.target = target
            def start(self): self.target()
        with patch.object(adapter.threading, 'Thread', Now), \
             patch.object(adapter, 'ROOT', Path(__file__).resolve().parents[2]), \
             patch.object(platform_services, 'check_update', side_effect=OSError) as check:
            services.check_update(); services.check_update()
            self.assertEqual(check.call_count, 1)
            self.assertEqual(self.store.load()['updateLastCheck'], 0)
            self.assertEqual(self.store.load()['updateStatus'], 'error')
            services.update_retry_at = 0
            check.side_effect = None; check.return_value = {'status': 'up_to_date'}
            services.check_update()
            self.assertGreater(self.store.load()['updateLastCheck'], 0)

    def test_new_version_is_offered_unless_skipped(self):
        import platform_services
        class Now:
            def __init__(self, target, daemon=None): self.target = target
            def start(self): self.target()
        found = {'status': 'available', 'version': '0.5.4', 'build': 40, 'notes': []}
        with patch.object(adapter.threading, 'Thread', Now), \
             patch.object(adapter, 'ROOT', Path(__file__).resolve().parents[2]), \
             patch.object(adapter.GLib, 'idle_add', side_effect=lambda f, *a: f(*a)), \
             patch.object(platform_services, 'check_update', return_value=found):
            for skipped, offered in ((0, 1), (40, 0), (39, 1)):
                notice = MagicMock()
                self.store.update(lambda data: data.update(updateLastCheck=0, updateSkippedBuild=skipped))
                adapter.BackgroundServices(self.store, notice).check_update()
                self.assertEqual(notice.offer.call_count, offered, skipped)
                self.assertEqual(self.store.load()['updateStatus'], 'available')
            notice.offer.assert_called_with('0.5.4', 40)

    def test_built_in_engine_spaces_without_the_helper(self):
        helper = MagicMock()
        spacer = MagicMock(available=True)
        spacer.space.side_effect = lambda text: text.replace('나', ' 나')
        session = adapter.Session(helper)
        try:
            with patch.object(adapter, 'SPACER', spacer):
                self.assertEqual(adapter.C.string_at(session.space(None, '가나'.encode())).decode(), '가 나')
                helper.request.assert_not_called()
                # 훈음 찾기: helper가 훈음이라고 하면 붙여 둔다.
                session.settings = {'hanjaGlossSearch': True}
                helper.request.return_value = {'whole': True}
                self.assertEqual(adapter.C.string_at(session.space(None, '가나'.encode())).decode(), '가나')
                helper.request.return_value = None
                self.assertEqual(adapter.C.string_at(session.space(None, '가나'.encode())).decode(), '가 나')
                self.assertTrue(adapter.needs_helper({}))
                self.assertFalse(adapter.needs_helper({'candidatesEnabled': False}))
        finally:
            session.close()

    @unittest.skipUnless(adapter.SPACER.available, 'no spacing model')
    def test_built_in_engine_follows_settings(self):
        from settings_store import DEFAULTS, engine_options
        def space(text, **changes):
            adapter.SPACER.configure(engine_options({**DEFAULTS, **changes})['spacing'])
            return adapter.SPACER.space(text)
        self.addCleanup(space, '')
        self.assertEqual(space('다먹어버렸다', **{'rule.auxiliaries': 'separate'}), '다 먹어 버렸다')
        self.assertEqual(space('다먹어버렸다', **{'rule.auxiliaries': 'join'}), '다 먹어버렸다')
        self.assertEqual(space('꼭확인해주세요', **{'rule.auxiliaries': 'join'}), '꼭 확인해 주세요')
        self.assertEqual(space('꼭확인해주세요', **{'rule.auxiliaries': 'join_all'}), '꼭 확인해주세요')
        self.assertEqual(space('찰떡엔진은빠르다', userWords=['찰떡엔진']), '찰떡엔진은 빠르다')

    def test_missing_model_is_not_available(self):
        self.assertFalse(adapter.Spacer(Path(self.tmp.name) / 'missing.hctg').available)

if __name__ == '__main__': unittest.main()
