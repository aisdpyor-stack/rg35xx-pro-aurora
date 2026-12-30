"""Run inside test_aurora's isolated directory. No system controls or ROMs."""
import os,sys,time,json,statistics,ctypes,threading
from pathlib import Path
from unittest.mock import patch,Mock

def verify(u):
    from mustard_core import configure,frontend,navigate,lib,number
    import display,console,preferences,quickmenu,session,settings
    from jobs import Job
    from mustard_core import flow,spatial,Keyboard,key_boxes,edit,option
    from PIL import Image,ImageDraw
    for text in ('精选','开始游戏','搜索  ABC',' Wi-Fi 99%','', ' ','中文，𠀀'):
        f=u.font(21)
        l,t,r,b=f.getbbox(text)
        original=Image.new('RGBA',(r-l+2,b-t+2))
        ImageDraw.Draw(original).text((1-l,1-t),text,font=f,fill=u.fg)
        actual=u.glyph(text,21,u.fg)
        for sprite in (original,actual):
            background=Image.new('RGB',original.size,'#112233')
            background.paste(sprite,(0,0),sprite)
            if sprite is original:expected=background.tobytes()
            else:assert sprite.size==original.size and background.tobytes()==expected
    assert len(u.tabs)==4 and u.tabs[0]=='收藏精选'
    old=(u.tab,u.pos,u.mode,u.query,u.message,u.fav[:],u.recent[:],u.prefs.copy())
    try:
        extras=[i for i in u.db if i not in u.order][:32]
        u.fav[:]=extras+[u.order[0]]
        u.tab=u.pos=0
        u.mode=u.query=u.message=''
        assert u.items()==extras+u.order
        assert u.restore_position([2,8,0,0,''])==(0,8,'')
        assert u.restore_position([0,3,0,0,''])==(0,len(extras)+3,'')
        assert u.restore_position([3,0,0,0,''])==(2,0,'')
        assert u.restore_position([4,2,0,0,'词'])==(3,2,'词')
        for j,i in enumerate(u.items()):
            u.pos=j
            assert u.restore_position(u.position(i))==(0,j,'')
            u.cover_sink=[]
            u.draw()
            assert u.cover_sink[0][-1]==i and [r[-1] for r in u.cover_sink if r[4]]==[i]
        u.cover_sink=None
        u.message='正在启动   '+('测试游戏标题'*5)
        with patch.object(u,'cover',side_effect=AssertionError('stale artwork')),patch.object(u,'tx',wraps=u.tx) as draw:
            u.draw()
            assert [call.args[1] for call in draw.call_args_list]==[196,265,303]
        u.message=''
        u.pos=len(extras)
        with patch.object(u,'save'):
            u.key('y')
            assert u.current()==u.order[0] and u.current() not in u.fav
            u.pos=0;u.key('x');u.key('y')
            assert not u.mode and u.current()==extras[1]
            u.recent[:]=[extras[0]]
            u.tab=2;u.pos=0;u.key('x');u.key('y')
            assert not u.mode and u.tab==u.pos==0 and u.current()==extras[0]
            assert u.key('a')=='play'
        u.tab=1;u.pos=u.items().index(u.order[0])
        with patch.object(u,'save',side_effect=OSError()),patch.object(u.preferences,'load',return_value={'fav':u.fav[:],'recent':[]}):
            u.key('y')
            assert u.tab==1 and u.order[0] not in u.fav and u.message
    finally:
        u.tab,u.pos,u.mode,u.query,u.message,u.fav[:],u.recent[:],before=old
        u.prefs.clear();u.prefs.update(before);u.cover_sink=None
    print('PASS: one shelf, legacy positions, live covers, launch isolation and save failure')
    # Only use temporary art in the isolated suite.
    sample=Path('art/900000.jpg')
    assert not sample.exists()
    try:
        Image.new('RGB',(400,279),'#113355').save(sample)
        assert u.art(900000,64).width==64 and u.art(900000,105).width==105
        with Image.open(sample) as src:
            assert src.size==(400,279)
            assert u.art(900000,240).tobytes()==u.ImageOps.contain(
                src.convert('RGB'),(240,240),Image.Resampling.BILINEAR if hasattr(Image,'Resampling') else 2).tobytes()
    finally:sample.unlink(missing_ok=True)
    assert flow(8,4,105,105,43,52)[-1]==(444,157,105,105)
    assert u.network_rect==(446,20,24,24) and u.battery_x+30<640
    assert 54+u.tab_boxes[-1][0]+u.tab_boxes[-1][2]<350
    assert edit('中文','𠀀\r\n一',3)=='中文𠀀' and edit('中文𠀀',None,3)=='中文'
    assert edit('a'*62,'bc',63)=='a'*62+'b'
    assert option(('中文','测试'),99)==(1,'测试')
    pad=Keyboard()
    for n in range(1,37):
        text=u.keys[:n]
        boxes=key_boxes(text,588,202,6,6)
        assert len(boxes)==n and boxes[-1][0]+boxes[-1][2]==588
        for j in range(n):
            for arrow in ('left','right','up','down'):
                assert 0<=pad.move(text,j,arrow)<n
    assert pad.move(u.keys[:11],7,'down')==9 and pad.move(u.keys[:11],9,'up')==7
    assert pad.move(u.keys,8,'right')==0 and pad.move(u.keys,0,'left')==8
    cells=u.filter_boxes()
    assert spatial(cells,15,'down')==20 and spatial(cells,20,'up')==15
    assert spatial(cells,0,'up')==0 and spatial(cells,25,'down')==25
    for i in range(len(cells)):
        for key in ('up','down','left','right'):assert spatial(cells,i,key) in range(len(cells))
    assert u.wraptext('一二三四五六七八九十',85,16,1)[0].endswith('...')
    assert all(len(u.wraptext(g['story']))<=4 for g in u.rows)
    print('PASS: muX widget tree, 2664 OSK moves, mixed rows, fields, labels, settings, status')
    assert not lib.layout_ok(1,1,1)
    assert lib.cooldown()==256 and lib.arm_ms()==350
    assert [number(v,100) for v in ('0','100','101','-1','5.0','x','4\0','９')]==[0,100,None,None,None,None,None,None]
    assert [lib.gauge(str(n).encode(),b'Discharging',-1,-1) for n in (-1,60,61,61,61,61,20)]==[-1,60,60,60,60,61,59]
    assert lib.gauge(b'',b'',-1,100)==-1 and lib.gauge(b'0',b'Full',-1,-1)==0
    assert lib.gauge(b'?',b'',130,100)==-1
    assert lib.gauge(b'',b'Full',2,3)==67 and lib.gauge(b'71',b'Charging',1,4)==69
    assert u.link('')=='未知' and u.link('down')=='未连接'
    assert navigate(0,5,-1)==4 and navigate(0,5,1,6)==3
    assert navigate(1,4,1,15)==1
    assert lib.row(7,10,4,1)==9 and lib.row(9,10,4,1)==1 and lib.row(3,10,4,0)==9
    assert lib.fits(1920,1080) and not lib.fits(1920,1081) and not lib.fits(0,1)
    for count in range(1,410):
        for i in range(count):
            for d in [0,1]:
                assert 0<=lib.row(i,count,4,d)<count
    print('PASS: native gauge, config, focus, disabled items, grid geometry and artwork limits')
    with patch.object(display,'power_device',return_value=None):
        m=display.Display()
        assert m.blank()=='error' and m.level is None
        m.fd=31
        fake=Mock()
        fake.stdout.readline.return_value=b'ready\n'
        fake.poll.return_value=None
        level=[140]
        def lcd(n=None):
            if n is not None:level[0]=n
            return level[0]
        with patch.object(display,'lcd',lcd),patch.object(display.subprocess,'Popen',return_value=fake),              patch.object(display.select,'select',return_value=([1],[],[])),patch.object(display.os,'close'),              patch.object(display.os,'read',side_effect=BlockingIOError):
            with patch.object(display,'external',return_value=True):
                assert m.blank()=='hdmi' and level[0]==140
            for entry in ('manual','auto','settings'):
                m.block=0
                if entry=='manual':
                    m.press(1,1)
                    assert not m.press(2,1.02) and m.press(0,1.09)=='blank'
                elif entry=='auto':
                    m.last-=31
                    assert m.tick(30)=='blank'
                else:
                    panel=settings.Settings()
                    panel.index=4
                    assert panel.key(u,'a')=='blank' and m.blank()=='blank'
                assert level[0]==0
                for _ in range(1000):assert m.consume() and level[0]==0
                if os.name=='nt':
                    lib.inject(-1,0,0)
                    lib.inject(1,116,1)
                    m.armed=time.monotonic()-.01
                    assert not m.tick(30)
                    for event in [(1,304,1),(1,111,1),(3,116,1),(1,116,0),(1,116,2)]:
                        lib.inject(*event)
                        assert not m.tick(30) and level[0]==0
                    lib.inject(1,116,1)
                    assert m.tick(30)=='wake'
                else:m.restore()
                assert level[0]==140 and m.consume()
            m.block=0;m.press(1,3)
            assert m.press(0,5)=='shutdown'
            assert m.blank()=='blank'
            m.ping-=2;fake.poll.return_value=1
            assert m.tick(30)=='error' and level[0]==140 and m.fd is None
            fake.stdout.readline.return_value=b''
            m.fd=31
            assert m.blank()=='error' and level[0]==140 and m.proc is None
            m.close()
    print('PASS: three blank entries, 3000 blocked calls, long confirmation and watchdog failures')

    src=Path('sandbox.json')
    src.write_text(json.dumps(dict(theme=99,light=False,filters=[None],last=[77],fav=[0,0,99999],v0=50)))
    v=preferences.load(src,u.db,console.OPTIONS)
    assert v=={'fav':[0],'recent':[]}
    preferences.save(src,v)
    preferences.save(src,dict(v,theme=2))
    src.write_bytes(b'{')
    assert preferences.load(src,u.db,console.OPTIONS)==v
    panel=settings.Settings()
    panel.group=3;panel.row=0;panel.page='wifi'
    import wireless
    for g in u.rows:
        assert g['i'] in u.catalogue.search(g['s'].lower().split()[0])
    for phrase in ('','星野','CS','云海 列车','PS','a  2','𠀀'):
        expected=[i for i,g in u.db.items() if all(word in (g['s']+' '+''.join(a['s'] for a in g['alt'])).lower()
                  for word in phrase.lower().split())]
        assert list(u.catalogue.search(phrase))==expected
    for k in set(u.systems):
        for genre in u.genres[1:]:
            result=u.catalogue.select(frozenset([k]),frozenset([genre]))
            assert list(result)==[i for i,g in u.db.items() if any(v['k']==k and v['g']==genre for v in [g]+g['alt'])]
    assert lib.spaced(b' open') and lib.spaced(b'open ') and not lib.spaced(b'open')
    assert lib.association(1,2,1,b'0.0.0.0')==0
    assert lib.association(0,2,0,b'192.0.2.1')==0
    assert lib.association(0,2,1,b'192.0.2.1')==1
    assert lib.association(1,4,0,b'')==-1
    assert lib.association(1,1,0,b'')==0
    for _ in range(119):assert lib.association(0,1,0,b'')==0
    assert lib.association(0,1,0,b'')==-1
    worker=wireless.Worker()
    with patch.object(wireless,'Manager') as manager:
        blocked=threading.Event()
        manager.return_value.scan.side_effect=lambda ticket: (blocked.wait(.3) and 'old',[])
        worker.start('scan');old=worker.cancel;worker.cancel_scan()
        worker.results.put((old,'scan','late',[]))
        manager.return_value.scan.side_effect=lambda ticket: ('new',[])
        worker.start('scan')
        blocked.set()
        for _ in range(100):
            result=worker.poll()
            if result:break
            time.sleep(.01)
        assert result==('scan','new',[]) and not worker.busy
    print('PASS: lookup offsets, stable search, per-variant filters, stale scans, IP settlement and timeout')
    panel.nets=[wireless.Network(b'Test','WPA',82,'/test','',False)]
    for k in ['a','select','a','b','b']:panel.key(u,k)
    assert panel.group==3 and panel.page=='main' and not panel.secret
    panel.open()
    before=dict(u.prefs)
    with patch.object(u,'save',side_effect=OSError):
        panel.adjust(u,'theme','right')
        assert u.prefs==before and '失败' in panel.note
    cfg=Path('config')
    cfg.mkdir()
    baseline={}
    for i in range(9):
        path=cfg/('retroarch'+('_'+str(i) if i else '')+'.cfg')
        baseline[path]=b'menu_driver = "ozone"\ninput_player1_btn_l = "1"\nozone_menu_color_theme = "'+str(i).encode()+b'"\n'
        path.write_bytes(baseline[path])
    for fail in ('commit','write','conflict'):
        def commit():
            if fail=='conflict':path.write_bytes(b'newer external content')
            raise OSError()
        count=[0]
        real=quickmenu.replace
        def replace(p,data):
            count[0]+=1
            if count[0]==4 and fail=='write':raise OSError()
            real(p,data)
        with patch.object(quickmenu,'replace',replace):
            try:quickmenu.apply({},cfg,commit)
            except OSError as exc:assert isinstance(exc,quickmenu.RollbackError)==(fail=='conflict')
            else:raise AssertionError(fail)
        if fail=='conflict':
            assert path.read_bytes()==b'newer external content'
            path.write_bytes(baseline[path])
        assert all(p.read_bytes()==b for p,b in baseline.items())
    job=Job()
    hold=threading.Event()
    job.start(hold.wait,1)
    assert job.busy and job.take() is None
    hold.set()
    # Returning from info must not wait for timedatectl or accept an obsolete result.
    panel.open()
    panel.page='info';panel.pending='clockinfo'
    held=threading.Event()
    with patch('desk.info',side_effect=lambda *a:held.wait(1)):
        panel.refresh(u)
        assert panel.info_job.busy and panel.key(u,'b') is None and panel.page=='main'
        held.set()
    print('PASS: invalid preferences, backup, keyboard ownership, async I/O, rollback and concurrent edits')

    preferences.save(src,{'recent':[1]})
    for rc in (7,0):
        assert session.launch([sys.executable,'-c','import sys;sys.exit(%d)'%rc],'.',src,2)==(42 if rc else 0)
        assert json.loads(src.read_text())['recent']==([1] if rc else [2,1])
    assert session.launch(['./missing-executable'],'.',src,3)==42
    assert json.loads(src.read_text())['recent']==[2,1]
    with patch.object(console,'audible',return_value=False),patch.object(console,'_effect') as muted:
        console.click();console.finish_click()
        muted.assert_not_called()
    with patch.object(console,'audible',return_value=True),patch.object(console,'_effect',return_value=True) as effect:
        console.click();console.finish_click()
        effect.assert_called_once()
        assert not console.click.job.busy
    print('PASS: real child exit, failure, missing launcher, history committed on success')
    exercise_sdl(u)

