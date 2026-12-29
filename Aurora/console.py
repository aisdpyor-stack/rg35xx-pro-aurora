"""Handheld settings and verified handoff to the manufacturer settings list."""
import os, sys, time, subprocess, shutil, tempfile, struct, hashlib
from pathlib import Path
import display,quickmenu

THEMES=(('深海','#6bf3cc','#1b3649',(10,45,58),(10,22,36)),
        ('暮紫','#d4b4ff','#373656',(45,37,73),(21,20,39)),
        ('松林','#b5e790','#254439',(24,58,48),(13,30,29)),
        ('琥珀','#ffce82','#4a3434',(64,40,41),(36,21,29)))
from hardware import LIGHT,set_light,audible
RA_KEYS=('ra_size','ra_theme','ra_status','ra_help','ra_sub')
# Short labels and one-line descriptions for the 640 x 480 panel.
GROUPS=(
 ('屏幕声音',(
 ('screen_timeout','自动熄屏','多久不操作就关闭屏幕。'),
 ('light','背光亮度','按住菜单键再按音量键，调整屏幕亮度。'),
 ('click','按键音','选择菜单时播放轻提示音。'),
 ('colors','屏幕检测','切换纯色，检查屏幕上的坏点。'),
 ('blank','立即熄屏','只关闭背光，再按实体电源键唤醒。'),
 ('low_battery','低电量提醒','放电低于或达到阈值时，提示灯亮起。'))),
 ('外观浏览',(
 ('theme','界面配色','更换菜单背景和选中颜色。'),
 ('list','游戏库布局','画廊看封面，列表看完整名称。'),
 ('still','切换动效','切换栏目时，让内容轻轻滑入。'),
 ('clock','时间格式','切换 12 小时或 24 小时显示。'),
 ('percent','电量数字','在电池图标旁显示电量百分比。'),
 ('history','记录最近游戏','关闭后，启动游戏不再添加记录。'))),
 ('游戏菜单',(
 ('ra_size','文字大小','调整游戏内快捷菜单的字号。'),
 ('ra_theme','菜单配色','更换游戏内菜单的底色和焦点颜色。'),
 ('ra_status','右上角显示','只显示一项，避免文字重叠。'),
 ('ra_sub','存档和读档','直接显示操作，或放进即时存档里。'),
 ('ra_help','功能说明','在每个选项下方显示说明。'),
 ('stock6','更多模拟器设置','转到原厂 RetroArch 设置。'))),
 ('网络连接',(
 ('wifi','无线网络','搜索附近的 Wi-Fi，选择并连接。'),
 ('netinfo','连接信息','查看本机地址和无线信号。'),
 ('stock7','蓝牙、热点与串流','转到原厂网络设置，也可以管理 SSH。'),
)),
 ('系统工具',(
 ('about','系统信息','查看型号、固件、电量和剩余空间。'),
 ('clockinfo','日期和时间','查看日期、时区和联网校时状态。'),
 ('stock11','自定义按键','转到原厂按键自定义。'),
 ('stock5','系统语言','更改原厂菜单语言，精选仍用中文。'),
 ('stock8','原厂图标和背景','转到原厂设置，调整图标和背景。'))),
 ('按键控制',(
 ('test','按键检测','按下手柄按键，查看对应名称。'),
 ('sticknav','摇杆导航','十字键始终可用，右摇杆上下可翻页。'),
 ('repeat_delay','开始连按','按住方向键多久后开始连续移动。'),
 ('accelerate','连按间隔','间隔越小移动越快，横向长按会加速。'))),
 ('退出电源',(
 ('stock','返回原厂菜单','本次使用原厂菜单，重开机回到精选。'),
 ('clear','清空最近游戏','只清空最近列表，保留收藏和存档。'),
 ('reboot','重新启动','保存设置后重新开机。'),
 ('shutdown','关机','保存设置并关闭掌机。'))))
OPTIONS={
 'low_battery':(range(101),tuple(str(i)+'%' for i in range(101)),15),
 'sticknav':((0,3,4,5),('关闭','左摇杆','右摇杆','左右摇杆'),5),
 'repeat_delay':(range(0,513,16),('关闭',)+tuple(str(n)+' 毫秒' for n in range(16,513,16)),208),
 'accelerate':(range(0,257,16),('关闭',)+tuple(str(n)+' 毫秒' for n in range(16,257,16)),96),
 'screen_timeout':(display.DELAYS,('永不','30 秒','1 分钟','2 分钟','5 分钟','10 分钟','15 分钟','30 分钟'),300),
 'light':(tuple(range(len(LIGHT))),tuple(str(i)+' 级' for i in range(1,len(LIGHT)+1)),5),
 'theme':(range(len(THEMES)),tuple(t[0] for t in THEMES),0),
 'list':((False,True),('画廊','列表'),False),
 'still':((False,True),('开启','关闭'),False),
 'clock':((False,True),('24 小时','12 小时'),False),
 'ra_size':((0,1,2),('标准','大号','特大'),1),
 'ra_theme':(range(len(quickmenu.THEMES)),tuple(t[0] for t in quickmenu.THEMES),0),
 'ra_status':((0,1,2),('电量','时间','隐藏'),0),
 'ra_sub':((False,True),('直接显示','合并收起'),False),
}
for name in ('click','history','percent','ra_help'):
    OPTIONS[name]=((False,True),('关闭','开启'),name in ('history','percent'))

