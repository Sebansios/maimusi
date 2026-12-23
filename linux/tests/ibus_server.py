import sys
sys.path.insert(0,'linux')
import adapter
from gi.repository import IBus,GLib
IBus.init(); adapter.HELPER=adapter.Helper(); bus=IBus.Bus.new(); factory=IBus.Factory.new(bus.get_connection()); factory.add_engine('maimusi',adapter.Engine.__gtype__)
c=IBus.Component.new('org.freedesktop.IBus.Maimusi','Maimusi','0.5.3','All rights reserved','Maimusi','https://sebansios.com/maimusi','','')
e=IBus.EngineDesc.new('maimusi','매무시','Hangul input method with automatic spacing','ko','All rights reserved','Maimusi','','us')
c.add_engine(e); print('registered',bus.register_component(c),flush=True)
GLib.MainLoop().run()