def exercise_sdl(u):
    import sdl2 as s
    from mustard_core import configure,frontend,navigate,lib
    import render
    assert s.SDL_Init(s.SDL_INIT_VIDEO|s.SDL_INIT_JOYSTICK)==0,s.SDL_GetError()
    win=s.SDL_CreateWindow(b'benchmark',0,0,640,480,s.SDL_WINDOW_HIDDEN)
    ren=s.SDL_CreateRenderer(win,-1,s.SDL_RENDERER_SOFTWARE)
    assert ren,s.SDL_GetError()
    u.tab=u.pos=u.cursor=0;u.mode=u.query=u.message='';u.chars=False;u.reset_filters()
    u.prefs.clear();u.panel_ui.open()
    screen=render.Renderer(u,s,ren)
    screen.show(initial=True)
    while screen.pending:screen.preload()
    assert len(screen.cache)==len(u.tabs)
    u.status=('下午12:59','up',99,100,'Charging')
    with patch.object(u,'draw',side_effect=AssertionError('full redraw')):
        screen.show()
    def read_frame():
        buf=ctypes.create_string_buffer(640*480*4)
        assert s.SDL_RenderReadPixels(ren,None,s.SDL_PIXELFORMAT_ABGR8888,buf,2560)==0
        return buf.raw
    assert read_frame()==u.draw().convert('RGBA').tobytes()
    # Bound real glyph extents in the 640px header, including the longest clock.
    original=u.tx
    for stamp in ('23:59','下午12:59','--:--'):
        for vol,pct,net in [(99,100,'up'),(0,0,'down'),(None,None,'')]:
            u.status=(stamp,net,vol,pct,'Charging')
            boxes=[]
            def capture(x,y,t,n=20,c=u.fg,align='l',width=0):
                w=u.glyph(str(t),n,c).width
                w=min(w,width or w)
                start=int(x-w*dict(l=0,m=.5,r=1)[align])
                boxes.append((start,start+w))
                original(x,y,t,n,c,align,width)
            with patch.object(u,'tx',capture):u.header()
            assert all(a[1]<=b[0] for a,b in zip(boxes,boxes[1:])),boxes
            assert boxes[len(u.tabs)][0]>350 and boxes[len(u.tabs)][1]<446
            assert boxes[-2][1]+8<=boxes[-1][0] and boxes[-1][1]<587
    for group,(_,items) in enumerate(u.console.GROUPS):
        u.mode='settings';u.panel_ui.group=group
        for i in range(len(items)):
            u.panel_ui.index=i
            for theme in range(4):
                u.prefs['theme']=theme;u.palette()
                u.draw()
    u.mode='';u.prefs.clear();u.palette()
    def button(i,down=True,which=4):
        e=s.SDL_Event()
        e.type=s.SDL_JOYBUTTONDOWN if down else s.SDL_JOYBUTTONUP
        e.jbutton.which=which;e.jbutton.button=i
        return e
    def push(e):assert s.SDL_PushEvent(ctypes.byref(e))==1
    def measure(pattern,interval,still):
        screen.stop()
        u.prefs['still']=still
        lat=[];frames=[];initial=u.tab
        start=0
        configure({})
        def before(due):
            nonlocal start
            now=time.perf_counter()
            if not start:
                start=now-interval
            elif now-start>=interval and len(lat)<len(pattern):
                start=now
                k=pattern[len(lat)]
                push(button(k));push(button(k,False))
            return 0
        def idle(actions,count,neutral):
            for key,repeat in actions:
                assert not repeat and key in ('l','r')
                u.key(key);screen.show(1 if key=='r' else -1)
                lat.append(1000*(time.perf_counter()-start))
            if not actions and screen.motion and lib.repaint():
                screen.paint();frames.append(time.perf_counter())
            if len(lat)==len(pattern) and time.perf_counter()-start>=interval:return True
            assert time.perf_counter()-began<10
        began=time.perf_counter()
        frontend(s,4,before,idle,True)
        if still:assert not frames
        assert lib.metric(0,0)>=len(pattern)
        print('mux_input_task loop/input/idle p95 (ms)',*[round(lib.metric(stage,2),3) for stage in (0,1,10)])
        assert len(lat)==len(pattern) and u.tab==(initial+sum(1 if k==5 else -1 for k in pattern))%len(u.tabs)
        print('SDL dummy (ms)',interval,still,'n',len(lat),'median/p95/max',
              *(round(x,3) for x in (statistics.median(lat),sorted(lat)[int(.95*(len(lat)-1))],max(lat))),'extra frames',len(frames))
    measure([5,4]*10,.09,False)
    measure([5,5,4,4]*10,.04,False)
    measure([5,4]*10,.04,True)
    assert not lib.running()
    screen.show(-1);time.sleep(.28);screen.paint()
    assert not screen.motion and not lib.running()
    assert lib.low(15,15) and not lib.low(16,15)
    def axis(n,v):
        e=s.SDL_Event();e.type=s.SDL_JOYAXISMOTION;e.jaxis.which=4;e.jaxis.axis=n;e.jaxis.value=v
        return e
    def hat(v):
        e=s.SDL_Event();e.type=s.SDL_JOYHATMOTION;e.jhat.which=4;e.jhat.hat=0;e.jhat.value=v
        return e
    def replay(sequence,prefs={}):
        events=[]
        configure(prefs)
        def before(due):
            i=len(events)
            if i==len(sequence):return -1
            for item in sequence[i]:
                if callable(item):item()
                else:push(item)
            return 0
        def idle(actions,count,neutral):events.append(actions)
        frontend(s,4,before,idle)
        return events
    kbd=s.SDL_Event();kbd.type=s.SDL_KEYDOWN;kbd.key.keysym.sym=s.SDLK_RETURN
    assert replay([[],[button(0,which=5),kbd,button(0),button(0),button(0,False)],
        [lambda:lib.dialogue(1),button(5),button(5,False),button(1),button(1,False)],
        [lambda:lib.dialogue(0),button(6),button(8),button(6,False),button(8,False)]])==[
            [],[('a',False)],[('b',False)],[('select',False)]]
    assert replay([[],[axis(0,30000),hat(2),axis(0,0)],[hat(8)],[hat(0),axis(0,-32000)],
        [axis(0,31000)],[axis(0,30000),axis(0,19000)],[axis(0,0)]])==[
            [],[('right',False)],[('left',False)],[('left',False)],[('right',False)],[],[]]
    assert replay([[],[axis(0,31000),hat(1)],[lambda:time.sleep(.05)]],
        {'repeat_delay':0,'sticknav':0})==[[],[('up',False)],[]]
    held=replay([[],[hat(4)],[lambda:time.sleep(.05)],[lambda:time.sleep(.03)],[hat(0)]],
        {'repeat_delay':32,'accelerate':16})
    assert held[1:4]==[[('down',False)],[('down',True)],[('down',True)]],held
    assert replay([[button(0)],[button(0)],[button(0,False)],[button(0)]])==[[],[],[],[('a',False)]]
    lib.connecting(1)
    time.sleep(.08);screen.paint()
    assert 51<screen.alpha<255 and not lib.running()
    lib.connecting(0);screen.paint()
    assert screen.alpha==255
    removed=s.SDL_Event();removed.type=s.SDL_JOYDEVICEREMOVED;removed.jdevice.which=4
    try:replay([[],[removed]])
    except SystemExit as exc:assert exc.code==42
    else:raise AssertionError()
    print('PASS: native SDL ownership, modal gate, neutral fence, hat/axis alias, repeat, hot unplug')
    exercise_loop(u,s,screen,push,button)
    screen.close()
    u.tab=u.pos=u.cursor=0;u.mode=u.query=u.message='';u.chars=False;u.reset_filters()
    # Exercise the shipped pipeline, including the native callback thread,
    # real atlas geometry, generation cancellation and the SDL2 fallback.
    for fallback in (False,True):
        r=render.Renderer(u,s,ren,live=True)
        try:
            assert r.pipe.gpu==1 and r.pipe.layer.enabled
            if fallback:lib.stop_gpu();r.pipe.gpu=0
            else:
                with patch.object(u,'glyph',side_effect=AssertionError('Pillow text on GPU path')):
                    for m,t in (('',0),('',1),('settings',1),('filter',1),('keys',3),('detail',0)):
                        u.tab=t;u.mode=m;r.show()
                        assert id(r.tex) in r.pipe.layer.targets
                    u.tab=0;u.mode=''
                assert lib.advance(20,ord('精'))>0
            with patch.object(u,'art',side_effect=AssertionError('sync cover I/O')):
                for idx in range(22):
                    u.tab=1;u.pos=idx*8
                    r.show()
                    r.poll()
                u.tab=u.pos=0;r.show()
                for _ in range(300):
                    if r.poll():r.paint()
                    if not any(r.pipe.waiting):break
                    time.sleep(.005)
                assert not any(r.pipe.waiting)
                assert all(r.pipe.raw[i,w] for i,x,y,w,focus,base in r.pipe.active)
                assert fallback or (r.pipe.gpu and r.pipe.commands>=2)
                frame=read_frame()
                actual=frame[(207*640+151)*4:(207*640+151)*4+3]
                assert max(abs(a-b) for a,b in zip(actual,bytes.fromhex('345060')))<=3,(actual,fallback)
                u.message='正在启动   加载画面检查'
                try:
                    r.show()
                    assert not r.pipe.active
                    loading=read_frame()
                    # No old title, footer or cover strip behind the two lines.
                    for y in (85,115,155,320,390,457):
                        row=loading[y*2560:(y+1)*2560]
                        assert row==row[:4]*640,(fallback,y)
                    assert loading!=frame
                finally:
                    u.message=''
                r.show()
                assert r.pipe.active
                r.pipe.active=[(900001,152,201,105,False,u.order[0])]
                r.pipe.schedule()
                for _ in range(200):
                    r.poll()
                    if not any(r.pipe.waiting):break
                    time.sleep(.005)
                assert r.pipe.raw[900001,105] is None and r.pipe.raw[u.order[0],105]
                u.tab=1;u.pos=211;r.show()
        finally:r.close()
    print('PASS: native font, page targets, threaded rapid paging, stale/missing artwork, atlas pixels, fallback and worker teardown')
    s.SDL_Quit()
    print('PASS: real SDL2 software renderer, cache pixels, 136 settings, reversal, still and interrupted animation')

