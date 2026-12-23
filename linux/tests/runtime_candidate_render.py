"""Exercise and capture the real GTK candidate panel under an isolated X server."""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gtk, Gdk, GLib
from candidate_window import CandidateWindow, theme_for
Gtk.init([])
assert theme_for({'candidatePreset':'hanji'})['radius'] == 0
assert theme_for({'candidateTextSize':'xlarge'})['fontSize'] == 24
chosen, commands = [], []
window = CandidateWindow(lambda i: chosen.append(i), lambda kind, value: commands.append((kind,value)))
items = ['후보'+str(i) for i in range(20)]
assert window.show(items, ['한자']*20, 10, 15, {'candidatePreset':'celadon','candidateTextSize':'large'}, (10,10,1,18))
while Gtk.events_pending(): Gtk.main_iteration_do(False)
w = window.window.get_window()
pix = Gdk.pixbuf_get_from_window(w, 0, 0, w.get_width(), w.get_height())
assert pix is not None
pix.savev(os.environ['CANDIDATE_SCREENSHOT'], 'png', [], [])
outer = window.window.get_children()[0]
rows = outer.get_children()[0].get_children()
rows[2].clicked()
while Gtk.events_pending(): Gtk.main_iteration_do(False)
assert chosen == [11], chosen
assert any('축소' in b.get_label() for b in outer.get_children()[1].get_children() if isinstance(b, Gtk.Button))
assert window.refresh_fonts() is False
window.close()
print('PASS GTK candidate style, paging, click and segment controls')
