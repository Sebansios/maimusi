"""A synthetic selected range for isolated IBus surrounding-text tests."""
import os
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk
window = Gtk.Window(title='Maimusi Selection Test')
view = Gtk.TextView()
window.add(view)
window.set_default_size(500, 180)
buffer = view.get_buffer()
def changed(buf):
    with open(os.environ['TEST_RESULT'], 'w', encoding='utf-8') as output:
        output.write(buf.get_text(buf.get_start_iter(), buf.get_end_iter(), True))
buffer.connect('changed', changed)
buffer.set_text('앞 가나다 뒤')
buffer.select_range(buffer.get_iter_at_offset(2), buffer.get_iter_at_offset(5))
window.connect('destroy', Gtk.main_quit)
window.show_all(); view.grab_focus()
Gtk.main()
