"""Two-column console settings for the handheld's 640x480 display."""
import os, time, subprocess, sys
from pathlib import Path
from jobs import Job
from mustard_core import navigate,flow,option,lib
import preferences
from console import GROUPS,OPTIONS,THEMES,RA_KEYS,info,set_light,quickmenu,click,LIGHT,display

from functools import lru_cache
from PIL import Image,ImageDraw
def icon(u,x,y,j,c):
    u.stamp(symbol(j,c),x-3,y-3)
@lru_cache(64)
def symbol(j,c):
    im=Image.new('RGBA',(32,32))
    x=y=3
    d=ImageDraw.Draw(im)
    def line(*p):d.line([(x+a,y+b) for a,b in p],fill=c,width=2,joint='curve')
    def box(a,b,w,h,r=3):d.rounded_rectangle((x+a,y+b,x+a+w,y+b+h),r,outline=c,width=2)
    if j==0:
        box(0,2,23,16);line((6,22),(17,22));line((11,18),(11,22))
    elif j==1:
        for a in [0,13]:
            for b in [1,14]:box(a,b,9,9,2)
    elif j==2:
        box(0,5,24,15,5);line((4,12),(10,12));line((7,9),(7,15));box(15,13,2,2);box(19,9,2,2)
    elif j==3:
        for r in (8,14):
            d.arc((x+12-r,y+18-r,x+12+r,y+18+r),218,322,c,2)
        d.ellipse((x+10,y+16,x+14,y+20),c)
    elif j==5:
        box(0,4,24,16,3)
        for row in (8,12):
            for col in (4,9,14,19):line((col,row),(col+1,row))
        line((7,16),(17,16))
    elif j==4:
        for a,b in ((5,7),(12,16),(19,10)):
            line((1,a),(23,a));d.ellipse((x+b-3,y+a-3,x+b+3,y+a+3),c)
    else:
        d.arc((x+2,y+2,x+22,y+22),300,240,c,2);line((12,0),(12,11))
    return im

