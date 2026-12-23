"""Non-activating X11 candidate window; IBus draws the Wayland fallback."""
import ctypes
import threading
import time
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib

from candidate_theme import theme_for

PAGE_SIZE = 9

class CandidateWindow:
    def __init__(self, on_select, on_key):
        self.on_select, self.on_key = on_select, on_key
        self.font_attempts = {}
        self.window = Gtk.Window(type=Gtk.WindowType.POPUP)
        self.window.set_accept_focus(False)
        self.window.set_focus_on_map(False)
        self.window.set_type_hint(Gdk.WindowTypeHint.POPUP_MENU)
        self.window.set_name('maimusi-candidates')
        self.window.set_title('매무시 후보')
        self.provider = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_screen(self.window.get_screen(), self.provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.window.connect('destroy', lambda *_: None)

    def hide(self):
        self.window.hide()

    def close(self):
        Gtk.StyleContext.remove_provider_for_screen(self.window.get_screen(), self.provider)
        self.window.destroy()

    def ensure_font_coverage(self, items, theme, settings):
        family = theme['fontFamily']
        if not settings.get('fontAutoDownload', True) or family not in ('Noto Sans CJK KR', 'Noto Serif CJK KR'):
            return
        # Only request a family when a candidate actually needs an uncovered extension glyph.
        chars = {ord(ch) for item in items for ch in item if 0x20000 <= ord(ch) <= 0x323af}
        if not chars or time.monotonic() < self.font_attempts.get(family, 0):
            return
        from gi.repository import Pango
        desc = Pango.FontDescription.from_string(family + ' ' + str(theme['fontSize']))
        font = self.window.get_pango_context().load_font(desc)
        if font and all(font.has_char(chr(ch)) for ch in chars):
            return
        self.font_attempts[family] = time.monotonic() + 300
        def fetch():
            try:
                from platform_services import font_status, download_font
                if font_status(family).get('status') != 'downloaded':
                    download_font(family)
                # The GUI or another process may have installed the font after
                # this Pango fontmap was initialised, so refresh in both cases.
                GLib.idle_add(self.refresh_fonts)
            except Exception:
                pass
        threading.Thread(target=fetch, daemon=True).start()

    def refresh_fonts(self):
        gi.require_version('PangoCairo', '1.0')
        gi.require_version('PangoFc', '1.0')
        from gi.repository import PangoCairo, PangoFc
        # Fontconfig was initialised before the new per-user configuration was
        # written; refresh it before notifying the existing Pango font map.
        try:
            fontconfig = ctypes.CDLL('libfontconfig.so.1')
            fontconfig.FcInitReinitialize.restype = ctypes.c_int
            fontconfig.FcInitReinitialize()
        except (OSError, AttributeError):
            pass
        fontmap = PangoCairo.FontMap.get_default()
        if isinstance(fontmap, PangoFc.FontMap):
            fontmap.config_changed()
        def invalidate(widget):
            widget.get_pango_context().changed()
            widget.queue_resize()
            widget.queue_draw()
            if isinstance(widget, Gtk.Container):
                for child in widget.get_children():
                    invalidate(child)
        invalidate(self.window)
        return False

    def show(self, items, notes, selected, actions, settings, rect):
        if not items or selected < 0 or rect is None:
            self.hide()
            return False
        t = theme_for(settings)
        self.ensure_font_coverage(items, t, settings)
        for old in self.window.get_children():
            self.window.remove(old)
        layout = Gtk.Orientation.HORIZONTAL if t['layout'] == 'horizontal' else Gtk.Orientation.VERTICAL
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        rows = Gtk.Box(orientation=layout, spacing=1)
        outer.pack_start(rows, False, False, 0)
        page = selected // PAGE_SIZE
        start = page * PAGE_SIZE
        for index in range(start, min(start + PAGE_SIZE, len(items))):
            label = (str(index - start + 1) + '. ' if t['showNumbers'] else '') + items[index]
            button = Gtk.Button()
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.pack_start(Gtk.Label(label=label, xalign=0), False, False, 0)
            if t['showNotes'] and index < len(notes) and notes[index]:
                note = Gtk.Label(label=notes[index])
                note.get_style_context().add_class('note')
                row.pack_start(note, False, False, 0)
            button.add(row)
            button.set_can_focus(False)
            button.set_relief(Gtk.ReliefStyle.NONE)
            button.get_style_context().add_class('candidate')
            if index == selected:
                button.get_style_context().add_class('selected')
            button.connect('clicked', lambda _button, i=index: GLib.idle_add(self.on_select, i))
            rows.pack_start(button, False, False, 0)
        tools = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        if len(items) > PAGE_SIZE:
            for label, target in [('‹', max(0, start - PAGE_SIZE)), ('›', min(len(items)-1, start + PAGE_SIZE))]:
                button = Gtk.Button(label=label); button.set_can_focus(False)
                button.connect('clicked', lambda _button, i=target: GLib.idle_add(self.on_key, 'page', i))
                tools.pack_start(button, False, False, 0)
            tools.pack_start(Gtk.Label(label=f'{page + 1}/{(len(items) + PAGE_SIZE - 1) // PAGE_SIZE}'), False, False, 3)
        if t['showTools']:
            for mask, key, label in [(1, 12, '축소'), (2, 13, '확장'), (4, 14, '앞 합침'), (8, 15, '뒤 합침')]:
                if actions & mask:
                    button = Gtk.Button(label=label); button.set_can_focus(False)
                    button.connect('clicked', lambda _button, k=key: GLib.idle_add(self.on_key, 'segment', k))
                    tools.pack_start(button, False, False, 0)
        if tools.get_children():
            outer.pack_start(tools, False, False, 0)
        if t['showHint']:
            outer.pack_start(Gtk.Label(label='↑↓ 후보  ·  Enter 확정'), False, False, 0)
        self.window.add(outer)
        selection = ('border-bottom: 2px solid ' + t['selectionColor'] + '; color: ' + t['selectionText'] + ';'
                     if t['selection'] == 'underline' else
                     'border-left: 3px solid ' + t['selectionColor'] + ';' if t['selection'] == 'bar' else
                     'background: ' + t['selectionColor'] + '; color: ' + t['selectionText'] + ';')
        t['font_rule'] = 'font-family: "' + t['fontFamily'] + '";' if t['fontFamily'] else ''
        css = ('#maimusi-candidates { background: %(background)s; color: %(text)s; border: 1px solid %(border)s; '
               'border-radius: %(radius)spx; padding: %(padding)spx; %(font_rule)s font-size: %(fontSize)spx; } '
               '#maimusi-candidates button.candidate { color: %(text)s; padding: 3px 6px; } '
               '#maimusi-candidates label.note { color: %(secondary)s; font-size: 85%%; } '
               '#maimusi-candidates button.candidate:hover { background: %(border)s; } '
               '#maimusi-candidates button.selected { ' + selection + ' }') % t
        self.provider.load_from_data(css.encode('utf-8'))
        self.window.show_all()
        width, height = self.window.get_size()
        x, y, w, h = rect
        display = Gdk.Display.get_default()
        monitor = display.get_monitor_at_point(x, y) if display else None
        if monitor:
            bounds = monitor.get_workarea()
            x = max(bounds.x, min(x, bounds.x + bounds.width - width))
            y = y + h if y + h + height <= bounds.y + bounds.height else max(bounds.y, y - height)
        else:
            y += h
        self.window.move(x, y)
        return True
