import os,gi
gi.require_version('Gtk','3.0');gi.require_version('Gdk','3.0')
from gi.repository import Gtk,Gdk
win=Gtk.Window(title='Maimusi Isolated GTK Test');win.set_default_size(600,220)
view=Gtk.TextView();win.add(view);buf=view.get_buffer()
def changed(b):
 text=b.get_text(b.get_start_iter(),b.get_end_iter(),True)
 with open(os.environ['TEST_RESULT'],'w') as f: f.write(text)
buf.connect('changed',changed)
def key(_,event):
 if event.keyval==Gdk.KEY_F12:
  w=win.get_window(); p=Gdk.pixbuf_get_from_window(w,0,0,w.get_width(),w.get_height());p.savev(os.environ['TEST_SCREEN'],'png',[],[]);return True
 return False
win.connect('key-press-event',key);win.connect('destroy',Gtk.main_quit);win.show_all();view.grab_focus();Gtk.main()
