"""Drive the actual GTK preferences switch in the isolated runtime test."""
import gi
import sys
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, GLib
from preferences import Preferences
window = Preferences()
window.show_all()
def toggle():
    if '--word-theme' in sys.argv:
        window.new_word.set_text('학교에간다')
        window.add_word()
        window.preset_control.set_active_id('celadon')
        window.controls['candidateTextSize'].set_active_id('large')
    else:
        window.controls['convertOnSpace'].set_active(False)
    GLib.timeout_add(500, lambda: (window.destroy(), False)[1])
    return False
GLib.timeout_add(500, toggle)
Gtk.main()
