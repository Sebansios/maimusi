import sys
sys.path.insert(0,'linux')
import adapter
from gi.repository import IBus,GLib

class FixedCandidates:
    proc = True

    def request(self, op, text):
        if op == 'space':
            return {'text': text}
        return {'items': [f'후보{i}' for i in range(20)], 'notes': ['시험'] * 20}

IBus.init()
adapter.HELPER = FixedCandidates()
bus = IBus.Bus.new()
factory = IBus.Factory.new(bus.get_connection())
factory.add_engine('maimusi', adapter.Engine.__gtype__)
c=IBus.Component.new('org.freedesktop.IBus.Maimusi','Maimusi','0.5.3','All rights reserved','Maimusi','https://sebansios.com/maimusi','','')
e=IBus.EngineDesc.new('maimusi','매무시','Hangul input method with automatic spacing','ko','All rights reserved','Maimusi','','us')
c.add_engine(e); print('registered',bus.register_component(c),flush=True)
GLib.MainLoop().run()