class Desk:
    def open(self,exit_selected=False):
        self.worker.cancel_scan()
        self.page='main'
        self.group=len(GROUPS)-1 if exit_selected else 0
        self.index=0
        self.secret=''
        self.ap=None
        self.note=''
        self.pending=''
        self.fields=[]
        self.pressed=set()
        self.lastkey=''
        self.info_job=Job()
        self.level=5
        if os.name=='posix' and Path('/dev/disp').exists():
            try:
                brightness=display.lcd()
                self.level=min(range(len(LIGHT)),key=lambda j:abs(LIGHT[j]-brightness))
            except OSError:pass

    def choice(self,u,name):
        values,labels,default=OPTIONS[name]
        value=self.level if name=='light' else u.prefs.get(name,default)
        return values.index(value) if value in values else values.index(default)

    def home(self,u):
        tx,rect=u.tx,u.rect
        tx(25,91,'系统设置',24,u.fg)
        tx(615,91,'L2 / R2   切换分类',17,u.mint,'r')
        rect(22,117,175,273,u.panel,13)
        rect(208,117,410,273,u.panel,13)
        for j,(label,_) in enumerate(GROUPS):
            y=136+flow(len(GROUPS),1,165,38,0,1)[j][1];active=j==self.group
            if active:
                rect(27,y-19,165,38,u.bg,9);rect(28,y-10,3,20,u.mint,2)
            color=u.mint if active else u.muted
            icon(u,43,y-12,j,color)
            tx(81,y,label,20,color)
        rows=GROUPS[self.group][1]
        for j,(name,label,_) in enumerate(rows):
            y=144+flow(len(rows),1,398,39,0,5)[j][1]
            on=self.index==j
            if on:rect(214,y-19,398,39,u.mint,9)
            col=u.bg if on else u.fg
            tx(230,y,label,20,col)
            if name in OPTIONS:
                idx=self.choice(u,name)
                idx,value=option(OPTIONS[name][1],idx)
                if name=='light':
                    for n in range(len(LIGHT)):rect(406+n*13,y-5,7,11,col if n<=idx else '#588c91',2)
                if name in ('theme','ra_theme'):
                    colors=([v[1] for v in THEMES] if name=='theme' else ['#cfb0f9','#7cdcff','#37b6cc','#eac776'])
                    rect(496,y-7,15,15,col,7);rect(497,y-6,13,13,colors[idx],6)
                tx(595,y,('‹  '+value+'  ›' if on else value),18,col if on else u.mint,'r',
                   76 if name in ('theme','ra_theme','light') else 160)
            else:
                hint={'wifi':u.link(u.status[1]),'clockinfo':time.strftime('%m 月 %d 日'),
                      'about':'RG35XX PRO','stock':'本次开机'}.get(name,'原厂' if name.startswith('stock') else '')
                tx(595,y,hint+'   ›',18,col if on else u.muted,'r')
        tx(26,414,self.note or rows[self.index][2],18,u.mint if self.note else u.fg,width=590)
        return '上下 选择     左右 调整     A 确认     B 返回     START 完成'

    def extra(self,u):
        tx,rect=u.tx,u.rect
        if self.page=='info':
            tx(25,93,self.heading,25,u.mint)
            for j,(label,value) in enumerate(self.fields):
                if label=='本地时间':value=u.status[0]
                if label=='无线连接':value=u.link(u.status[1])
                if label=='日期':value=time.strftime('%Y 年 %m 月 %d 日')
                if label=='电量':value=str(u.status[3])+'%' if u.status[3] is not None else '未知'
                y=145+j*47;rect(24,y-20,592,41,u.panel,8)
                tx(42,y,label,20,u.muted);tx(595,y,value,20,u.fg,'r',346)
            tx(26,417,self.note,17,u.mint,width=580)
            return 'X 立即校时       Y 原厂调时       B 返回' if self.pending=='clockinfo' else 'A 刷新       B 返回'
        if self.page=='test':
            tx(24,95,'按键检测',24,u.fg);tx(615,95,'按过的按钮会亮起',17,u.muted,'r')
            names='up down left right a b x y l r l2 r2 select start'.split()
            for j,k in enumerate(names):
                x=25+j%4*150;y=132+j//4*62
                on=k in self.pressed
                rect(x,y,140,51,u.mint if on else u.panel,10)
                label={'up':'上','down':'下','left':'左','right':'右'}.get(k,k.upper())
                tx(x+70,y+25,label,20,u.bg if on else u.fg,'m')
            tx(26,406,'已检测  %d / 14'%len(self.pressed),19,u.mint)
            return '方向键和摇杆共用方向提示      连按两次 B 返回'
        if self.page=='ask':
            tx(28,94,'请确认',23,u.mint)
            rect(24,145,592,205,u.panel,14)
            tx(320,209,self.question,26,u.fg,'m',554)
            tx(320,272,self.detail,19,u.muted,'m',556)
            return 'A 确认      B 取消'
        if self.page=='colors':return ''

    def adjust(self,u,name,k):
        values,_,_=OPTIONS[name]
        idx=self.choice(u,name)+( -1 if k=='left' else 1)
        if name!='light':idx=lib.wrap(idx,len(values))
        idx,_=option(OPTIONS[name][1],idx)
        value=values[idx]
        before=dict(u.prefs)
        u.prefs[name]=value
        try:
            if name=='light':set_light(value)
            if name in RA_KEYS:
                candidate=dict(u.prefs)
                u.prefs.clear();u.prefs.update(before)
                def persist():
                    return quickmenu.apply(candidate,commit=lambda:preferences.save(u.state,candidate))
                self.saving=(name,value)
                self.note='正在保存游戏菜单…'
                self.writer.start(persist,writing=True)
                return
            u.save()
            if name=='light':self.level=value
            if name=='theme':u.palette()
            if name=='clock':u.status=(u.clock_label(time.time()),*u.status[1:])
        except OSError:
            u.prefs.clear();u.prefs.update(before)
            try:
                if name=='light':set_light(self.level)
            except OSError:pass
            self.note='保存失败，请检查存储卡或设备。'

    def select(self,u,k):
        if self.page=='test':
            if k=='b' and self.lastkey=='b':self.page='main';return
            self.pressed.add(k);self.lastkey=k;return
        if self.page=='colors':
            if k in ('b','start'):self.page='main'
            else:self.index_color=(self.index_color+(-1 if k=='left' else 1))%5
            return
        if self.page=='ask':
            if k=='b':self.page='main';return
            if k!='a':return
            name=self.pending
            self.page='main'
            if name=='clear':
                items=u.recent[:]
                u.recent.clear()
                try:u.save();self.note='已清空最近游戏。'
                except OSError:u.recent.extend(items);self.note='无法保存。'
            elif name.startswith('stock'):
                row=int(name[5:].rstrip('s'))
                subprocess.Popen([sys.executable,'-B',str(Path(__file__).with_name('console.py')),str(os.getppid()),str(row)],
                    start_new_session=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                return 'exit'
            else:return name
            return
        if self.page=='info':
            if k in ('b','start'):self.page='main';self.note='';return
            if k=='y' and self.pending=='clockinfo':
                self.ask('stock4','打开原厂日期和时间？','手动调时可能影响自动校时。');return
            if k not in ('x','a'):return
            if k=='x' and self.pending=='clockinfo':
                if self.info_job.busy:return
                self.note='正在请求校时…'
                def sync_time():
                    subprocess.run(['timedatectl','set-ntp','yes'],check=True,timeout=3)
                    subprocess.run(['systemctl','restart','systemd-timesyncd'],check=True,timeout=3)
                    return info('clockinfo',u)
                self.info_job.start(sync_time)
                return
            if k=='a':self.note=''
            self.refresh(u);return
        if k in ('b','start'):return 'close'
        self.note=''
        if k in ('l2','r2'):
            self.group=navigate(self.group,len(GROUPS),(-1 if k=='l2' else 1));self.index=0
        elif k in ('up','down'):
            self.index+=-1 if k=='up' else 1
            if self.index<0:
                self.group=navigate(self.group,len(GROUPS),-1);self.index=len(GROUPS[self.group][1])-1
            elif self.index>=len(GROUPS[self.group][1]):
                self.group=navigate(self.group,len(GROUPS),1);self.index=0
        elif k in ('left','right','a'):
            name,label,hint=GROUPS[self.group][1][self.index]
            if name in OPTIONS:self.adjust(u,name,k)
            elif k!='a':return
            elif name=='stock':return 'exit'
            elif name.startswith('stock'):self.ask(name,'打开'+label+'？','本次切回原厂，重启后回到精选。')
            elif name=='wifi':self.scan()
            elif name=='blank':return 'blank'
            elif name=='test':self.page='test';self.pressed.clear();self.lastkey=''
            elif name=='colors':self.page='colors';self.index_color=0
            elif name in ('netinfo','about','clockinfo'):
                self.page='info';self.pending=name;self.heading=label;self.refresh(u)
            elif name in ('clear','shutdown','reboot'):self.ask(name,'确认'+label+'？',hint)
        if u.prefs.get('click'):click()

    def ask(self,name,question,detail):
        self.pending=name;self.page='ask';self.question=question;self.detail=detail

    def refresh(self,u):
        self.info_job=Job()
        self.fields=[('状态','正在读取…')]
        self.info_job.start(info,self.pending,u)

    def poll_desk(self,u):
        if self.writer.busy:
            result=self.writer.take()
            if result is None:return False
            if isinstance(result,quickmenu.RollbackError):self.note='恢复不完整，请检查模拟器配置。'
            elif isinstance(result,Exception):self.note='保存失败，未应用新设置。'
            else:
                name,value=self.saving
                u.prefs[name]=value
                self.note='已保存，下次进入游戏生效。'
            return True
        if self.page=='info' and self.info_job.busy:
            result=self.info_job.take()
            if result is None:return False
            self.note=''
            self.fields=[('状态','暂时无法读取或更新')] if isinstance(result,Exception) else result
            return True
        return False
