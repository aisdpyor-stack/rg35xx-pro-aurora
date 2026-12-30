import os,sys,json,time,subprocess,functools
from pathlib import Path
import settings, display, render, console, preferences, hardware, session
from mustard_core import lib,number,frontend,controls,configure,navigate,flow,Keyboard,key_boxes,edit,spatial,paragraphs
from jobs import Job
from pipeline import Catalogue,load_sdl
panel_ui=settings.Settings()
ui=sys.modules[__name__]
from PIL import Image,ImageDraw,ImageFont,ImageOps
os.chdir(Path(__file__).resolve().parent)
if not Path('db.json').is_file():raise SystemExit('请先建立自己的游戏目录 db.json。电脑预览请运行 preview.py。')
order,rows=json.loads(Path('db.json').read_text('utf8'))
db={v['i']:v for v in rows}
catalogue=Catalogue(rows)
cover_sink=None
painter=None
state=Path('prefs.json')
prefs=preferences.load(state,db,console.OPTIONS)
fav=prefs['fav']
recent=prefs['recent']
def save():
 preferences.save(state,prefs)
def selected(i):
 g=db[i];return ([g]+g['alt'])[prefs.get('v'+str(i),0)]
cmd=session.command
def check(g):
 return session.plan(g)
if '--check' in sys.argv:
 allg=[x for g in rows for x in [g]+g['alt']]
 for g in allg:check(g)
 print('paths',len(allg),'unique',len(set(g['p'] for g in allg)),'featured',len(order))
 sys.exit()
tabs=['收藏精选','游戏库','最近','搜索']
systems={
 'GBA':'任天堂掌机 GBA','FC':'红白机 FC','SFC':'超级任天堂','NDS':'任天堂双屏','PS':'索尼初代 PS','PSP':'索尼掌机 PSP',
 'GB':'黑白掌机 GB','GBC':'彩色掌机 GBC','N64':'任天堂 64','MD':'世嘉五代','MSX':'家用电脑 MSX',
 'DOS':'经典电脑 DOS','PICO':'像素小品','PORTS':'独立与移植','EASYRPG':'独立与移植',
 'FBNEO':'街机','NEOGEO':'街机','MAME':'街机','VARCADE':'街机'}
platforms=['全部平台','街机']+list(dict.fromkeys(t for t in systems.values() if t!='街机'))
genres=['全部类型']+sorted(set(x['g'] for v in rows for x in [v]+v['alt']))
def shelf():
 return list(dict.fromkeys([*fav,*order]))
def restore_position(last):
 # Keep the on-card tab numbers compatible with older desktops.
 section,index,_,_,text=last
 if section in (0,2):
  source=fav if section==2 else order
  return 0,shelf().index(source[index]) if 0<=index<len(source) else 0,text
 return (1 if section==1 else section-1),index,text
def position(i):
 if tab==0:
  section,index=(2,fav.index(i)) if i in fav else (0,order.index(i))
 else:section,index=(1 if tab==1 else tab+1),pos
 return [section,index,0,0,query]
tab,pos,query=restore_position(prefs.get('last',[2,0,0,0,'']))
platform_filter,genre_filter=[set(x) for x in prefs.get('filters',[[],[]])] if tab==1 else (set(),set())
platform_filter.intersection_update(platforms[1:]);genre_filter.intersection_update(genres[1:])
def matches(x):
 return (not platform_filter or systems[x['k']] in platform_filter) and (not genre_filter or x['g'] in genre_filter)
def reset_filters():
 platform_filter.clear();genre_filter.clear()
def cycle(options,chosen,other):
 chosen_set=chosen.copy()
 idx=next((j for j,v in enumerate(options) if v in chosen_set),0)
 chosen.clear()
 for step in range(1,len(options)+1):
  name=options[(idx+step)%len(options)]
  if name==options[0]:break
  chosen.add(name)
  if not other or items():break
  chosen.clear()
def badge(options,chosen):
 if not chosen:return options[0]
 return next(x for x in options if x in chosen) if len(chosen)==1 else '已选 %d 个%s'%(len(chosen),options[0][2:])
mode='';cursor=0;variant=0;message='';chars=False
keys='ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789'
def keyboard():
 if not chars:return keys
 options=''.join(dict.fromkeys(ch for i in catalogue.search(query) for ch in db[i]['t'] if '一'<=ch<='鿿'))
 return options or '无'
def items():
 if tab==0:return shelf()
 if tab==2:return recent
 if tab==1:
  selected_systems=frozenset(k for k,v in systems.items() if v in platform_filter)
  return list(catalogue.select(selected_systems,frozenset(genre_filter)))
 return list(catalogue.search(query))
