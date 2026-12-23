import time,gi
gi.require_version('IBus','1.0')
from gi.repository import IBus,GLib
IBus.init(); bus=IBus.Bus.new(); assert bus.is_connected()
ctx=bus.create_input_context('isolated-test'); events=[]
ctx.connect('update-preedit-text',lambda _,t,c,v: events.append(('preedit',t.get_text(),v)))
ctx.connect('commit-text',lambda _,t: events.append(('commit',t.get_text())))
ctx.connect('update-lookup-table',lambda _,t,v: events.append(('lookup',t.get_number_of_candidates(),v)))
ctx.set_capabilities(IBus.Capabilite.PREEDIT_TEXT | IBus.Capabilite.LOOKUP_TABLE | IBus.Capabilite.FOCUS)
def pump():
 for i in range(20):
  while GLib.MainContext.default().iteration(False): pass
  time.sleep(.01)
def key(k,state=0):
 r=ctx.process_key_event(k,0,state);pump();return r
ctx.focus_in(); ctx.set_engine('maimusi');pump()
for c in 'rksk': assert key(ord(c))
assert ('preedit','가나',True) in events, events
assert not key(IBus.KEY_Shift_L)
assert key(IBus.KEY_BackSpace)
assert ('preedit','가ㄴ',True) in events, events
assert key(ord('k'))
assert key(IBus.KEY_space)
assert key(IBus.KEY_space)
assert any(e[0]=='lookup' and e[1]>0 and e[2] for e in events), events
assert key(IBus.KEY_Return)
assert any(e[0]=='commit' for e in events), events
for c in 'rk': assert key(ord(c))
ctx.focus_out();pump()
assert ('commit','가') in events, events
print('PASS isolated IBus preedit, modifiers, backspace, candidates, commit, focus out',flush=True)
