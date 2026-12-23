import os,gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk
win=Gtk.Window(title='Maimusi Focus Source');view=Gtk.TextView();win.add(view);win.set_default_size(500,200)
buf=view.get_buffer()
def changed(b):
 with open(os.environ['TEST_RESULT'],'w') as f: f.write(b.get_text(b.get_start_iter(),b.get_end_iter(),True))
buf.connect('changed',changed)
other=Gtk.Window(title='Maimusi Focus Target');other.add(Gtk.Entry());other.set_default_size(300,100)
win.connect('destroy',Gtk.main_quit);win.show_all();other.show_all();Gtk.main()