def current():
 global pos
 a=items()
 if not a:return None
 pos=lib.wrap(pos,len(a));return a[pos]
def active(i):
 g=db[i]
 if tab==1 and not matches(selected(i)):
  return next(x for x in [g]+g['alt'] if matches(x))
 return selected(i)
fg='#f3fbff';muted='#a2bacb';bg='#0b1725'
base=Image.new('RGB',(640,480))
def palette():
 global mint,panel
 _,mint,panel,top,bottom=console.THEMES[prefs.get('theme',0)]
 paint=ImageDraw.Draw(base)
 for y in range(480):
  paint.line((0,y,640,y),tuple(b+int((a-b)*(1-y/480)) for a,b in zip(top,bottom)))
palette()
@functools.lru_cache(30)
def font(n):return ImageFont.truetype('/mnt/vendor/bin/default.ttf' if os.name!='nt' else 'C:/Windows/Fonts/msyhbd.ttc',n)
@functools.lru_cache(500)
def glyph(t,n,c):
 # Pillow's FreeType mask already contains the ink bounds. Keep a pixel
 # for the outline on the large Chinese titles without a second layout.
 if n>=29 and os.name!='nt':
  f=font(n);b=f.getbbox(t);im=Image.new('RGBA',(b[2]-b[0]+2,b[3]-b[1]+2))
  ImageDraw.Draw(im).text((1-b[0],1-b[1]),t,font=f,fill=c,stroke_width=1)
  return im
 mask=font(n).getmask(t,mode='L')
 w,h=mask.size
 im=Image.new('RGBA',(w+2,h+2))
 if w and h:
  # The stock Pillow build can share the FreeType buffer directly.
  alpha=im._new(mask) if hasattr(im,'_new') else Image.frombytes('L',(w,h),bytes(mask))
  im.paste(c,(1,1,w+1,h+1),alpha)
 return im