def exercise_loop(u,s,screen,push,button):
    """Real SDL queue, controlled power transitions. Never invoke a game or OS action."""
    import display
    class Done(Exception):pass
    u.tab=3;u.mode='keys';u.query='';u.pos=u.cursor=0
    s.SDL_FlushEvents(s.SDL_FIRSTEVENT,s.SDL_LASTEVENT)
    with patch.object(display,'power_device',return_value=None):
        monitor=display.Display()
    u.status=u.snapshot(u.sample())
    stages=[]
    def flood():
        for i in range(300):
            push(button(i%12));push(button(i%12,False))
        e=s.SDL_Event()
        e.type=s.SDL_TEXTINPUT;e.text.text=b'stale'
        push(e)
        e=s.SDL_Event();e.type=s.SDL_KEYDOWN;e.key.keysym.sym=s.SDLK_RETURN
        push(e)
        e.type=s.SDL_JOYHATMOTION;e.jhat.which=4;e.jhat.hat=0;e.jhat.value=2
        push(e)
        e.type=s.SDL_JOYAXISMOTION;e.jaxis.which=4;e.jaxis.axis=3;e.jaxis.value=32000
        push(e);push(button(0))
    def transitions(delay):
        n=len(stages);stages.append(n)
        if n==1:
            monitor.level=140;flood()
            return 'blank'
        if n==3:
            monitor.level=None;monitor.block=time.monotonic()+.3
            return 'wake'
        if n==5:time.sleep(.27);monitor.block=0
        if n==8:
            push(button(0))
            e=s.SDL_Event();e.type=s.SDL_JOYHATMOTION;e.jhat.which=4;e.jhat.hat=0;e.jhat.value=8
            push(e)
        if n==9:
            assert (u.mode,u.query,u.cursor,u.tab)==('keys','',0,3)
            push(button(0,False))
            e=s.SDL_Event();e.type=s.SDL_JOYHATMOTION;e.jhat.which=4;e.jhat.hat=0;e.jhat.value=0
            push(e)
        if n==10:
            for k in (5,4,5,4,5):push(button(k));push(button(k,False))
        if n==11:
            assert (u.tab,u.mode)==(0,'')
            push(button(0));push(button(0,False))
            monitor.block=time.monotonic()+.3
            return 'shutdown'
        if n==12:
            assert u.panel_ui.page=='shutdown'
            monitor.block=0
        if n==13:push(button(1));push(button(1,False))
        if n==14:
            assert u.mode==''
            raise Done()
    with patch.object(monitor,'tick',side_effect=transitions),patch.object(u,'play') as play,patch.object(u.subprocess,'run') as system,patch.object(u.os,'sync',create=True),patch.object(screen,'show',wraps=screen.show) as show:
        try:u.loop(s,screen,monitor,4)
        except Done:pass
        play.assert_not_called();system.assert_not_called()
        assert show.call_count==4,show.call_count
    print('PASS: live SDL queue, 605 mixed events through wake, five tab edges in one frame, guarded shutdown')

    # The real transition must leave the native task before calling the launcher.
    # A failed preflight must permit fresh navigation and a new modal stack.
    u.tab=u.pos=0;u.mode=u.message=''
    seq=[]
    def transition(delay):
        i=len(seq);seq.append(i)
        if i==1:push(button(0))
        if i==3:
            assert not play.called
            push(button(0,False))
        if i==5:push(button(5));push(button(5,False))
        if i==6:
            assert u.tab==1
            raise Done()
    def launch(*unused):
        # Re-entry fails if the native driver still belongs to the old screen.
        from mustard_core import frontend
        frontend(s,4,lambda due:-1,lambda *args:None)
        u.message='启动文件缺失'
    with patch.object(monitor,'tick',side_effect=transition),patch.object(u,'play',side_effect=launch) as play:
        try:u.loop(s,screen,monitor,4)
        except Done:pass
        play.assert_called_once()
    print('PASS: release before launch, native teardown and restart after failed preflight')
