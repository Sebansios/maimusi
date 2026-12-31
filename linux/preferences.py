"""GTK preferences for the IBus input method."""
import argparse
import html
import os
from pathlib import Path
import threading

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gio, GLib, Gdk, Pango
from settings_store import SettingsStore, SettingsError

# 한글 맞춤법 제47항(보조 용언)과 제43항(단위 명사)은 띄어 쓰기가 원칙이고 붙여 쓰기를 허용한다.
AUXILIARY_CHOICES = [('separate', '띄어 쓰기 (원칙)'), ('join', '붙여 쓰기 (허용 범위)'), ('join_all', '항상 붙여 쓰기'), ('model', '자동 (문맥에 따라)')]
COMPOUND_CHOICES = [('separate', '띄어 쓰기'), ('join', '붙여 쓰기 (사전 등재어)'), ('model', '자동 (문맥에 따라)')]
NUMBER_UNIT_CHOICES = [('separate', '띄어 쓰기 (원칙)'), ('join', '붙여 쓰기 (허용)'), ('model', '자동 (문맥에 따라)')]
# 로마자 표기법마다 공표된 이형(core/src/romanize.rs).
REVISED_FORMS = [('pronunciation', '발음 기준 (중앙로 jungangno)'), ('hyphen', '발음 기준, 붙임표 사용 (중앙로 jung-angno)'), ('spelling', '철자 기준, 학술용 (중앙로 jung-anglo)')]
MCCUNE_FORMS = [('1939', "1939년 원안 (신촌 sinch'on)"), ('1984', "1984년 문교부 고시 (신촌 shinch'on)"), ('1984plain', '1984년 고시, 부호 생략 (신촌 shinchon)'), ('north', '북한 표기법 (신촌 sinchon)')]
YALE_FORMS = [('wu', 'ㅜ를 항상 wu로 표기 (무슨 mwusun)'), ('u', '양순음 뒤의 ㅜ를 u로 표기 (무슨 musun)')]
PRESETS = [('glass', '유리'), ('lacquer', '옻칠'), ('hanji', '한지'), ('ink', '먹'),
           ('celadon', '청자'), ('strip', '가로'), ('quiet', '담백'), ('classic', '기본 (0.5.2)'), ('custom', '사용자 지정')]
THEME_DEFAULT = {'corner':'squircle', 'radius':14.0, 'backdrop':'popover', 'background':None, 'border':None,
    'fontFamily':'Noto Sans CJK KR', 'fontSize':15.0, 'text':None, 'secondary':None,
    'selection':'fill', 'selectionColor':None, 'selectionText':None, 'layout':'vertical',
    'showNumbers':True, 'showNotes':True, 'showTools':True, 'showHint':False, 'padding':8.0}


PRESET_THEME = {
    'glass': {'radius': 18.0, 'backdrop':'glass', 'fontSize':16.0, 'padding':10.0},
    'lacquer': {'radius':12.0, 'backdrop':'solid', 'background':'#120C0AF7', 'border':'#2E201A', 'text':'#E8DAC2', 'secondary':'#8E7A68', 'selectionColor':'#B5462F', 'selectionText':'#FFF4E6'},
    'hanji': {'corner':'square', 'radius':0.0, 'backdrop':'solid', 'background':'#F4EFE3', 'border':'#D6CDB8', 'fontFamily':'Noto Serif CJK KR', 'fontSize':16.0, 'text':'#2B2A26', 'secondary':'#8C8475', 'selection':'underline', 'selectionColor':'#2F4F4A', 'selectionText':'#2F4F4A', 'padding':10.0},
    'ink': {'radius':8.0, 'backdrop':'solid', 'background':'#FFFFFF', 'border':'#00000024', 'text':'#1A1A1A', 'secondary':'#8A8A8A', 'selectionColor':'#1A1A1A', 'selectionText':'#FFFFFF', 'padding':6.0},
    'celadon': {'radius':16.0, 'backdrop':'solid', 'background':'#DCE8E2F7', 'border':'#B9CEC4', 'text':'#1F3532', 'secondary':'#5E7A72', 'selectionColor':'#2F4F4A', 'selectionText':'#F4F1E8', 'padding':9.0},
    'strip': {'radius':10.0, 'backdrop':'menu', 'layout':'horizontal', 'showNotes':False, 'showTools':False, 'padding':6.0},
    'quiet': {'radius':10.0, 'backdrop':'menu', 'selection':'bar', 'showNumbers':False, 'showTools':False, 'padding':6.0},
    'classic': {'corner':'rounded', 'radius':6.0, 'backdrop':'menu', 'fontFamily':None, 'showHint':True, 'padding':4.0},
}