def tx(x,y,t,n=20,c=fg,align='l',width=0):
 if painter:return painter.text(x,y,t,n,c,align,width)
 im=glyph(str(t),n,c)
 if width and im.width>width:im=im.resize((width,im.height))
 canvas.paste(im,(int(x-im.width*dict(l=0,m=.5,r=1)[align]),y-im.height//2),im)
def rect(x,y,w,h,c,r=0):
 if painter:return painter.box(x,y,w,h,c,r)
 d.rounded_rectangle((x,y,x+w-1,y+h-1),r,c)
@functools.lru_cache(48)
def art(i,w):
 try:
  path=Path('art/%s.jpg'%i)
  if not 0<path.stat().st_size<=32*1024*1024 or not lib.fits(w,w):return None
  with Image.open(path) as image:
   if not lib.fits(*image.size):return None
   # Let libjpeg decode small covers at reduced resolution. Keep at
   # least 1.5 target pixels for the final bilinear pass.
   if image.format=='JPEG' and w<=105:
    image.draft('RGB',((3*w+1)//2,)*2)
   return ImageOps.contain(image.convert('RGB'),(w,w),Image.Resampling.BILINEAR if hasattr(Image,'Resampling') else 2)
 except (OSError,ValueError,Image.DecompressionBombError):return None
def cover(i,x,y,w,focus=False,base_id=None):
 if base_id is None:base_id=i
 if cover_sink is not None:
  if not message:cover_sink.append((i,x,y,w,focus,base_id))
  return
 im=art(i,w)
 if not im and base_id!=i:i=base_id;im=art(i,w)
 a,b=im.size if im else (w,w)
 if focus:rect(x-a//2-5,y-b//2-5,a+10,b+10,mint,7)
 if im:canvas.paste(im,(x-a//2,y-b//2))
 else:
  rect(x-w//2,y-w//2,w,w,panel,6);tx(x,y,db[i]['t'],20,mint,'m',w-8)
@functools.lru_cache(4096)
def advance(ch,n):
 f=font(n)
 return round(f.getlength(ch)) if hasattr(f,'getlength') else f.getbbox(ch)[2]
@functools.lru_cache(256)
def wrapped(text,width,n,limit,native):
 return paragraphs(text,width,n,(lambda ch,size:lib.advance(size,ord(ch))) if native else advance,limit)
def wraptext(text,width=590,n=21,limit=4):
 return wrapped(text,width,n,limit,painter is not None)
def lines(t,x,y,n,count,width,c=fg):
 for j,line in enumerate(wraptext(t,width,n,count)):
  tx(x,y+j*(n+8),line,n,c,width=width)
def filter_boxes():
 return tuple((24+x,top+y,w,h) for choices,cols,top in ((platforms,4,103),(genres,5,326))
              for x,y,w,h in flow(len(choices),cols,600//cols-8,40,8,7))
search_pad=Keyboard()
def filterbar():
 for x,keyname,options,selectedset in [(24,'L2',platforms,platform_filter),(248,'R2',genres,genre_filter)]:
  rect(x,71,213,34,panel,8);tx(x+10,88,keyname,17,mint);tx(x+44,88,badge(options,selectedset),18,fg,width=161)
 tx(616,88,'SELECT 多选',18,mint,'r')
def read_status(path):
 try:return Path(path).read_text().strip()
 except (OSError,ValueError):return ''
def link(net):
 return '已连接' if net=='up' else '未连接' if net in ('down','dormant','lowerlayerdown') else '未知'
def clock_label(now):
 if now<1735689600:return '--:--'
 try:
  t=time.localtime(now)
  if prefs.get('clock'):return ('上午' if t.tm_hour<12 else '下午')+time.strftime('%I:%M',t).lstrip('0')
  return time.strftime('%H:%M',t)
 except (OverflowError,OSError,ValueError):return '--:--'
def sample():
 power='/sys/class/power_supply/axp2202-battery/'
 capacity=read_status(power+'capacity')
 def amount(name):
  raw=read_status(power+name)
  return int(raw) if raw.isascii() and raw.isdigit() and len(raw)<=16 else -1
 # Only open the optional counter files if capacity is absent or invalid.
 fallback=(-1,-1) if number(capacity,100) is not None else (amount('charge_counter'),amount('charge_full'))
 return (time.time(),read_status('/sys/class/net/wlan0/operstate'),
         number(read_status(power+'openbor_volume'),99),capacity,read_status(power+'status'),fallback)
def snapshot(data):
 stamp,net,vol,pct,charging,fallback=data
 level=lib.gauge(pct.encode(),charging.encode(),*fallback)
 return (clock_label(stamp),net,vol,level if level>=0 else None,charging)
status=snapshot(sample())
headphones=False
@functools.lru_cache(32)
def icon(kind,color):
 im=Image.new('RGBA',(96,96));p=ImageDraw.Draw(im)
 if kind=='bolt':
  points=[(56,5),(21,53),(44,53),(36,90),(78,38),(53,38)]
  p.line(points+[points[0]],bg,12,joint='curve');p.polygon(points,color)
 elif kind=='phones':
  p.arc((14,11,82,79),180,360,fill=color,width=9)
  for x in (14,64):p.rounded_rectangle((x,42,x+18,77),6,fill=color)
 elif kind.startswith('wifi'):
  for r in (24,39):p.arc((48-r,78-r,48+r,78+r),222,318,fill=color,width=9)
  p.arc((-6,24,102,132),222,318,fill=color,width=9)
  p.ellipse((41,71,55,85),color)
  if kind=='wifi-off':p.line((13,14,82,83),fill=bg,width=17);p.line((13,14,82,83),fill=color,width=8)
 else:
  p.polygon([(6,35),(23,35),(45,16),(45,80),(23,61),(6,61)],color)
  if kind=='mute':
   for y in (36,60):p.line((59,y,83,96-y),fill=color,width=8)
  else:
   for r in (23,39):p.arc((47-r,48-r,47+r,48+r),313,407,fill=color,width=8)
 return im.resize((24,24),Image.Resampling.LANCZOS if hasattr(Image,'Resampling') else 1)
tab_boxes=flow(len(tabs),len(tabs),0,28,12,widths=(92,70,46,46))
status_boxes=flow(6,6,0,24,0,widths=(91,31,25,29,56,33))
clock_x,wifi_x,audio_x,volume_x,percent_x,battery_x=(355+r[0] for r in status_boxes)
network_rect=(wifi_x,20,24,24)
def stamp(im,x,y):
 if painter:painter.icon(im,x,y)
 else:canvas.paste(im,(x,y),im)
def header():
 clock,net,vol,pct,state=status
 for j in range(3):rect(22+j*9,22+(j%2)*6,6,22-(j%2)*12,mint,3)
 for j,t in enumerate(tabs):
  left,_,width,_=tab_boxes[j];x=54+left+width//2
  if j==tab:rect(x-11,53,22,3,mint,2)
  tx(x,33,t,21,mint if j==tab else muted,'m')
 rect(350,21,1,24,'#406174')
 tx(clock_x+43,33,clock,17 if len(clock)>5 else 19,fg,'m',86)
 online=net=='up'
 for x,kind,color in [(wifi_x,'wifi' if online else 'wifi-off',mint if online else muted),(audio_x,'mute' if vol==0 else 'phones' if headphones else 'sound',muted if vol==0 else fg)]:
  if (x==wifi_x and link(net)=='未知') or (x==audio_x and vol is None):tx(x+12,33,'?',18,muted,'m')
  else:
   im=icon(kind,color);stamp(im,x,20)
 tx(volume_x,33,str(vol) if vol is not None else '–',17,fg,width=21)
 charging=state=='Charging'
 color=muted if pct is None else mint if charging else '#ff756e' if lib.low(pct,prefs.get('low_battery',15)) else '#ffc362' if pct<=25 else mint
 if prefs.get('percent',True):tx(percent_x+49,33,('%d%%'%pct if pct is not None else '–'),18,color,'r',45)
 rect(battery_x,25,27,16,color,4);rect(battery_x+27,30,3,6,color,1);rect(battery_x+2,27,23,12,bg,2)
 if pct:rect(battery_x+3,28,max(1,round(21*pct/100)),10,color,1)
 if charging:
  im=icon('bolt',fg);stamp(im,battery_x+1,21)
 rect(24,62,592,1,'#345060')
def draw():
 global canvas,d
 if not painter:canvas=base.copy();d=ImageDraw.Draw(canvas)
 else:canvas=d=None
 if message:
  # Render a standalone page so no game title or old cover can show through.
  rect(0,0,640,480,bg)
  if message.startswith('正在启动   '):
   tx(320,196,'正在启动',22,mint,'m')
   rect(291,225,58,3,mint,1)
   title=message.split('   ',1)[1]
   for j,line in enumerate(wraptext(title,556,28,2)):tx(320,265+j*38,line,28,fg,'m',556)
  else:tx(320,240,message,23,mint,'m',572)
  return canvas
 a=items();i=current()
 header()
 foot='L/R 切换    Y 收藏    X 详情    A 启动    START 系统设置'
 if mode=='keys':
  kbd=keyboard();offset=cursor//36*36
  tx(26,95,('选汉字  ' if chars else '拼音或首字母  ')+query,23,mint,width=430)
  tx(610,95,('%d / %d'%(offset//36+1,(len(kbd)+35)//36) if chars else 'SELECT 汉字'),17,fg,'r')
  page=kbd[offset:offset+36]
  boxes=key_boxes(page,587,((len(page)+8)//9)*67-11,7,11)
  for j,k in enumerate(page):
   x,y,w,h=boxes[j];x+=25;y+=137
   rect(x,y,w,h,mint if j==cursor%36 else panel,10);tx(x+w//2,y+h//2,k,26,bg if j==cursor%36 else fg,'m')
  tx(28,417,'匹配 %d 款   '%len(a)+('  /  '.join(db[v]['t'] for v in a[:2])),18,muted,width=580)
  foot='L/R 换栏   '+('L2/R2 翻页   ' if chars else '')+'SELECT 切换   A 输入   X 删除   Y 清空   B 完成'
 elif mode=='filter':
  boxes=filter_boxes()
  for n,(options,chosen,cols,top,title) in enumerate([(platforms,platform_filter,4,103,'平台'),(genres,genre_filter,5,326,'类型')]):
   tx(24,top-21,title,19,mint)
   tx(614,top-21,('可多选   ·   匹配 %d 款'%len(a) if n==0 else '可同时选多个类型'),16,muted,'r')
   for j,t in enumerate(options):
    idx=j+n*len(platforms);x,y,w,h=boxes[idx]
    on=(not chosen and j==0) or t in chosen
    if cursor==idx:rect(x-3,y-3,w+6,h+6,fg,11)
    rect(x,y,w,h,mint if on else panel,8);tx(x+w//2,y+h//2,t,18,bg if on else fg,'m',w-8)
  foot='A 勾选 / 取消    X 清空    L2 平台    R2 类型    B 看结果'
 elif mode=='settings':
  if panel_ui.page=='colors':
   rect(0,0,640,480,('#ffffff','#e00000','#00dd00','#0000ee','#000000')[panel_ui.index_color])
   return canvas
  foot=panel_ui.draw(ui)
 elif mode=='detail' and i is not None:
  g=active(i);versions=[db[i]]+db[i]['alt']
  cover(g['i'],122,187,191,base_id=i)
  tx(243,102,db[i]['t'],29,fg,width=370)
  tx(244,155,g['released'],22,mint,width=367)
  tx(244,201,systems[g['k']]+'   /   '+g['g'],20,fg,width=366)
  tx(244,242,('已收藏   ·   ' if i in fav else '')+g['c'].replace('_libretro.so',''),17,muted,width=362)
  if len(versions)>1:tx(244,278,'左右切换版本    %d / %d'%(versions.index(g)+1,len(versions)),18,mint)
  else:tx(244,278,Path(g['p']).name,16,muted,width=366)
  rect(24,300,592,1,'#345060')
  for j,line in enumerate(wraptext(g['story'])):tx(25,322+j*30,line,21,fg,width=590)
  foot='B 返回      Y 收藏      A 启动'
 elif i is not None and tab==0:
  g=active(i);cover(g['i'],151,207,248,base_id=i)
  tx(304,100,g['k']+'   /   '+g['g']+('   已收藏' if i in fav else ''),19,mint,width=303)
  t=db[i]['t']
  if len(t)>10:lines(t,302,142,25,2,310)
  else:tx(302,159,t,37,fg,width=309)
  lines(g['d'],304,219,21,3,300)
  rect(304,301,149,42,mint,21);tx(378,322,'A  开始游戏',20,bg,'m')
  foot='左右浏览   Y '+('取消收藏' if i in fav else '收藏')+'   X 详情   A 启动   START 设置'
  start=max(0,min(pos-3,len(a)-7))
  for (x,y,w,h),v in zip(flow(7,7,64,64,22),a[start:start+7]):cover(selected(v)['i'],62+x,390+y,w,v==i,v)
 elif not a:
  if tab==1:filterbar()
  tx(320,220,['还没有游戏','没有符合筛选的游戏','启动游戏后会在这里显示','没有匹配结果'][tab],24,mint,'m')
  tx(320,267,'按 SELECT 调整条件，或用 L / R 切换',19,muted,'m')
 else:
  g=active(i)
  if tab==1:filterbar()
  else:
   tx(24,87,'搜索  '+query if tab==3 else tabs[tab],18,mint,width=255)
   tx(616,87,db[i]['t']+'   '+g['k'],19,fg,'r',322)
  start=pos//8*8
  if prefs.get('list') or tab==3:
   cover(g['i'],487,249,240,base_id=i)
   for j,v in enumerate(a[start:start+8]):
    y=126+flow(8,1,317,36,0,3)[j][1]
    if v==i:rect(22,y-17,317,36,mint,6)
    tx(33,y,db[v]['t'],20,bg if v==i else fg,width=296)
   tx(487,404,g['g'],18,mint,'m')
  else:
   for j,v in enumerate(a[start:start+8]):
    x,y,w,h=flow(8,4,105,105,43,52)[j];x+=98;y+=169;idx=active(v)['i'];cover(idx,x,y,105,v==i,v)
    t=db[v]['t'];tx(x,y+76,wraptext(t,138,17,1)[0],17,mint if i==v else fg,'m',138)
  if tab==1:
   foot='';tx(114,457,db[i]['t'],18,fg,width=208)
   tx(616,457,('B 清空    ' if platform_filter or genre_filter else '')+'Y 收藏   X 详情   A 启动   START 设置',17,muted,'r',288)
  else:foot=('SELECT 搜索     ' if tab==3 else '')+'L2/R2 翻页   Y 收藏   X 详情   A 启动   START 设置'
 rect(24,436,592,1,'#345060');
 if not mode:
  tx(24,457,('%02d / %02d'%(pos+1,len(a))) if a else '0',17,mint,width=81)
  if foot:tx(616,457,foot,18,muted,'r',500)
 elif foot:tx(320,457,foot,18,muted,'m',598)
 return canvas
def key(k):
 global message
 try:return apply_key(k)
 except (OSError,subprocess.SubprocessError):
  restored=preferences.load(state,db,console.OPTIONS)
  fav[:]=restored['fav'];recent[:]=restored['recent']
  prefs.clear();prefs.update(restored,fav=fav,recent=recent)
  message='操作失败，请检查存储卡或系统服务'

def apply_key(k):
 global tab,pos,query,mode,cursor,message,chars
 message=''
 if mode=='settings' and panel_ui.writer.busy:return
 if mode=='settings' and k in ('l','r') and panel_ui.page=='main':
  panel_ui.open();mode=''
 if mode=='settings':
  action=panel_ui.key(ui,k)
  if action=='close':mode='';panel_ui.open();return
  return action
 if k in ('l','r'):
  tab=navigate(tab,len(tabs),-1 if k=='l' else 1)
  mode='keys' if tab==3 else ''
  cursor=pos=0;reset_filters();chars=False
  return
 i=current()
 if mode=='keys':
  kbd=keyboard()
  if k in ('b','start'):mode='';chars=False
  elif k=='select':chars=not chars;cursor=0
  elif k=='a':
   ch=kbd[cursor];query=edit(query,ch,18)
   if chars:cursor=0
  elif k=='x':query=edit(query,None,18);cursor=0
  elif k=='y':query='';cursor=0
  elif k in ('l2','r2'):
   page=(cursor//36+(1 if k=='r2' else -1))%((len(kbd)+35)//36)
   cursor=min(len(kbd)-1,page*36+cursor%36)
  else:cursor=search_pad.move(kbd,cursor,k)
  pos=0;return
 if mode=='filter':
  split=len(platforms);offset=0 if cursor<split else split
  options,chosen,cols=(platforms,platform_filter,4) if offset==0 else (genres,genre_filter,5)
  j=cursor-offset
  if k in ('b','select','start'):mode='';return
  if k=='x':reset_filters();pos=0
  elif k=='l2':cursor=0
  elif k=='r2':cursor=split
  elif k=='a':
   if j==0:chosen.clear()
   else:chosen.symmetric_difference_update([options[j]])
   pos=0
  elif k in ('left','right','up','down'):cursor=spatial(filter_boxes(),cursor,k)
  return
 if mode=='detail':
  if k in ('b','x'):mode='';return
  if k in ('left','right') and db[i]['alt']:
   v='v'+str(i);versions=[db[i]]+db[i]['alt']
   prefs[v]=(versions.index(active(i))+(1 if k=='right' else -1))%len(versions)
   if tab==1 and not matches(selected(i)):reset_filters()
   pos=items().index(i);save()
  if k not in ('a','y'):return
 if tab==1 and k in ('l2','r2'):
  if k=='l2':cycle(platforms,platform_filter,genre_filter)
  else:cycle(genres,genre_filter,platform_filter)
  pos=0;return
 if tab==1 and k=='b' and (platform_filter or genre_filter):reset_filters();pos=0;return
 if k=='a' and i is not None:return 'play'
 if k=='y' and i is not None:
  adding=i not in fav
  if adding:
   version=active(i)
   fav.insert(0,i)
   if version!=selected(i):prefs['v'+str(i)]=([db[i]]+db[i]['alt']).index(version)
  else:fav.remove(i)
  save()
  if adding:
   tab=pos=0;mode='';reset_filters()
  elif tab==0:
   a=shelf()
   if i in a:pos=a.index(i)
   else:pos=min(pos,max(0,len(a)-1));mode=''
 elif k=='x' and i is not None:mode='detail'
 elif k=='start':mode='settings';panel_ui.open()
 elif k=='select':
  if tab in (1,3):mode='keys' if tab==3 else 'filter';cursor=0
  else:tab=1;pos=0;mode='filter';cursor=0
 elif k=='b':
  if k=='b' and tab==0:mode='settings';panel_ui.open(True);return
  tab=pos=0;reset_filters()
 else:
  step=1 if tab in (0,3) or prefs.get('list') else 4
  if k in ('up','down'):pos=lib.row(pos,len(items()),step,k=='down')
  else:pos=lib.wrap(pos+dict(left=-1,right=1,l2=-8,r2=8).get(k,0),len(items()))
live_screen=None
def run():
 s=load_sdl()
 try:desktop(s)
 finally:
  if live_screen:live_screen.close()
  s.SDL_Quit()

def desktop(s):
 global message,mode,tab,pos,status,live_screen
 if s.SDL_Init(s.SDL_INIT_VIDEO|s.SDL_INIT_JOYSTICK):raise RuntimeError(s.SDL_GetError())
 win=s.SDL_CreateWindow(b'Aurora',0,0,640,480,s.SDL_WINDOW_SHOWN)
 if not win:raise RuntimeError(s.SDL_GetError())
 ren=s.SDL_CreateRenderer(win,-1,s.SDL_RENDERER_ACCELERATED)
 if not ren:ren=s.SDL_CreateRenderer(win,-1,s.SDL_RENDERER_SOFTWARE)
 live_screen=screen=render.Renderer(ui,s,ren,live=True)
 info=s.SDL_RendererInfo()
 if s.SDL_GetRendererInfo(ren,info)==0:print('renderer',info.name,info.flags,'muX',screen.pipe.gpu,'page',bool(screen.pipe.layer and screen.pipe.layer.enabled),'fonts',bool(screen.pipe.layer and screen.pipe.layer.bound),'IMG',screen.pipe.native_images,flush=True)
 s.SDL_ShowCursor(0)
 joys=[s.SDL_JoystickOpen(j) for j in range(s.SDL_NumJoysticks())]
 s.SDL_JoystickUpdate()
 primary=next((j for j in joys if j and s.SDL_JoystickName(j)==b'ANBERNIC-keys'),None)
 if not primary:sys.exit(42)
 if s.SDL_JoystickGetButton(primary,1):
  # A game often exits on B. Require a deliberate hold for stock fallback.
  s.SDL_Delay(450);s.SDL_JoystickUpdate()
  if s.SDL_JoystickGetButton(primary,1):sys.exit(42)
 primary_id=controls(s,primary)
 print('screen',s.SDL_GetCurrentVideoDriver(),'controllers',[(s.SDL_JoystickName(j),s.SDL_JoystickNumButtons(j),s.SDL_JoystickNumHats(j)) for j in joys if j],flush=True)
 show=screen.show
 show(initial=True)
 if '--demo' in sys.argv:
  time.sleep(1)
  for k in ['r','right','down','select','b','l','l','select','b','b','x','b']:
   key(k);show();time.sleep(2 if k in ('r','select') else .32)
  return
 if session.RUN.exists():
  message='游戏启动或退出异常，按 B 返回'
  session.RUN.unlink(missing_ok=True)
 monitor=display.Display()
 s.SDL_StartTextInput()
 try:loop(s,screen,monitor,primary_id)
 finally:monitor.close()

def play(s,monitor,board):
 global message
 i=current();g=active(i)
 if g.get('disabled'):message='当前条目已停用，按 B 返回';return
 try:check(g)
 except ValueError:message='请检查启动类型和系统键配置';return
 except (OSError,AssertionError):message='启动文件缺失，请返回原厂菜单';return
 before=dict(prefs)
 prefs['last']=position(i);prefs['filters']=[sorted(platform_filter),sorted(genre_filter)]
 try:save()
 except OSError:
  prefs.clear();prefs.update(before);message='无法保存位置，请检查存储卡';return
 console.finish_click()
 if board:board.close()
 monitor.close()
 if live_screen:live_screen.close()
 panel_ui.worker.cancel_scan()
 s.SDL_Quit()
 os.execv(sys.executable,[sys.executable,'-B',str(Path(__file__).resolve().with_name('session.py')),str(i),str(([db[i]]+db[i]['alt']).index(g)),str(prefs.get('low_battery',15))])

def loop(s,screen,monitor,primary):
 sampler=Job()
 board=None
 if os.name=='posix' and Path('/dev/disp').exists():
  board=hardware.Desktop(prefs.get('low_battery',15))
 try:_loop(s,screen,monitor,primary,sampler,board)
 finally:
  if board:board.close()

def _loop(s,screen,monitor,primary,sampler,board):
 menu_tap=False
 pending=None
 dirty=False
 def before(due):
  global message,mode,status,headphones
  nonlocal pending,dirty,menu_tap
  configure(prefs)
  event=monitor.tick(settings.timeout(prefs))
  dirty=False
  if board:
   allow=not (event or monitor.blocked() or pending)
   menu_tap=False
   try:
    for code in board.keys(allow):
     monitor.consume()
     if code==3:menu_tap=True
     elif abs(code)==1:board.delta+=code
     elif abs(code)==2:
      idx=min(len(hardware.LIGHT)-1,max(0,hardware.closest(display.lcd())+code//2))
      hardware.set_light(idx)
      panel_ui.level=idx
      dirty=True
    sample_result,level=board.poll(allow,prefs.get('low_battery',15),event=='wake')
    if isinstance(level,Exception) or isinstance(sample_result,Exception):raise OSError()
    if level is not None:
     status=(*status[:2],level,*status[3:]);dirty=True
    if sample_result:
     jack,error=sample_result
     if jack>=0 and bool(jack)!=headphones:headphones=bool(jack);dirty=True
     if error and allow:message=error;dirty=True
   except OSError:
    if allow:message='系统按键或音频设备不可用';dirty=True
  if event or monitor.blocked():
   if pending:message=''
   if event or screen.motion:screen.stop()
   pending=None
   if event=='shutdown':
    if panel_ui.writer.busy or (panel_ui.worker.action=='connect'):
     message='正在保存或连接，请稍后再试'
    else:
     panel_ui.open();panel_ui.page='shutdown';mode='settings';message=''
   elif event=='error':message='屏幕控制失败，请检查电源键和背光'
   elif event=='hdmi':message='外接显示时保持亮屏'
   elif event=='wake':
    message='';due=True
    if mode=='settings' and panel_ui.page in ('shutdown','ask','confirm','password'):
     panel_ui.open()
   dirty=bool(event)
  desk_changed=panel_ui.poll_desk(ui)
  if desk_changed:screen.invalidate()
  if panel_ui.poll() or desk_changed:
   dirty=dirty or mode=='settings'
  connecting=panel_ui.worker.action=='connect' and monitor.level is None
  lib.connecting(connecting and not prefs.get('still',False))
  if monitor.level is None:
   result=sampler.take()
   if result and not isinstance(result,Exception):
    updated=snapshot(result)
    if updated!=status:
     status=updated;dirty=True
   if due and not sampler.busy:sampler.start(sample)
  lib.dialogue(mode=='settings' and panel_ui.page in ('shutdown','ask','confirm'))
  return int(bool(event or monitor.blocked() or pending)) | (2 if event=='wake' else 0) | (4 if dirty else 0) | (8 if monitor.level is not None else 0)

 def idle(actions,count,neutral):
  nonlocal pending,dirty
  global message,mode,tab,pos,query,cursor
  direction=0
  if monitor.level is not None:return
  if pending:
   if neutral:
    return True
   elif time.monotonic()>pending:
    pending=None;message='请松开按键后重新启动';dirty=True
  if menu_tap and not actions:actions=[('select',False)]
  for k,repeated in actions:
   if repeated and mode=='settings' and panel_ui.page=='main' and k in ('left','right'):continue
   if monitor.consume():break
   if message and k not in ('l','r'):
    message='';dirty=True;break
   if k=='a' and len(actions)>1:break
   if isinstance(k,tuple):
    if mode=='keys' and tab==3:
     query=edit(query,k[1],18);cursor=pos=0;screen.invalidate();dirty=True
    continue
   if k in ('prev','next'):
    if tab==1 and not mode:
     pos+=8 if k=='next' else -8;current();dirty=True
    continue
   if k in ('l','r','left','right'):screen.probe.emit('nav')
   oldtab=tab
   oldpage=(mode,panel_ui.page)
   if k=='y' or mode=='keys' and k in ('a','x') or mode=='detail' and k in ('left','right') or (
       mode=='settings' and panel_ui.page in ('main','ask') and k in ('left','right','a')):
    screen.invalidate()
   action=key(k)
   dirty=True
   direction=(1 if k=='r' else -1) if tab!=oldtab and k in ('l','r') else 0
   if action=='blank':
    lib.cancel_input();screen.stop()
    result=monitor.blank()
    if result=='error':message='无法熄屏，请检查电源键和背光'
    elif result=='hdmi':message='外接显示时保持亮屏'
    break
   if action in ('shutdown','reboot'):
    message='正在安全关机…' if action=='shutdown' else '正在重新启动…'
    screen.show()
    try:
     os.sync()
     subprocess.run(['/usr/bin/systemctl','poweroff' if action=='shutdown' else 'reboot'],check=True,timeout=8)
    except (OSError,subprocess.SubprocessError):message='操作失败，请返回原厂菜单';break
    sys.exit(42)
   if action=='exit':
    prefs.pop('last',None)
    try:save()
    except OSError:pass
    sys.exit(42)
   if action=='play':
    message='正在启动   '+db[current()]['t']
    lib.cancel_input();pending=time.monotonic()+2;break
   if k=='y' or oldpage!=(mode,panel_ui.page) and k not in ('l','r'):
    lib.cancel_input()
    break
  if monitor.level is not None:return
  covers_changed=screen.poll()
  if dirty:screen.show(direction)
  elif covers_changed:screen.paint()
  elif screen.motion or lib.wifi_alpha()!=screen.alpha:
   if lib.repaint() or lib.wifi_alpha()!=screen.alpha:screen.paint()
  elif not count and time.monotonic()>=screen.idle:screen.preload()

 # An accepted launch exits mux_input_task first. On preflight failure
 # re-enter with a fresh timer, neutral fence and no modal ownership.
 while True:
  frontend(s,primary,before,idle)
  if not pending:return
  pending=None
  play(s,monitor,board)
  screen.show()

if __name__=='__main__':
 if '--demo' in sys.argv:prefs={};fav=[];recent=[];save=lambda:None;tab=pos=0;reset_filters()
 run()
