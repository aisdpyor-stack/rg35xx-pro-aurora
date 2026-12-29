"""H700 RG35XX PRO only. Run from Aurora with an idle gallery in focus.
Send only navigation and neutral events. Use a new private output directory.
Arguments: current desktop PID and sample name, e.g. newgrid or oldpages-first.
Names control the pattern. old/new label the build and do not install anything.
"""
from pathlib import Path
import os,time,struct,display,json,sys,re
ns=time.monotonic_ns
out=Path(__file__).parent
pid=int(sys.argv[1])
output=sys.argv[2]
name=output.removeprefix('old').removeprefix('new').removesuffix('-first')
if name not in ('grid','pages','still','motion','sustain') or not re.fullmatch('[a-z-]+',output):
 raise ValueError('unknown sample')
if not __debug__ or Path.cwd()!=Path('/mnt/mmc/Aurora') or out==Path.cwd():
 raise RuntimeError('check cwd, private output directory and assertions')
if any((out/(output+ext)).exists() for ext in ('.json','.samples')):
 raise RuntimeError('sample already exists')
if Path('/mnt/vendor/oem/board.ini').read_text().strip()!='RG35xxPRO':
 raise RuntimeError('wrong device')
def safe():
 assert Path('/proc/%d/cwd'%pid).resolve()==Path.cwd()
 assert b'mustard.so' in Path('/proc/%d/maps'%pid).read_bytes()
 assert not Path('/tmp/.next').exists() and display.lcd()>0 and not display.external()
 assert Path('/sys/class/input/event1/device/name').read_text().strip()=='ANBERNIC-keys'
safe()
data=os.open('/sys/class/disp/disp/attr/sys',os.O_RDONLY)
irq=re.compile(rb'irq:(\d+)')
crop=re.compile(rb'crop\[\s*0,\s*(\d+),\s*640,\s*480\]')
records=[]
def sample():
 raw=os.pread(data,4096,0)
 t=ns()
 frame=int(crop.search(raw)[1])
 current=int(irq.search(raw)[1])
 records.append((t,current,frame))
 return t
with open('/dev/input/event1','wb',buffering=0) as pad:
 def send(code,v):
  event=struct.pack('@llHHi',0,0,1,code,v)+struct.pack('@llHHi',0,0,0,0,0)
  t=ns();pad.write(event)
  return t
 def wait(end):
  while sample()<end:time.sleep(.0012)
 results={}
 wait(ns()+100000000)
 for group,pattern,delay in ([('sustain',[308,309]*180,77)] if name=='sustain' else [('warm',[308,309]*12,340),('reversal',[308,309]*16,77)] if name not in ('grid','pages') else [('grid',[1,-1]*10,350)] if name=='grid' else [('pages',[1]*12+[-1]*12,375)]):
  edges=[]
  for code in pattern:
   safe()
   if name in ('grid','pages'):
    def axis(v):
     event=struct.pack('@llHHi',0,0,3,16 if name=='grid' else 17,v)+struct.pack('@llHHi',0,0,0,0,0)
     t=ns();pad.write(event)
     return t
    start=axis(code)
   else:start=send(code,1)
   try:wait(start+32000000)
   finally:
    if name in ('grid','pages'):axis(0)
    else:send(code,0)
   end=start+delay*1000000
   wait(end)
   edges.append([start,end])
  results[group]=edges
  wait(ns()+450000000)
safe()
(out/(output+'.json')).write_text(json.dumps(results))
(out/(output+'.samples')).write_text(json.dumps(records))
print('samples',len(records),'IRQ',records[-1][1]-records[0][1],'flips',sum(a[2]!=b[2] for a,b in zip(records,records[1:])))
