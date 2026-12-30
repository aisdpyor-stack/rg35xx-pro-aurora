"""Host contract tests and optional ARM64 tests with a synthetic, private event pipe."""
import os, sys, unittest, tempfile, ctypes, struct, json
from pathlib import Path
from unittest.mock import patch, Mock
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root/'Aurora'))
import session as s, hardware as h

class Entry(unittest.TestCase):
    def test_dispatch(self):
        for k,core,target in [('NDS','drastic',s.NDS),('PSP','PPSSPPSDL',s.PSP),
                              ('GBA','mgba_libretro.so',s.RA),('PORTS','ports','/mnt/mmc/Roms/a b.sh')]:
            cmd=s.command(dict(k=k,p='Roms/a b.sh',c=core))
            self.assertIn(target,cmd)
            self.assertEqual(cmd[-1],'/mnt/mmc/Roms/a b.sh')
        for bad in ('/a','Roms/../private','Roms/a\nb'):
            with self.assertRaises(ValueError): s.command(dict(k='PORTS',c='ports',p=bad))
    def test_owner(self):
        ra='HOME=$RA_WORK/ $RA_WORK/retroarch -c $RA_CFG -v -L $RA_CORE/demo.so "$progdir/a"'
        pm='source "$controlfolder/control.txt"'
        self.assertEqual(s.port_owner(ra),'retro')
        for text in (pm,'exec /usr/bin/python3 -IB /path/play.py sample'):
            self.assertEqual(s.port_owner(text),'port')
        for text in ('# '+pm,'./unknown',pm+'\n'+ra):
            with self.assertRaises(ValueError):s.port_owner(text)
        with self.assertRaises(ValueError):s.port_owner(ra,'port')
        self.assertEqual(s.port_owner('./unknown','port'),'port')
    def test_foreign(self):
        with patch.object(s,'helpers',return_value=[(100,s.HELPERS['port'])]), \
             patch.object(s,'identity',return_value='1'),patch.object(s,'ready',return_value=True), \
             patch.object(s.subprocess,'Popen') as spawn:
            for name in ('retro','nds','psp'):
                with self.assertRaises(RuntimeError):s.Controller(name).start()
            ctrl=s.Controller('port')
            ctrl.start();ctrl.watch()
            spawn.assert_not_called()
            self.assertIsNone(ctrl.child)
    def test_dead_controller(self):
        ctrl=s.Controller('port')
        with patch.object(s,'helpers',return_value=[]),patch.object(s,'identity',return_value='77'), \
             patch.object(s,'ready',return_value=True),patch.object(s.subprocess,'Popen') as spawn:
            spawn.return_value.pid=110
            spawn.return_value.poll.return_value=None
            ctrl.start()
            self.assertEqual(spawn.call_count,1)
            with patch.object(s,'identity',side_effect=['78','79','79','79']):
                ctrl.watch()
            self.assertEqual(spawn.call_count,2)
            self.assertEqual(ctrl.birth,'79')
    def test_alsa_profile(self):
        def hook(name):
            return '{ name "'+name+'" preserve true lock true value 1 }'
        vendor='pcm.!default { '+hook('LINEOUT Switch')+hook('SPK Switch')+hook('digital volume')+' }'
        vendor+='pcm.playback_hp { '+hook('LINEOUT Switch')+' } pcm.playback_hdmi { type hw }'
        actual=s.session_audio(vendor.encode())
        self.assertNotIn(b'Switch',actual)
        self.assertIn(b'digital volume',actual)
        self.assertIn(b'pcm.playback_hdmi',actual)
        with self.assertRaises(ValueError):s.session_audio(b'unrecognised')
        with patch.object(s.os.path,'samefile',return_value=True),patch.object(s.subprocess,'run') as mount:
            with self.assertRaises(RuntimeError):s.bind_audio()
            mount.assert_not_called()
    def test_scope(self):
        with patch.object(s,'identity',return_value='1'):
            args=s.service('port','/',15,['/bin/bash','/a b/test.sh'])
            self.assertIn('--property=KillMode=control-group',args)
            self.assertIn('--property=PrivateMounts=yes',args)
            self.assertEqual(args[-1],'/a b/test.sh')
            self.assertNotIn('-c',args)
    def test_variant_gate(self):
        with tempfile.TemporaryDirectory() as d,patch.object(s,'HERE',Path(d)),patch.object(s,'plan',side_effect=lambda g:g['i']):
            (Path(d)/'db.json').write_text('[[],[{"i":1,"alt":[{"i":8},{"i":7,"disabled":true}]}]]')
            self.assertEqual(s.selected(1,1),8)
            for idx in (-1,2,3):
                with self.assertRaises(ValueError): s.selected(1,idx)
            with self.assertRaises(ValueError): s.selected(999,0)
            self.assertEqual(s.main(['--foreground','1','1','port','15','bash']),42)

    def test_launcher_profiles(self):
        import hashlib
        for name in s.FIRMWARE:
            with self.assertRaises(ValueError): s.patch_script(name,b'changed')
        with self.assertRaises(ValueError): s.patch_script('/port',b'kill -9 $(pidof gptokeyb)')
        with tempfile.TemporaryDirectory() as d:
            for key,text in [(s.RA,'    eval ${RUNTHIS}\npkill -f evtest\npkill -f mpv\nsync\nexit 0'),
                             (s.NDS,'run_nds() {\n\tstop_nds\n\t./drastic  "$1"\n\tsync\n}\nrun_nds'),
                             ('port','false | true\nkill -9 $(pidof gptokeyb)\ntrue')]:
                raw=text.encode()
                digest=hashlib.sha256(raw).hexdigest()
                with patch.dict(s.FIRMWARE,{key:digest} if key!='port' else {}),patch.dict(
                    s.PORT_PROFILES,{digest:('false |',1)}):
                    out=s.patch_script(key,raw)
                self.assertNotIn(b'pkill',out)
                self.assertNotIn(b'pidof',out)
                if os.name=='posix':
                    cmd='sync(){ :; }; RUNTHIS=false; '+out.decode().replace('./drastic','false')
                    self.assertEqual(s.subprocess.run(['/bin/bash','-c',cmd],cwd=d).returncode,1)

    def test_volume_rollback(self):
        with patch.object(h,'read',return_value='5'),patch.object(h,'mixer') as mixer, \
             patch.object(Path,'write_text',side_effect=OSError):
            with self.assertRaises(OSError):h.set_volume(-1)
            self.assertEqual([c.args[-1] for c in mixer.call_args_list],['19','21'])
    def test_jack(self):
        b=h.Board.__new__(h.Board)
        b.jack=-1
        b.route_key=None
        with patch('display.external',return_value=False),patch.object(h,'read',return_value='4'),patch.object(h,'switch') as sw:
            for value in (1,1):b.route(value)
            with self.assertRaises(OSError): b.route(-1)
            self.assertIsNone(b.route_key)
            for value in (0,0):b.route(value)
            self.assertEqual([x.args for x in sw.call_args_list],[('SPK',False),('LINEOUT',True),('SPK',False),('LINEOUT',True),('SPK',True)])
    def test_muted(self):
        import console
        b=h.Board.__new__(h.Board)
        b.route_key=None
        with patch('display.external',return_value=False),patch.object(h,'read',return_value='0'),patch.object(h,'switch') as sw:
            for value in (0,1,0,-1,0): b.route(value)
            self.assertTrue(sw.called)
            self.assertFalse(any(c.args[1] for c in sw.call_args_list))
            with patch.object(console.subprocess,'run') as player:
                console.click()
                self.assertFalse(console._effect())
                player.assert_not_called()
    def test_key_fallback(self):
        b=h.GameKeys.__new__(h.GameKeys)
        b.pending_keys={}
        b.settle=.14
        values={'openbor_volume':'1','brightness':'5'}
        with patch.object(h,'read',side_effect=values.get),patch.object(h,'set_volume') as vol,patch.object(h,'set_light') as light:
            b.reset_levels()
            b.keys=Mock(side_effect=[[1],[],[-1],[],[2],[]])
            with patch.object(h.time,'monotonic',side_effect=[0,.2,.5,.7,1.,1.2]):
                b.dispatch()
                values['openbor_volume']='2'
                b.dispatch()
                vol.assert_not_called()
                b.dispatch()
                def apply(delta,playing,target):values['openbor_volume']=str(target)
                vol.side_effect=apply
                b.dispatch()
                vol.assert_called_once_with(-1,playing=True,target=1)
                vol.side_effect=None
                values['openbor_volume']='2'
                b.dispatch()
                values['openbor_volume']='1'
                b.dispatch()
                self.assertEqual(vol.call_count,2)
                light.assert_called_once_with(6)

    def test_playback_probe(self):
        from probe_session import check
        quiet=('closed','0',0,'off','off')
        check([quiet]*5)
        for bad in [('RUNNING','0',0,'off','off'),('closed','0',0,'off','on'),
                    ('closed','0',0,'on','off'),('closed','0',5,'off','off')]:
            with self.assertRaises(ValueError): check([quiet,bad])

    def test_game_volume_transactions(self):
        # Use real file I/O and the actual game dispatcher. Never use /sys or ALSA.
        with tempfile.TemporaryDirectory() as tmp,patch.object(h,'POWER',Path(tmp)),patch('display.external',return_value=False),patch.object(h,'mixer',side_effect=lambda op,name,*args:'Mono: '+(args[0] if args else '0')+' '),patch.object(h,'switch') as sw,patch.object(h.time,'monotonic',return_value=0) as tick:
            b=h.GameKeys.__new__(h.GameKeys)
            b.gate=Path(tmp)/'allow'
            b.muted=b.playing=True
            b.settle=.14
            b.pending_keys={}
            b.route_key=None
            b.lib=Mock()
            b.led=b.pending=b.fd=None
            b.audio=b.sampler=Mock(busy=False)
            vol=Path(tmp)/'openbor_volume'
            vol.write_text('0')
            (Path(tmp)/'brightness').write_text('3')
            b.reset_levels()
            b.route(0)
            def press(t,*events):
                tick.return_value=t
                b.keys=lambda allow:list(events)
                b.dispatch()
            press(0,1)
            press(.16)
            self.assertEqual(vol.read_text(),'1')
            tick.return_value=1.2
            b.route(0)
            self.assertEqual(vol.read_text(),'1','a late poll cancelled the physical volume key')
            self.assertTrue(b.gate.exists())
            press(2,1,1,1,-1)
            press(2.2)
            b.route(0)
            self.assertEqual(vol.read_text(),'3')
            press(3,-1,-1,-1)
            vol.write_text('0')
            press(3.2)
            b.route(0)
            self.assertFalse(b.gate.exists())
            sw.reset_mock()
            press(4,1,-1)
            vol.write_text('1')
            b.route(0)
            press(4.3)
            b.route(0)
            self.assertEqual(vol.read_text(),'0')
            self.assertFalse(any(c.args[1] for c in sw.call_args_list))
            press(5,1)
            vol.write_text('1')
            press(6)
            b.route(0)
            self.assertEqual(vol.read_text(),'1')
            self.assertTrue(b.gate.exists())
            sw.reset_mock()
            b.close()
            self.assertEqual(vol.read_text(),'1')
            self.assertFalse(b.gate.exists())
            self.assertFalse(sw.called)

    def test_game_mute_latch(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(h,'POWER',Path(tmp)),patch('display.external',return_value=False),patch.object(h,'mixer',side_effect=lambda op,name,*args:'Mono: '+(args[0] if args else '0')+' '),patch.object(h,'switch') as sw:
            b=h.GameKeys.__new__(h.GameKeys)
            b.gate=Path(tmp)/'allow'
            b.muted=b.playing=True
            b.pending_keys={}
            b.last={1:'0'}
            b.route_key=None
            vol=Path(tmp)/'openbor_volume'
            for jack in [0,1,-1,0]:
                vol.write_text('1')
                b.route(jack)
                self.assertEqual(vol.read_text(),'0')
                self.assertFalse(b.gate.exists())
            self.assertFalse(any(c.args[1] for c in sw.call_args_list))
            b.pending_keys[1]='0',1,0
            vol.write_text('1')
            b.commit_volume()
            b.pending_keys.clear()
            b.route(0)
            self.assertTrue(b.gate.exists())
            vol.write_text('0')
            b.route(0)
            self.assertFalse(b.gate.exists())
            self.assertTrue(b.muted)

    def test_silent_playback_clock(self):
        for jack in (-1,0,1):
            with patch.object(h,'switch') as sw,patch.object(h,'mixer',side_effect=['Mono: 21 ','Mono: 0 ']) as m:
                h.route_outputs(0,jack,True)
                self.assertEqual([c.args for c in sw.call_args_list],[('SPK',False),('LINEOUT',False)])
                self.assertEqual(m.call_args.args,('sset','lineout volume','0'))
        with patch.object(h,'switch') as sw,patch.object(h,'mixer',return_value='Mono: 21 '):
            with self.assertRaises(OSError): h.route_outputs(0,0,True)
            self.assertFalse(any(c.args[1] for c in sw.call_args_list))

    def test_no_repeated_gain_writes(self):
        with patch.object(h,'mixer',return_value='Mono: 21 [68%]') as mix:
            h.ensure_gain(5)
            mix.assert_called_once_with('sget','lineout volume')
        with patch.object(h,'mixer',return_value='Mono: 21 [68%]'):
            with self.assertRaises(OSError):h.ensure_gain(1)

    def test_no_repeated_switch_writes(self):
        with patch.object(h,'mixer',return_value='  : values=off') as mixer:
            h.switch('SPK',False)
            mixer.assert_called_once_with('cget','name=SPK Switch')
    def test_no_history_on_fault(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp)/'prefs.json'
            state.write_text('{"recent":[5]}')
            self.assertEqual(s.launch([sys.executable,'-c','raise SystemExit(9)'],tmp,state,7),42)
            self.assertEqual(json.loads(state.read_text())['recent'],[5])

@unittest.skipUnless(os.name=='posix' and os.uname().machine=='aarch64','requires ARM64 build')
class Native(unittest.TestCase):
    def test_stock_config(self):
        if not s.ASOUND.exists() or not Path('/mnt/vendor/oem/board.ini').exists():
            self.skipTest('requires stock firmware')
        raw=s.ASOUND.read_bytes()
        import hashlib
        self.assertEqual(hashlib.sha256(raw).hexdigest(),s.STOCK_ALSA)
        local=s.session_audio(raw)
        self.assertEqual(hashlib.sha256(local).hexdigest(),
                         '2a7d8f240506257dc26f5bf5972309b3e0c725ee666c748480bef7a69e153a80')
        self.assertEqual(s.ASOUND.read_bytes(),raw)
    def test_existing_save_link(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            dst=root/'Existing saves'
            target=root/'Game data'
            dst.mkdir()
            (dst/'save').write_text('keep')
            def link(name):
                return s.subprocess.run(['/bin/bash','-c',s.SAVE_LINK+'\naurora_save_link "$1" "$2"',
                                         'probe',str(name),str(target)]).returncode
            self.assertNotEqual(link(dst),0)
            self.assertEqual((dst/'save').read_text(),'keep')
            self.assertEqual(link(root/'new'),0)
            self.assertEqual(link(root/'new'),0)
            (root/'other').symlink_to(dst)
            self.assertNotEqual(link(root/'other'),0)
            self.assertEqual((root/'other').resolve(),dst)

    def test_installed_launchers(self):
        if not (s.HERE/'db.json').is_file() or not Path(s.RA).is_file():
            self.skipTest('requires installed catalogue and stock launchers')
        paths=set(s.FIRMWARE)
        for root in json.loads((s.HERE/'db.json').read_text('utf8'))[1]:
            for i,g in enumerate([root]+root['alt']):
                if g.get('disabled'): continue
                owner,cwd,cmd=s.plan(g)
                self.assertEqual(s.selected(root['i'],i),(owner,cwd,cmd))
                if cmd[0]=='/bin/bash': paths.add(cmd[1])
        for path in paths:
            raw=Path(path).read_bytes()
            adapted=s.patch_script(path,raw)
            self.assertEqual(s.subprocess.run(['/bin/bash','-n'],input=adapted).returncode,0)
            self.assertEqual(Path(path).read_bytes(),raw)
            if path in s.FIRMWARE: self.assertIn(b'aurora_rc',adapted)

    def test_battery_and_led(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(h,'POWER',Path(tmp)):
            b=h.Board(15)
            for value,status,expected in [(15,'Discharging','1'),(10,'Discharging','1'),(0,'Unknown','1'),
                                          (12,'Charging','0'),(5,'Discharging','1'),(95,'Full','0')]:
                (h.POWER/'capacity').write_text(str(value))
                (h.POWER/'status').write_text(status)
                b.battery()
                self.assertEqual(h.read('lowpwr_led'),expected)
            b.close()
    def test_resume_and_stale_led(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(h,'POWER',Path(tmp)):
            b=h.Board(15)
            (h.POWER/'capacity').write_text('55')
            (h.POWER/'status').write_text('Discharging')
            (h.POWER/'lowpwr_led').write_text('1')
            with patch.object(b,'route') as route:
                b.sample(force=True)
                self.assertEqual(h.read('lowpwr_led'),'0')
                (h.POWER/'capacity').write_text('4')
                with patch.object(h,'suspend_time',return_value=b.sleep+20):
                    b.sample()
                self.assertEqual(route.call_count,2)
                self.assertEqual(h.read('lowpwr_led'),'1')
            b.close()

    def test_events(self):
        lib=h.Board(15).lib
        r,w=os.pipe2(os.O_NONBLOCK)
        out=(ctypes.c_int*64)()
        def inject(*events,allow=1):
            os.write(w,b''.join(struct.pack('@llHHi',0,0,*event) for event in events))
            n=lib.rt_keys(r,allow,out)
            return out[:n]
        try:
            lib.rt_reset()
            os.write(w,struct.pack('@llHHi',1,0,1,114,1))
            self.assertEqual(lib.rt_keys(r,1,out),0)
            self.assertEqual(inject((1,114,1),(1,114,2),(1,114,1),(1,114,0)),[-1])
            self.assertEqual(inject((1,312,1),(1,115,1),(1,115,0),(1,312,0)),[2])
            self.assertEqual(inject((1,312,1),(1,312,0)),[3])
            self.assertEqual(inject((1,115,1),(1,115,0),allow=0),[])
            self.assertEqual(inject((0,3,0),(1,114,1),(0,0,0)),[])
            self.assertEqual(inject((1,115,1),(1,115,0),(1,114,1),(1,114,0)),[1,-1])
        finally:os.close(r);os.close(w)

if __name__=='__main__':unittest.main()