class Preferences(Gtk.Window):
    def __init__(self, store=None, words=False, updates=False):
        super().__init__(title='매무시 설정')
        self.store = store or SettingsStore()
        self.data = self.store.load()
        self.controls = {}
        self._loading = False
        self._stamp = None
        self.set_default_size(700, 700)
        self.connect('destroy', lambda *_: Gtk.main_quit() if Gtk.main_level() else None)
        self.notebook = Gtk.Notebook()
        self.add(self.notebook)
        self._general()
        self._words()
        self._appearance()
        self._privacy()
        self._updates()
        if words: self.connect('map', lambda _: self.notebook.set_current_page(1))
        if updates:
            # Opened from the new-version notice: show that page with the details loaded.
            self.connect('map', lambda _: self.notebook.set_current_page(self.notebook.get_n_pages() - 1))
            self.check_update()
        self._stamp = self.file_stamp()
        GLib.timeout_add_seconds(2, self.poll_settings)

    def page(self, title):
        scroller = Gtk.ScrolledWindow()
        scroller.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=20)
        scroller.add(box)
        self.notebook.append_page(scroller, Gtk.Label(label=title))
        return box

    def heading(self, box, text):
        label = Gtk.Label(xalign=0)
        label.set_markup('<b>' + html.escape(text) + '</b>')
        box.pack_start(label, False, False, 0)

    def note(self, box, text):
        label = Gtk.Label(label=text, xalign=0, wrap=True)
        label.get_style_context().add_class('dim-label')
        box.pack_start(label, False, False, 0)
        return label

    def row(self, box, label, widget):
        row = Gtk.Box(spacing=12)
        desc = Gtk.Label(label=label, xalign=0, wrap=True)
        row.pack_start(desc, True, True, 0)
        row.pack_end(widget, False, False, 0)
        box.pack_start(row, False, False, 0)

    def error(self, message):
        dialog = Gtk.MessageDialog(transient_for=self, flags=0, message_type=Gtk.MessageType.ERROR,
                                   buttons=Gtk.ButtonsType.CLOSE, text='설정을 처리하지 못했습니다')
        dialog.format_secondary_text(str(message))
        dialog.run(); dialog.destroy()

    def save(self, key, value):
        if self._loading: return True
        try: self.data = self.store.update(lambda d: d.__setitem__(key, value))
        except (SettingsError, ValueError, OSError) as exc: self.error(exc); return False
        return True

    def switch(self, box, key, title):
        w = Gtk.Switch(active=self.data[key], valign=Gtk.Align.CENTER)
        self.controls[key] = w
        def changed(obj, _param):
            previous = self.data[key]
            if not self.save(key, obj.get_active()):
                self._loading = True
                obj.set_active(previous)
                self._loading = False
        w.connect('notify::active', changed)
        self.row(box, title, w)
        return w

    def choice(self, box, key, title, choices):
        w = Gtk.ComboBoxText()
        self.controls[key] = w
        for value, name in choices: w.append(str(value), name)
        w.set_active_id(str(self.data[key]))
        def changed(obj):
            value = obj.get_active_id()
            if value is None: return
            if isinstance(self.data[key], int) and not isinstance(self.data[key], bool): value = int(value)
            previous = self.data[key]
            if not self.save(key, value):
                self._loading = True
                obj.set_active_id(str(previous))
                self._loading = False
        w.connect('changed', changed)
        self.row(box, title, w)
        return w

    def _general(self):
        box = self.page('일반')
        self.heading(box, '띄어쓰기 엔진')
        self.note(box, '찰떡 엔진은 띄어쓰기를 입력기 안에서 직접 처리합니다. 한자·기호 같은 변환 후보는 Kiwi 형태소 분석기를 쓰는 별도 프로그램이 찾습니다. 이 프로그램은 실행 중에 메모리를 600MB 정도 쓰고, 일정 시간 쓰지 않으면 자동으로 종료됩니다.')
        self.choice(box, 'idleUnloadMinutes', '쓰지 않을 때 변환 후보 프로그램 종료', [(10,'10분'), (20,'20분'), (60,'60분'), (0,'종료하지 않음')])
        self.heading(box, '키 동작')
        self.switch(box, 'rightAltToggles', '오른쪽 Alt로도 한/영 전환')
        self.note(box, '한/영 키가 오른쪽 Alt로 인식되는 노트북을 위해 켜 둡니다. 다른 키와 함께 누르면 Alt로 씁니다.')
        self.switch(box, 'convertOnSpace', '스페이스로 자동 띄어쓰기')
        self.choice(box, 'spaceInConversion', '변환 중 스페이스', [('cycle','다음 후보'), ('commit','확정하고 공백')])
        self.switch(box, 'enterPassesThrough', 'Enter로 확정 후 줄바꿈·전송')
        self.switch(box, 'spaceImplicitCommits', '방향키·Tab·클릭으로 확정할 때도 띄어쓰기')
        self.switch(box, 'rejoinAfterBackspace', '삭제 후 앞 음절에 이어서 조합')
        self.note(box, '「마남」에서 「남」을 지우고 ㄴ을 치면 「만」이 됩니다. 끄면 「마ㄴ」이 됩니다.')
        self.switch(box, 'candidatesEnabled', '한자·기호 등 후보 표시')
        self.heading(box, '한자와 기호')
        self.choice(box, 'hanjaPresentation', '한자 표기 형식', [('hanja','學校'), ('hangul_hanja','학교(學校)'), ('hanja_hangul','學校(학교)'), ('hangulhanja','학교學校')])
        self.choice(box, 'hanjaForms', '한자 자형', [('education','교육용 자형'), ('ks','KS X 1001')])
        self.switch(box, 'hanjaGlossSearch', '훈음으로 한자 검색')
        self.switch(box, 'symbolConsonants', '자음 입력으로 특수문자 목록 열기')
        self.heading(box, '로마자 표기')
        self.note(box, '후보에는 세 표기법이 모두 나옵니다. 여기서는 표기법마다 적용할 세부 규정을 선택합니다.')
        self.choice(box, 'romanRevised', '국어의 로마자 표기법', REVISED_FORMS)
        self.choice(box, 'romanMcCune', '매큔–라이샤워 표기법', MCCUNE_FORMS)
        self.choice(box, 'romanYale', '예일 표기법', YALE_FORMS)
        self.note(box, '철자 기준은 한글 복원을 전제로 한 표기입니다(제3장 제8항). 예일 표기법에서 양순음(ㅁ·ㅂ·ㅃ·ㅍ) 뒤의 ㅜ를 u로 표기하면 ‘부’와 ‘브’가 모두 pu가 됩니다.')
        self.heading(box, '띄어쓰기 규칙')
        self.choice(box, 'rule.auxiliaries', '보조 용언 (먹어 보다)', AUXILIARY_CHOICES)
        self.choice(box, 'rule.compound', '합성 명사 (국어 사전)', COMPOUND_CHOICES)
        self.choice(box, 'rule.number_units', '숫자와 단위 명사 (10 개)', NUMBER_UNIT_CHOICES)
        self.choice(box, 'rule.existing_spaces', '기존 공백', [('preserve','유지'), ('normalize','규칙에 맞게 수정')])
        self.switch(box, 'rememberBoundaries', '수정한 띄어쓰기 기억')

    def button(self, box, text, callback):
        button = Gtk.Button(label=text)
        button.connect('clicked', lambda _: callback())
        box.pack_start(button, False, False, 0)
        return button

    def service(self, fn, *args):
        try:
            import wordbook
            result = getattr(wordbook, fn)(self.store, *args)
            self.data = self.store.load()
            self.refresh_words()
            return result
        except (ImportError, AttributeError, ValueError, OSError, SettingsError) as exc:
            self.error(exc)

    def _words(self):
        box = self.page('사용자 사전')
        self.heading(box, '사용자 사전')
        self.note(box, '엔진이 처리할 수 없는 글자는 사용자 사전에 보존되지만 띄어쓰기에 적용되지 않습니다.')
        row = Gtk.Box(spacing=8)
        self.new_word = Gtk.Entry(placeholder_text='공백 없는 2–40자 단어')
        row.pack_start(self.new_word, True, True, 0)
        self.word_add_button = self.button(row, '추가', self.add_word)
        box.pack_start(row, False, False, 0)
        self.words_model = Gtk.ListStore(str)
        self.words_view = Gtk.TreeView(model=self.words_model)
        self.words_view.append_column(Gtk.TreeViewColumn('단어', Gtk.CellRendererText(), text=0))
        sc = Gtk.ScrolledWindow(min_content_height=140); sc.add(self.words_view); box.pack_start(sc, False, True, 0)
        row = Gtk.Box(spacing=8)
        self.button(row, '선택한 단어 수정', self.edit_word)
        self.button(row, '선택한 단어 삭제', self.remove_word)
        box.pack_start(row, False, False, 0)
        self.heading(box, '기억한 띄어쓰기')
        self.cases_model = Gtk.ListStore(str, str)
        self.cases_view = Gtk.TreeView(model=self.cases_model)
        self.cases_view.append_column(Gtk.TreeViewColumn('원래 입력', Gtk.CellRendererText(), text=0))
        self.cases_view.append_column(Gtk.TreeViewColumn('기억한 띄어쓰기', Gtk.CellRendererText(), text=1))
        sc = Gtk.ScrolledWindow(min_content_height=140); sc.add(self.cases_view); box.pack_start(sc, False, True, 0)
        row = Gtk.Box(spacing=8)
        self.button(row, '추가', self.add_case)
        self.button(row, '선택 수정', self.edit_case)
        self.button(row, '선택 삭제', self.remove_case)
        self.button(row, '마지막으로 기억한 띄어쓰기 삭제', lambda: self.service('forget_last_learning'))
        self.button(row, '모두 삭제', lambda: self.service('clear_boundaries'))
        box.pack_start(row, False, False, 0)
        self.heading(box, '사용자 사전 파일과 동기화')
        row = Gtk.Box(spacing=8)
        self.button(row, '가져오기', lambda: self.wordbook_file(False))
        self.button(row, '내보내기', lambda: self.wordbook_file(True))
        self.button(row, '동기화 폴더 선택', self.choose_sync)
        self.button(row, '지금 동기화', self.sync_now)
        box.pack_start(row, False, False, 0)
        self.sync_label = self.note(box, '')
        self.wordbook_message = self.note(box, '')
        self.button(box, '동기화 중지', lambda: (self.save('syncFolder', ''), self.refresh_words()))
        self.refresh_words()

    def file_stamp(self):
        try:
            s = self.store.path.lstat()
            return (s.st_ino, s.st_mtime_ns, s.st_size)
        except FileNotFoundError:
            return None

    def poll_settings(self):
        if not self.get_visible(): return False
        try:
            stamp = self.file_stamp()
            if stamp == self._stamp: return True
            data = self.store.load()
            if data == self.data:
                # This window's own save. Refreshing would discard a half-typed
                # colour or word and the selected row.
                self._stamp = stamp
                return True
            self.data = data
            self._loading = True
            for key, widget in self.controls.items():
                value = data[key]
                if isinstance(widget, Gtk.Switch): widget.set_active(value)
                else: widget.set_active_id(str(value))
            self._loading = False
            self._stamp = stamp
            self.refresh_words()
            self.refresh_theme_widgets()
            self.refresh_privacy()
            self.refresh_update()
        except (SettingsError, OSError) as exc:
            self._loading = False
            self.sync_label.set_text('설정을 다시 읽지 못했습니다: ' + str(exc))
        return True

    def refresh_words(self):
        words = [[word] for word in self.data.get('userWords', [])]
        cases = [[case['compact'], case['spaced']] for case in self.data.get('learnedBoundaries', [])]
        for model, rows in ((self.words_model, words), (self.cases_model, cases)):
            # Keep the selected row when only a sync time changed.
            if [list(row) for row in model] == rows: continue
            model.clear()
            for row in rows: model.append(row)
        status = self.data.get('syncError')
        last = self.data.get('syncLast', 0)
        import datetime
        when = ''
        if last:
            try: when = ' · 마지막 동기화: ' + datetime.datetime.fromtimestamp(last).strftime('%Y-%m-%d %H:%M')
            except (ValueError, OSError, OverflowError): when = ''
        self.sync_label.set_text('동기화 폴더: ' + (self.data.get('syncFolder') or '선택하지 않음') + (' · 오류: ' + status if status else when))

    def add_word(self):
        word = self.new_word.get_text().strip()
        result = self.service('add_word', word)
        if result is not None: self.new_word.set_text('')

    def selected(self, view):
        model, it = view.get_selection().get_selected()
        return model[it][0] if it else None

    def input_dialog(self, title, fields):
        dialog = Gtk.Dialog(title=title, transient_for=self, flags=0)
        dialog.add_buttons('취소', Gtk.ResponseType.CANCEL, '저장', Gtk.ResponseType.OK)
        content = dialog.get_content_area()
        content.set_spacing(8)
        content.set_border_width(16)
        entries = []
        for label, value in fields:
            content.pack_start(Gtk.Label(label=label, xalign=0), False, False, 0)
            entry = Gtk.Entry()
            entry.set_text(value)
            content.pack_start(entry, False, False, 0)
            entries.append(entry)
        dialog.show_all()
        values = [e.get_text().strip() for e in entries] if dialog.run() == Gtk.ResponseType.OK else None
        dialog.destroy()
        return values

    def edit_word(self):
        word = self.selected(self.words_view)
        if not word: return
        result = self.input_dialog('단어 수정', [('단어', word)])
        if result: self.service('replace_word', word, result[0])

    def add_case(self):
        result = self.input_dialog('띄어쓰기 추가', [('붙여 쓴 입력', ''), ('기억할 띄어쓰기', '')])
        if result: self.service('set_boundary', result[0], result[1])

    def edit_case(self):
        model, it = self.cases_view.get_selection().get_selected()
        if it is None: return
        compact, spaced = model[it][0], model[it][1]
        result = self.input_dialog('띄어쓰기 수정', [('붙여 쓴 입력', compact), ('기억할 띄어쓰기', spaced)])
        if result: self.service('replace_boundary', compact, result[0], result[1])

    def remove_word(self):
        word = self.selected(self.words_view)
        if word: self.service('remove_word', word)

    def remove_case(self):
        case = self.selected(self.cases_view)
        if case: self.service('remove_boundary', case)

    def pick_path(self, action, title):
        dialog = Gtk.FileChooserDialog(title=title, transient_for=self, action=action)
        dialog.add_buttons('취소', Gtk.ResponseType.CANCEL, '선택', Gtk.ResponseType.OK)
        if action == Gtk.FileChooserAction.SAVE:
            dialog.set_do_overwrite_confirmation(True); dialog.set_current_name('maimusi-wordbook.json')
        result = dialog.get_filename() if dialog.run() == Gtk.ResponseType.OK else None
        dialog.destroy()
        return result

    def wordbook_file(self, exporting):
        action = Gtk.FileChooserAction.SAVE if exporting else Gtk.FileChooserAction.OPEN
        path = self.pick_path(action, '사용자 사전 내보내기' if exporting else '사용자 사전 가져오기')
        if not path: return
        try:
            import wordbook
            result = (wordbook.export_file if exporting else wordbook.import_file)(self.store, path)
            self.data = self.store.load()
            self.refresh_words()
            if exporting: self.wordbook_message.set_text('사용자 사전을 내보냈습니다.')
            else: self.wordbook_message.set_text(f'단어 {result[0]}개와 띄어쓰기 {result[1]}개를 가져왔습니다.')
        except (ImportError, ValueError, OSError, SettingsError) as exc:
            self.error(exc)

    def sync_now(self):
        def work():
            import wordbook
            return wordbook.sync_now(self.store)
        def done(data):
            self.data = data
            self.refresh_words()
            self.sync_label.set_text('동기화를 마쳤습니다.')
        self.async_call(self.sync_label, work, done)

    def choose_sync(self):
        path = self.pick_path(Gtk.FileChooserAction.SELECT_FOLDER, '동기화 폴더 선택')
        if path and self.save('syncFolder', path): self.refresh_words()

    def _appearance(self):
        box = self.page('후보창')
        self.heading(box, '후보 창 테마')
        self.note(box, 'X11의 매무시 후보창에 적용됩니다. Wayland에서는 데스크톱 확장 지원 여부에 따라 달라지며, 시스템 후보창은 데스크톱 설정을 따릅니다. 미리보기는 근사치입니다. 유리·투명도와 스퀘어클은 단색과 둥근 모서리로 대체됩니다.')
        self.extension_label = self.note(box, 'GNOME 확장 상태는 직접 확인할 수 있습니다.')
        extension_row = Gtk.Box(spacing=8)
        self.button(extension_row, 'GNOME 확장 상태 확인', self.check_extension)
        self.extension_enable_button = self.button(extension_row, 'GNOME 확장 켜기', self.enable_extension)
        self.extension_enable_button.set_sensitive(False)
        box.pack_start(extension_row, False, False, 0)
        preset = self.choice(box, 'candidatePreset', '테마', PRESETS)
        self.preset_control = preset
        self.updating_theme = False
        size = self.choice(box, 'candidateTextSize', '글자 크기', [('normal','보통'), ('large','크게'), ('xlarge','아주 크게')])
        self.preview = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.preview.set_name('maimusi-settings-preview')
        self.preview.set_halign(Gtk.Align.START)
        self.preview_provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.get_screen(), self.preview_provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.connect('destroy', lambda *_: Gtk.StyleContext.remove_provider_for_screen(self.get_screen(), self.preview_provider))
        box.pack_start(self.preview, False, False, 0)
        preset.connect('changed', lambda _: self.refresh_theme_widgets())
        size.connect('changed', lambda _: self.render_preview())
        self.heading(box, '사용자 지정')
        self.note(box, '세부 항목을 바꾸면 사용자 지정 테마로 저장합니다.')
        self.theme_widgets = {}
        for key, title, choices in [
            ('corner','모서리',[('rounded','둥근 모서리'),('square','각진 모서리')]),
            ('fontFamily','글꼴',self.font_choices()),
            ('selection','선택 항목 표시 방식',[('fill','채움'),('underline','밑줄'),('bar','왼쪽 막대')]),
            ('layout','배치',[('vertical','세로'),('horizontal','가로')])]:
            widget = Gtk.ComboBoxText()
            for value, label in choices: widget.append(value, label)
            current = self.theme().get(key)
            widget.set_active_id(('rounded' if current == 'squircle' else current) if current is not None else '')
            widget.connect('changed', self._theme_choice, key)
            self.theme_widgets[key] = widget
            self.row(box, title, widget)
        for key, title, minimum, maximum in [('radius','모서리 반지름',0,24), ('fontSize','글자 크기',12,24), ('padding','여백',2,16)]:
            widget = Gtk.SpinButton.new_with_range(minimum, maximum, 1)
            widget.set_value(self.theme().get(key, THEME_DEFAULT[key]))
            widget.connect('value-changed', lambda w, k: self.save_theme(k, float(w.get_value())), key)
            self.theme_widgets[key] = widget
            self.row(box, title, widget)
        for key, title in [('background','배경색'), ('border','테두리색'), ('text','글자색'), ('secondary','번호·설명'), ('selectionColor','선택 배경색'), ('selectionText','선택 글자색')]:
            widget = Gtk.Entry(placeholder_text='자동 또는 #RRGGBB')
            widget.set_width_chars(17)
            widget.set_text((self.theme().get(key) or '')[:7])
            widget.connect('activate', self._theme_color, key)
            widget.connect('focus-out-event', self._theme_color_blur, key)
            self.theme_widgets[key] = widget
            self.row(box, title, widget)
        for key, title in [('showNumbers','번호'), ('showNotes','후보 설명'), ('showTools','어절 경계 조정 키 안내'), ('showHint','키 안내')]:
            widget = Gtk.Switch(active=self.theme().get(key, THEME_DEFAULT[key]))
            widget.connect('notify::active', lambda w, _, k: self.save_theme(k, w.get_active()), key)
            self.theme_widgets[key] = widget
            self.row(box, title, widget)
        self.switch(box, 'fontAutoDownload', '필요할 때 후보 글꼴 자동 다운로드')
        self.font_status = self.note(box, '')
        row = Gtk.Box(spacing=8)
        self.download_font_button = self.button(row, '현재 글꼴 다운로드', self.download_font)
        self.button(row, '다운로드한 글꼴 삭제', self.remove_fonts)
        box.pack_start(row, False, False, 0)
        self.theme_widgets['radius'].set_sensitive(self.theme().get('corner') != 'square')
        self.render_preview(); self.refresh_font()

    def theme(self):
        data = dict(THEME_DEFAULT)
        preset = self.data.get('candidatePreset', 'glass')
        if preset == 'custom' and isinstance(self.data.get('candidateTheme'), dict): data.update(self.data['candidateTheme'])
        else: data.update(PRESET_THEME.get(preset, PRESET_THEME['glass']))
        return data

    def save_theme(self, key, value):
        if self.updating_theme or self._loading: return
        def edit(data):
            theme = dict(THEME_DEFAULT)
            preset = data.get('candidatePreset', 'glass')
            if preset == 'custom' and isinstance(data.get('candidateTheme'), dict): theme.update(data['candidateTheme'])
            else: theme.update(PRESET_THEME.get(preset, PRESET_THEME['glass']))
            theme[key] = value
            data['candidateTheme'] = theme
            data['candidatePreset'] = 'custom'
        try:
            self.data = self.store.update(edit)
            self.updating_theme = True
            self.preset_control.set_active_id('custom')
            self.updating_theme = False
            self.theme_widgets['radius'].set_sensitive(self.theme().get('corner') != 'square')
            self.render_preview()
            if hasattr(self, 'font_status'): self.refresh_font()
        except (SettingsError, ValueError, OSError) as exc: self.error(exc)

    def refresh_theme_widgets(self):
        if self.updating_theme: return
        theme = self.theme()
        self.updating_theme = True
        for key, widget in self.theme_widgets.items():
            value = theme.get(key)
            if isinstance(widget, Gtk.ComboBoxText): widget.set_active_id(('rounded' if value == 'squircle' else value) or '')
            elif isinstance(widget, Gtk.SpinButton): widget.set_value(value)
            elif isinstance(widget, Gtk.Entry): widget.set_text((value or '')[:7])
            elif isinstance(widget, Gtk.Switch): widget.set_active(value)
        self.updating_theme = False
        self.theme_widgets['radius'].set_sensitive(theme.get('corner') != 'square')
        self.render_preview()
        if hasattr(self, 'font_status'): self.refresh_font()

    def _theme_choice(self, widget, key):
        value = widget.get_active_id()
        if value is not None: self.save_theme(key, value or None)

    def _theme_color_blur(self, widget, _event, key):
        self._theme_color(widget, key)
        return False

    def _theme_color(self, widget, key):
        import re
        text = widget.get_text().strip()
        if text and not re.fullmatch(r'#[0-9a-fA-F]{6}', text):
            self.error('색상은 #RRGGBB 형식으로 입력하세요.')
            return
        if (self.theme().get(key) or '')[:7] != text: self.save_theme(key, text or None)

    def render_preview(self):
        if not hasattr(self, 'preview'): return
        import re
        try:
            from candidate_theme import theme_for
            theme = theme_for(self.data)
        except ImportError:
            theme = self.theme()
            scale = {'normal':1, 'large':1.25, 'xlarge':1.5}.get(self.data.get('candidateTextSize'), 1)
            for key in ('fontSize', 'padding', 'radius'): theme[key] = round(theme[key] * scale)
            if theme.get('corner') == 'square': theme['radius'] = 0
        for child in self.preview.get_children(): self.preview.remove(child)
        rows = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL if theme.get('layout') == 'horizontal' else Gtk.Orientation.VERTICAL, spacing=1)
        for i, text in enumerate(('學校', '학교')):
            button = Gtk.Button()
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.set_can_focus(False)
            button.get_style_context().add_class('preview-candidate')
            if i == 0: button.get_style_context().add_class('preview-selected')
            label = (str(i+1) + '. ' if theme.get('showNumbers') else '') + text
            if i == 0 and theme.get('showNotes'): label += '  학교 학'
            button.add(Gtk.Label(label=label, xalign=0))
            rows.pack_start(button, False, False, 0)
        self.preview.pack_start(rows, False, False, 0)
        if theme.get('showTools'): self.preview.pack_start(Gtk.Label(label='축소   확장'), False, False, 0)
        if theme.get('showHint'): self.preview.pack_start(Gtk.Label(label='↑↓ 후보  ·  Enter 확정'), False, False, 0)
        def color(key, fallback):
            value = theme.get(key)
            return value[:7] if isinstance(value, str) and re.fullmatch(r'#[0-9a-fA-F]{6}(?:[0-9a-fA-F]{2})?', value) else fallback
        background, foreground, border = color('background','#f5f5f5'), color('text','#202020'), color('border','#bdbdbd')
        selected, selected_text = color('selectionColor','#356bc5'), color('selectionText','#ffffff')
        selection = theme.get('selection')
        selection_css = (f'border-bottom: 2px solid {selected}; color: {selected_text};' if selection == 'underline' else
                         f'border-left: 3px solid {selected};' if selection == 'bar' else
                         f'background: {selected}; color: {selected_text};')
        family = theme.get('fontFamily')
        font = f'font-family: "{family}";' if isinstance(family, str) and re.fullmatch(r'[\w -]{1,64}', family) else ''
        css = (f'#maimusi-settings-preview {{ background: {background}; color: {foreground}; border: 1px solid {border}; '
               f'border-radius: {int(theme.get("radius", 12))}px; padding: {int(theme.get("padding", 8))}px; '
               f'{font} font-size: {int(theme.get("fontSize", 15))}px; }} '
               f'#maimusi-settings-preview button.preview-candidate {{ color: {foreground}; padding: 3px 6px; }} '
               f'#maimusi-settings-preview button.preview-selected {{ {selection_css} }}')
        self.preview_provider.load_from_data(css.encode('utf-8'))
        self.preview.show_all()

    def extension_state(self):
        import shutil
        import subprocess
        tool = shutil.which('gnome-extensions')
        if not tool: return 'missing_tool'
        uuid = 'maimusi@sebansios.com'
        def listing(*args):
            result = subprocess.run([tool, 'list', *args], capture_output=True, text=True, timeout=8, check=True)
            return set(result.stdout.splitlines())
        if uuid not in listing(): return 'not_installed'
        return 'enabled' if uuid in listing('--enabled') else 'disabled'

    def _show_extension(self, state):
        messages = {'missing_tool':'GNOME 확장 도구가 설치되어 있지 않습니다.',
                    'not_installed':'매무시 GNOME 확장이 설치되어 있지 않습니다.',
                    'disabled':'매무시 GNOME 확장이 꺼져 있습니다.',
                    'enabled':'매무시 GNOME 확장이 활성화되어 있습니다. 실제 실행 상태는 GNOME에서 확인하세요.'}
        self.extension_label.set_text(messages.get(state, 'GNOME 확장 상태를 확인할 수 없습니다.'))
        self.extension_enable_button.set_sensitive(state == 'disabled')

    def check_extension(self):
        self.extension_enable_button.set_sensitive(False)
        self.async_call(self.extension_label, self.extension_state, self._show_extension)

    def enable_extension(self):
        # Called only from the user's explicit button action; opening settings
        # and checking status never change the running desktop.
        self.extension_enable_button.set_sensitive(False)
        def work():
            import shutil
            import subprocess
            tool = shutil.which('gnome-extensions')
            if not tool: return 'missing_tool'
            subprocess.run([tool, 'enable', 'maimusi@sebansios.com'], capture_output=True, text=True, timeout=8, check=True)
            return self.extension_state()
        self.async_call(self.extension_label, work, self._show_extension)

    def async_call(self, label, operation, on_done):
        label.set_text('처리 중…')
        def run():
            try:
                value = operation()
            except Exception as exc:
                GLib.idle_add(label.set_text, '처리하지 못했습니다: ' + str(exc))
            else:
                GLib.idle_add(on_done, value)
        threading.Thread(target=run, daemon=True).start()

    def font_choices(self):
        import re
        choices = [('', '시스템'), ('Noto Sans CJK KR', 'Noto 고딕'), ('Noto Serif CJK KR', 'Noto 명조')]
        seen = {value for value, _ in choices}
        context = self.get_pango_context()
        for family in sorted(context.list_families(), key=lambda f: f.get_name().casefold()):
            name = family.get_name()
            if name in seen or not re.fullmatch(r'[\w -]{1,64}', name): continue
            desc = Pango.FontDescription.from_string(name + ' 13')
            font = context.load_font(desc)
            if font and font.has_char('한') and font.has_char('국'):
                choices.append((name, name)); seen.add(name)
        # Preserve a valid existing custom family even when temporarily absent.
        current = self.theme().get('fontFamily')
        if current and current not in seen and re.fullmatch(r'[\w -]{1,64}', current):
            choices.append((current, current + ' (사용 불가)'))
        return choices

    def font_family(self):
        return self.theme().get('fontFamily')

    def refresh_font(self):
        family = self.font_family()
        downloadable = family in ('Noto Sans CJK KR', 'Noto Serif CJK KR')
        self.download_font_button.set_sensitive(downloadable)
        if not downloadable:
            self.font_status.set_text('글꼴: ' + (family or '시스템 기본 글꼴'))
            return
        try:
            import platform_services
            value = platform_services.font_status(family)
            self.font_status.set_text('글꼴: ' + ('다운로드됨' if value['status'] == 'downloaded' else '다운로드 가능') + f" ({value['bytes']:,}바이트)")
        except Exception as exc: self.font_status.set_text('글꼴 상태를 확인할 수 없습니다: ' + str(exc))

    def download_font(self):
        family = self.font_family()
        if family not in ('Noto Sans CJK KR', 'Noto Serif CJK KR'): return
        def work():
            import platform_services
            return platform_services.download_font(family)
        self.async_call(self.font_status, work, lambda _: self.refresh_font())

    def remove_fonts(self):
        def work():
            import platform_services
            return platform_services.remove_fonts()
        self.async_call(self.font_status, work, lambda _: self.refresh_font())

    def _privacy(self):
        box = self.page('개인정보')
        self.heading(box, '이 기기에 저장된 정보')
        self.privacy_label = self.note(box, '')
        self.network_label = self.note(box, '')
        self.button(box, '저장 상태 새로고침', self.refresh_privacy)
        self.refresh_privacy()

    def _updates(self):
        box = self.page('업데이트')
        self.heading(box, '버전과 업데이트')
        import json
        candidates = [Path(__file__).resolve().parent / 'versions.json', Path(__file__).resolve().parent.parent / 'versions.json']
        version_file = next((p for p in candidates if p.is_file()), None)
        try:
            self.version = json.loads(version_file.read_text(encoding='utf-8')) if version_file else None
        except (OSError, ValueError): self.version = None
        if not isinstance(self.version, dict) or any(key not in self.version for key in ('product', 'engine', 'build')) or type(self.version.get('build')) is not int:
            self.version = None
        self.note(box, f"매무시 {self.version['product']} · 엔진 {self.version['engine']} · 빌드 {self.version['build']}" if self.version else '버전 정보를 확인할 수 없습니다.')
        self.switch(box, 'updateAutoCheck', '자동으로 업데이트 확인')
        self.update_label = self.note(box, '')
        self.release = None
        row = Gtk.Box(spacing=8)
        self.button(row, '업데이트 확인', self.check_update)
        self.download_button = self.button(row, '새 버전 다운로드', self.download_update)
        self.download_button.set_sensitive(False)
        self.install_button = self.button(row, '설치 프로그램으로 열기', self.install_update)
        self.install_button.set_sensitive(False)
        self.package = None
        box.pack_start(row, False, False, 0)
        self.refresh_update()

    def refresh_update(self):
        if self.release or self.package: return  # keep the details on screen
        status_text = {'available':'새 버전이 있습니다. 확인 버튼으로 세부 정보를 불러오세요.', 'up_to_date':'마지막 확인에서 최신 버전입니다.', 'unavailable':'Linux 업데이트 정보를 사용할 수 없습니다.', 'error':'마지막 확인에 실패했습니다.'}
        self.update_label.set_text(status_text.get(self.data.get('updateStatus'), '아직 확인하지 않았습니다.'))

    def refresh_privacy(self):
        try:
            self.data = self.store.load()
            p = self.store.path
            cache = os.environ.get('XDG_CACHE_HOME')
            if not cache or not os.path.isabs(cache): cache = str(Path.home() / '.cache')
            fonts = Path(cache) / 'maimusi' / 'fonts'
            if fonts.is_symlink():
                font_state = '안전하지 않은 글꼴 폴더'
            elif not fonts.exists():
                font_state = '없음'
            else:
                entries = [x for x in fonts.iterdir() if not x.is_symlink() and x.is_file()]
                font_state = f'{len(entries)}개 · {sum(x.stat().st_size for x in entries):,}바이트'
            self.network_label.set_text('네트워크 사용: 글꼴 다운로드 ' + ('자동 또는 직접' if self.data.get('fontAutoDownload') else '직접만') + ' · 업데이트 확인 ' + ('자동 또는 직접' if self.data.get('updateAutoCheck') else '직접만') + ' · 사용자 사전 ' + ('선택한 폴더로 동기화' if self.data.get('syncFolder') else '동기화 안 함'))
            self.privacy_label.set_text(f"설정 파일: {p} ({'있음' if p.exists() else '아직 없음'})\n사용자 사전: {len(self.data['userWords'])}개 · 기억한 띄어쓰기: {len(self.data['learnedBoundaries'])}개\n다운로드한 글꼴: {font_state}\n사용자 사전 동기화: {'사용 중' if self.data['syncFolder'] else '사용 안 함'}")
        except (OSError, SettingsError) as exc: self.privacy_label.set_text('저장 상태를 확인할 수 없습니다: ' + str(exc))

    def check_update(self):
        if not self.version:
            self.update_label.set_text('버전 정보가 없어 확인할 수 없습니다.'); return
        self.download_button.set_sensitive(False); self.release = None
        self.install_button.set_sensitive(False); self.package = None
        def work():
            import platform_services
            return platform_services.check_update(self.version['build'])
        def done(value):
            status = value.get('status')
            self.release = value.get('release') if status == 'available' else None
            self.download_button.set_sensitive(self.release is not None)
            news = f"새 버전: 매무시 {value.get('version')}" + ''.join('\n· ' + note for note in value.get('notes', []))
            self.update_label.set_text({'available':news, 'up_to_date':'최신 버전입니다.', 'unavailable':'Linux 업데이트 정보를 사용할 수 없습니다.'}.get(status, '업데이트 상태를 확인할 수 없습니다.'))
        self.async_call(self.update_label, work, done)

    def download_update(self):
        if not self.release: return
        directory = self.pick_path(Gtk.FileChooserAction.SELECT_FOLDER, '다운로드할 폴더 선택')
        if not directory: return
        release = self.release
        def work():
            import platform_services
            return platform_services.download_update(release, directory)
        self.async_call(self.update_label, work, self.downloaded_update)

    def downloaded_update(self, path):
        self.package = Path(path)
        self.install_button.set_sensitive(True)
        self.update_label.set_selectable(True)  # the command can be copied
        self.update_label.set_text(f'다운로드 완료: {path}\n설치는 배포판의 설치 프로그램이 맡습니다. 터미널에서는 이 명령을 씁니다.\n' + self.install_command())

    def install_command(self):
        import shlex
        return ('sudo dnf install ' if self.package.suffix == '.rpm' else 'sudo apt install ') + shlex.quote(str(self.package))

    def install_update(self):
        if not self.package: return
        try: Gio.AppInfo.launch_default_for_uri(self.package.as_uri(), None)
        except GLib.Error: self.update_label.set_text('이 패키지를 열 설치 프로그램이 없습니다. 터미널에서 이 명령을 쓰세요.\n' + self.install_command())


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument('--words', action='store_true', help='open the wordbook')
    parser.add_argument('--updates', action='store_true', help='check for a new version')
    args = parser.parse_args(argv)
    # Desktops find the icon by the desktop file's name (Wayland) or the window's own icon (X11).
    GLib.set_prgname('maimusi-preferences')
    Gtk.Window.set_default_icon_name('maimusi')
    try:
        window = Preferences(words=args.words, updates=args.updates)
    except (SettingsError, OSError) as exc:
        dialog = Gtk.MessageDialog(message_type=Gtk.MessageType.ERROR, buttons=Gtk.ButtonsType.CLOSE, text='설정을 열 수 없습니다')
        dialog.format_secondary_text(str(exc)); dialog.run(); dialog.destroy()
        return 1
    window.show_all()
    Gtk.main()
    return 0
