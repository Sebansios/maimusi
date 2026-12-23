#!/usr/bin/python3
"""A real GTK input target for the installed IBus package smoke test."""
import os
import gi

gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib

window = Gtk.Window(title="Maimusi installed package smoke")
entry = Gtk.Entry()
window.add(entry)
window.connect("destroy", Gtk.main_quit)

def finish(_entry):
    with open(os.environ["MAIMUSI_TEST_RESULT"], "w", encoding="utf-8") as result:
        result.write(entry.get_text())
    Gtk.main_quit()

entry.connect("activate", finish)
window.show_all()
entry.grab_focus()
GLib.timeout_add_seconds(25, lambda: (Gtk.main_quit(), False)[1])
Gtk.main()
