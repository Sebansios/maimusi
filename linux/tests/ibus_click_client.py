import time,gi
gi.require_version('IBus','1.0')
from gi.repository import IBus,GLib
IBus.init(); bus=IBus.Bus.new(); assert bus.is_connected()
panel=IBus.PanelService.new(bus.get_connection()); print('panel name',bus.request_name('org.freedesktop.IBus.Panel',0),flush=True)
ctx=bus.create_input_context('click-test'); events=[]
ctx.connect('update-preedit-text',lambda _,t,c,v: events.append(('preedit',t.get_text(),v)))
ctx.connect('update-lookup-table',lambda _,t,v: events.append(('lookup',t.get_number_of_candidates(),t.get_cursor_pos(),v)))
ctx.set_capabilities(IBus.Capabilite.PREEDIT_TEXT | IBus.Capabilite.LOOKUP_TABLE | IBus.Capabilite.FOCUS)
def pump():
 for i in range(20):
  while GLib.MainContext.default().iteration(False): pass
  time.sleep(.01)
def key(k):
 assert ctx.process_key_event(k,0,0); pump()
ctx.focus_in(); ctx.set_engine('maimusi');pump()
for c in 'gkrry': key(ord(c))
key(IBus.KEY_space); key(IBus.KEY_space)
panel.page_down(); pump()
assert ('lookup', 24, 10, True) in events, events
panel.candidate_clicked(2,1,0); pump()
assert ('preedit', '후보10', True) in events, events
print('PASS second-page candidate click through IBus panel D-Bus', flush=True)