def run(*args):
    return subprocess.check_output(args,timeout=3,stderr=subprocess.DEVNULL,text=True).strip()

def info(kind,u):
    if kind=='about':
        free=shutil.disk_usage('/mnt/mmc' if Path('/mnt/mmc').exists() else '.').free
        return [('设备','RG35XX PRO'),('固件版本',u.read_status('/mnt/vendor/oem/version.ini') or '未知'),
                ('屏幕','640 × 480'),('电量',str(u.status[3])+'%' if u.status[3] is not None else '未知'),
                ('游戏卡可用','%.1f GB'%(free/2**30)),('游戏库','%d 款'%len(u.rows))]
    if kind=='clockinfo':
        props=dict(line.split('=',1) for line in run('timedatectl','show').splitlines() if '=' in line)
        return [('日期',time.strftime('%Y 年 %m 月 %d 日')),('本地时间',time.strftime('%H:%M:%S')),
                ('时区',props.get('Timezone','未知')),('自动校时','开启' if props.get('NTP')=='yes' else '关闭'),
                ('当前状态','已同步' if props.get('NTPSynchronized')=='yes' else '等待联网')]
    import socket,fcntl
    result=[('无线连接',u.link(u.status[1]))]
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        try:
            addr=fcntl.ioctl(sock,0x8915,struct.pack('256s',b'wlan0'))
            result.append(('本机 IP',socket.inet_ntoa(addr[20:24])))
        except OSError:pass
    for line in u.read_status('/proc/net/wireless').splitlines():
        if 'wlan0:' in line:result.append(('信号强度',line.split()[3].rstrip('.')+' dBm'))
    result.append(('网络接口','wlan0'))
    return result

def _effect():
    if not audible():return False
    import wave,array
    with wave.open('/mnt/vendor/res1/sound/1.wav','rb') as w:
        if w.getsampwidth()!=2:return False
        samples=array.array('h',w.readframes(w.getframerate()//12))
        data=array.array('h',(v//10 for v in samples)).tobytes()
        if not audible():return False
        # playback_hp leaves the speaker gate alone when the jack is plugged.
        command=['aplay','-q','-D','playback_hp','-t','raw','-f','S16_LE','-c',str(w.getnchannels()),'-r',str(w.getframerate())]
    return subprocess.run(command,input=data,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=.6).returncode==0

def click():
    if not audible():return
    from jobs import Job
    if not hasattr(click,'job'):click.job=Job()
    click.job.take()
    if not click.job.busy:click.job.start(_effect,writing=True)

def finish_click():
    if hasattr(click,'job') and click.job.busy:click.job.join()

def native(pid,row):
    # Never confirm an operation inside the stock list. Stop on a different theme,
    # unexpected frame, or physical input. The original dmenu remains in charge.
    from PIL import Image
    import select
    if row not in (4,5,6,7,8,11):return
    if Path('/sys/class/input/event1/device/name').read_text().strip()!='ANBERNIC-keys':return
    with tempfile.TemporaryDirectory(dir='/tmp') as work,open('/dev/input/event1','r+b',buffering=0) as pad:
        def valid():
            return os.readlink('/proc/%d/exe'%pid)=='/mnt/vendor/bin/dmenu.bin'
        def screen(box):
            if not valid():return ''
            shot=Path(work)/'screen.bmp'
            shot.unlink(missing_ok=True)
            Path('/sys/class/disp/disp/attr/capture_dump').write_text(str(shot)+'\n')
            time.sleep(.24)
            if not shot.exists():return ''
            return hashlib.sha256(Image.open(shot).convert('RGB').crop(box).tobytes()).hexdigest()[:20]
        def send(kind,code,v):
            if not valid() or select.select([pad],[],[],0)[0]:raise OSError('input changed')
            for value in (v,0):
                pad.write(display.EVENT.pack(0,0,kind,code,value)+display.EVENT.pack(0,0,0,0,0))
                time.sleep(.09)
            time.sleep(.15)
            while select.select([pad],[],[],0)[0]:
                for _,_,t,c,val in display.EVENT.iter_unpack(os.read(pad.fileno(),24*32)):
                    if t and (t,c)!=(kind,code):raise OSError('interrupted')
        body=(0,38,640,438)
        for _ in range(22):
            time.sleep(.3)
            if screen(body)=='1425e60c58168798b53c':break
        else:return
        send(3,16,-1)
        if screen(body)!='ea883749af25c564be2f':return
        send(1,304,1)
        time.sleep(.4)
        if screen((0,38,310,435))!='a8c61b2dc9a1cc8dcbde':return
        for _ in range(row):send(3,17,1)

if __name__=='__main__':
    try:native(int(sys.argv[1]),int(sys.argv[2]))
    except OSError:pass
