"""Capture only the explicitly named X11 test window."""
import sys
import gi
gi.require_version('Gdk', '3.0')
gi.require_version('GdkX11', '3.0')
from gi.repository import Gdk, GdkX11
window = GdkX11.X11Window.foreign_new_for_display(Gdk.Display.get_default(), int(sys.argv[1]))
if window is None:
    raise SystemExit('test window not found')
pixbuf = Gdk.pixbuf_get_from_window(window, 0, 0, window.get_width(), window.get_height())
if pixbuf is None:
    raise SystemExit('test window capture failed')
pixbuf.savev(sys.argv[2], 'png', [], [])
