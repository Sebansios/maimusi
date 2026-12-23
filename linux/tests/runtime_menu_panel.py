"""Send an IBus panel property action in an isolated D-Bus session."""
import sys
import gi
gi.require_version('IBus', '1.0')
from gi.repository import IBus, GLib
IBus.init()
bus = IBus.Bus.new()
if not bus.is_connected():
    raise SystemExit('IBus unavailable')
panel = IBus.PanelService.new(bus.get_connection())
if bus.request_name('org.freedesktop.IBus.Panel', 0) != 1:
    raise SystemExit('Unable to own isolated panel service')
loop = GLib.MainLoop()
def activate():
    panel.property_activate(sys.argv[1], 0)
    GLib.timeout_add(500, lambda: (loop.quit(), False)[1])
    return False
GLib.timeout_add(500, activate)
loop.run()
