import sys
sys.path[:0]=['.deps','Aurora']
import ui as u
u.save=lambda:None
assert len(u.db)==398 and len(u.order)==len(set(u.order))==15
assert len(u.platforms)==16 and len(u.genres)==10
for i in range(15):
 assert u.key('a')=='play';u.draw();u.key('right')
for direction,target in [('l',2),('r',0)]:
 for han in (False,True):
  for query in ('','XY15','星野','0000000000'):
   u.tab=0;u.key('l');u.query=query
   if han:u.key('select')
   u.key('l2');u.key('r2');u.draw()
   u.key(direction);assert u.mode=='' and u.tab==target
u.query='';u.tab=0;u.key('r');u.key('y');assert u.fav==[0] and u.tab==0 and u.current()==0
u.key('y');assert not u.fav and u.items()==u.order
u.key('l');assert u.mode=='keys'
for k in 'XY15':u.cursor=u.keys.index(k);u.key('a')
u.key('b');assert u.current()==329
for q in ['星野','xingye','xyth','xy15']:
 u.query=q;assert u.current()==329
u.key('b');u.key('r')
for button in ('l2','r2'):
 for _ in range(17):
  u.key(button);assert u.items() and u.matches(u.active(u.current()))
 u.key('b');assert not u.platform_filter and not u.genre_filter
u.tab=1;u.key('select')
for k in ['right','a','right','a','r2','right','a','right','a']:u.key(k)
assert len(u.platform_filter)==len(u.genre_filter)==2
u.draw().save('multi.png');u.key('b')
assert u.items() and all(u.matches(u.active(i)) for i in u.items())
u.key('b');assert len(u.items())==398
u.pos=u.items().index(100);u.key('x');u.key('right');assert u.active(100)['i']==247
u.key('b');u.key('start');u.key('a');u.key('b');u.draw()
for i,g in u.db.items():
 for x in [g]+g['alt']:
  assert len(u.wraptext(x['story']))<=4 and x['story'].count('。')>=3 and x['released']
  assert u.art(x['i'],191) or x!=g
print('PASS: 16 shoulder cases, filters, version, search, favorites, 409 detail records')
