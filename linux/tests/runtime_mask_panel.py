"""Observe hidden segment mask through the real IBus panel D-Bus service."""
import os
import gi
gi.require_version('IBus', '1.0')
from gi.repository import IBus, GLib

class Panel(IBus.PanelService):
    __gtype_name__ = 'MaimusiMaskProbe'
    def record(self, prop):
        if prop and prop.get_key() == 'maimusi.segment.actions':
            with open(os.environ['MASK_RESULT'], 'a', encoding='utf-8') as out:
                out.write(prop.get_label().get_text() + '\n')
    def do_register_properties(self, props):
        index = 0
        while True:
            prop = props.get(index)
            if prop is None:
                break
            self.record(prop)
            index += 1
    def do_update_property(self, prop):
        self.record(prop)

IBus.init()
bus = IBus.Bus.new()
if not bus.is_connected():
    raise SystemExit('IBus unavailable')
panel = Panel(connection=bus.get_connection(), object_path=IBus.PATH_PANEL)
if bus.request_name('org.freedesktop.IBus.Panel', 0) != 1:
    raise SystemExit('Unable to own isolated panel')
GLib.MainLoop().run()
