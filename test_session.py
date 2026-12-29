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
            for value in (1,1,-1,0,0):b.route(value)
            self.assertEqual([x.args for x in sw.call_args_list],[('SPK',False),('LINEOUT',True),('LINEOUT',True),('SPK',True)])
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
