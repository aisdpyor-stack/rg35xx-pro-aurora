"""The single Aurora -> game boundary. No shell command strings."""
import os, re, sys, subprocess, json, time, signal
from pathlib import Path, PurePosixPath
import preferences
import hashlib, tempfile, shutil

HERE = Path(__file__).resolve().parent
BIN = Path('/mnt/vendor/bin')
RA = '/mnt/mod/ctrl/RA_launch.sh'
AUTO = '/mnt/mod/ctrl/autocore.sh'
LOCAL_CORE='aurora_fake08_libretro.so'
CORES=Path('/mnt/vendor/deep/retro/cores')
NDS = '/mnt/vendor/ctrl/setNDS.sh'
PSP = '/mnt/vendor/deep/ppsspp/PPSSPPSDL'
UNIT = 'aurora-game.service'
RUN = Path('/run/aurora-game-error')
HELPERS = {'port': BIN/'portsCtrl.dge', 'nds': BIN/'ndsCtrl.dge'}
LIBS = '/usr/lib32:/usr/lib:/mnt/vendor/lib'

def command(game):
    rel = PurePosixPath(game['p'])
    if rel.parts[:1] != ('Roms',) or '..' in rel.parts or any(c in game['p'] for c in '\n\r\0'):
        raise ValueError('invalid game path')
    path = '/mnt/mmc/'+str(rel)
    kind = game['k']
    if kind == 'NDS': return ['/bin/bash', NDS, 'run', path]
    if kind == 'PSP': return [PSP, path]
    if kind == 'PORTS':
        if rel.suffix != '.sh': raise ValueError('expected port script')
        return ['/bin/bash', path]
    if not re.fullmatch(r'[\w.+-]+\.so', game['c']): raise ValueError('invalid core')
    return ['/bin/bash', RA, game['c'], path]

def port_owner(text, explicit=None):
    # The directory name is insufficient. Stock also stores libretro launchers here.
    lines = '\n'.join(l for l in text.splitlines() if not l.lstrip().startswith('#'))
    ra = bool(re.search(r'(?:/retroarch|RA_launch\.sh|^\s*retroarch)\b[^\n]*(?: -L |\.so\b|"\$)', lines, re.M))
    native = bool(re.search(r'(?:source|\.)\s+\S*control\.txt|/play\.py\s|/portsCtrl\.dge\b', lines))
    if explicit is not None:
        if explicit not in ('retro','port') or (ra and explicit == 'port') or (native and explicit == 'retro'):
            raise ValueError('conflicting system key owners')
        return explicit
    if native == ra: raise ValueError('ambiguous port, set system_keys to port or retro')
    return 'retro' if ra else 'port'

def plan(game):
    args = command(game)
    path = Path(args[-1])
    if not path.is_file(): raise FileNotFoundError(path)
    if game['k'] == 'PORTS':
        owner = port_owner(path.read_text('utf8', errors='replace'), game.get('system_keys'))
    else:
        owner = {'PSP':'psp','NDS':'nds'}.get(game['k'],'retro')
    required = [Path(args[0]),HERE/'runtime.so',HERE/'quiet32.so',HERE/'quiet64.so',Path('/usr/bin/systemd-run'),
                Path('/bin/mount'),Path('/usr/bin/amixer'),Path('/usr/bin/pgrep'),
                Path('/mnt/vendor/ctrl/pwr_new.sh'),Path('/mnt/mod/ctrl/pwr_new.sh')]
    if args[0]=='/bin/bash':
        raw=Path(args[1]).read_bytes()
        patch_script(args[1],raw)
        if game['k']=='PORTS':
            if owner=='retro':
                for core in re.findall(rb'([a-zA-Z0-9_+-]+_libretro[.]so)',raw):
                    required.append(Path('/mnt/vendor/deep/retro/cores')/core.decode())
            for adapter in re.findall(rb'(/mnt/mmc/[^ \n]+/play[.]py)\s',raw):
                required.append(Path(os.fsdecode(adapter)))
            if b'control.txt' in raw:
                required.extend([Path('/roms/ports/PortMaster/control.txt'),Path('/roms/ports/PortMaster/gptokeyb')])
    if owner == 'retro':
        required.append(Path('/mnt/vendor/deep/retro/retroarch'))
        if args[1] == RA:
            required.append(Path(RA))
            if game['c']==LOCAL_CORE:
                if game['k']!='PICO': raise ValueError('wrong platform')
                required.extend([HERE/LOCAL_CORE,CORES/'fake08_libretro.so'])
            else: required.append(CORES/game['c'])
            if game['k'] in ('FBNEO','NEOGEO','MAME','HBMAME','VARCADE') or game['k'].startswith('CPS'):
                patch_script(AUTO,Path(AUTO).read_bytes())
    if owner == 'nds': required.extend([Path(NDS),Path('/mnt/vendor/deep/drastic/drastic')])
    if owner in HELPERS: required.append(HELPERS[owner])
    for item in (args[0],HERE/'mususpend','/usr/bin/amixer','/usr/bin/systemd-run','/bin/mount','/usr/bin/pgrep',
                 '/mnt/vendor/ctrl/pwr_new.sh','/mnt/mod/ctrl/pwr_new.sh'):
        if not os.access(item,os.X_OK): raise PermissionError(item)
    for item in required:
        if not item.is_file(): raise FileNotFoundError(item)
    return owner, str(Path(PSP).parent) if owner == 'psp' else '/', args

def identity(pid):
    try:
        fields = Path('/proc/%d/stat'%pid).read_text().rsplit(')',1)[1].split()
        return fields[19] if fields[0] != 'Z' else None
    except (OSError,IndexError): return None

def helpers():
    found = []
    for p in Path('/proc').iterdir():
        if not p.name.isdigit(): continue
        try:
            name = (p/'comm').read_text().strip()
            if name not in ('portsCtrl.dge','ndsCtrl.dge','volumeCtrl.dge'): continue
            if not identity(int(p.name)): continue
            found.append((int(p.name), (p/'exe').readlink()))
        except (OSError,ValueError): continue
    return found

def ready(pid):
    try:
        files = {os.readlink(p) for p in Path('/proc/%d/fd'%pid).iterdir()}
        return {'/dev/input/event0','/dev/input/event1'} <= files
    except OSError: return False

class Controller:
    def __init__(self,owner):
        self.owner = owner
        self.path = HELPERS.get(owner)
        self.child = None
        self.retries = 0
        self.pid = None
        self.birth = None
        self.custom = owner=='nds' and Path('/mnt/mmc/ndsCtrl.dge').exists()
        if self.custom: self.path = Path('/mnt/mmc/ndsCtrl.dge')

    def start(self):
        existing = helpers()
        if existing and (len(existing)!=1 or existing[0][1]!=self.path):
            raise RuntimeError('another key handler is active')
        if not self.path: return
        if existing:
            self.pid = existing[0][0]
        elif self.custom:
            # Preserve setNDS.sh's cheat preparation and custom controller order.
            return
        else:
            self.child = subprocess.Popen([str(self.path)], cwd='/', stdin=subprocess.DEVNULL,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.pid = self.child.pid
        self.birth = identity(self.pid)
        for _ in range(40):
            if self.child and self.child.poll() is not None: break
            if self.birth and identity(self.pid)==self.birth and ready(self.pid): return
            time.sleep(.025)
        raise RuntimeError('system keys not ready')

    def watch(self):
        if not self.path: return
        if self.child: self.child.poll()
        if self.pid and self.birth and identity(self.pid)==self.birth and ready(self.pid): return
        if self.retries>=2: raise RuntimeError('lost key controller')
        self.retries+=1
        self.start()
        if not self.pid or not identity(self.pid): raise RuntimeError('missing custom controller')

# The vendor PCM hooks write AND lock these switches on every open. Volume 0
# alone leaves the amp active. Keep the device, DAC paths, gain and HDMI hooks.
ASOUND = Path('/etc/asound.conf')
STOCK_ALSA = '9c22d6cbd379556874e97be914af8aa7ed74903af4fdbde5487a7fd2703579a3'

def session_audio(raw):
    text=raw.decode('utf8')
    pattern=r'\{\s*name\s+"(LINEOUT|SPK) Switch"\s+preserve\s+true\s+lock\s+true\s+value\s+1\s*\}'
    if re.findall(pattern,text)!=['LINEOUT','SPK','LINEOUT']:
        raise ValueError('unexpected ALSA switch hooks')
    return re.sub(pattern,'',text).encode()

ALSA_DIR=Path('/etc/alsa')
CLOCK_CONFIG=b'''
pcm_type.aurora {
    lib "/etc/alsa/$LIB/aurora.so"
}
pcm.aurora_clock {
    type aurora
    slave.pcm "null"
}
pcm.!default {
    type plug
    slave {
        pcm "aurora_clock"
        format S16_LE
        channels 2
    }
}
pcm.!playback_hp "default"
pcm.aurora_output {
    type plug
    slave.pcm "aurora_card"
}
'''

def clock_audio(raw):
    profile=session_audio(raw)
    if profile.count(b'pcm.!default {')!=1 or profile.count(b'pcm.playback_hp {')!=1:
        raise ValueError('unexpected playback aliases')
    profile=profile.replace(b'pcm.!default {',b'pcm.aurora_card {')
    profile=profile.replace(b'pcm.playback_hp {',b'pcm.aurora_headphone_card {')
    return profile+CLOCK_CONFIG

def bind_audio():
    if os.path.samefile('/proc/self/ns/mnt','/proc/1/ns/mnt'):
        raise RuntimeError('private mounts required')
    raw=ASOUND.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=STOCK_ALSA:
        raise RuntimeError('unverified ALSA profile')
    profile=clock_audio(raw)
    # The chroot launchers re-bind /etc/alsa. Keep the plugins and permission
    # file inside the private copy, without changing the firmware directory.
    with tempfile.TemporaryDirectory(dir='/run') as d:
        copy=Path(d)/'alsa'
        shutil.copytree(ALSA_DIR,copy,symlinks=True)
        if (copy/'aurora.play').exists() or (copy/'lib').exists():
            raise RuntimeError('unexpected ALSA overlay')
        subprocess.run(['/bin/mount','-t','tmpfs','-o','size=2M,mode=755,nodev,nosuid',
                        'tmpfs',str(ALSA_DIR)],check=True,timeout=3)
        shutil.copytree(copy,ALSA_DIR,dirs_exist_ok=True,symlinks=True)
    for arch,bits in [('arm-linux-gnueabihf','32'),('aarch64-linux-gnu','64')]:
        dest=ALSA_DIR/'lib'/arch
        dest.mkdir(parents=True)
        shutil.copyfile(HERE/('quiet'+bits+'.so'),dest/'aurora.so')
    bind_private(ASOUND,profile)

def bind_private(target,local):
    if os.path.samefile('/proc/self/ns/mnt','/proc/1/ns/mnt'):
        raise RuntimeError('private mounts required')
    with tempfile.NamedTemporaryFile(dir='/run') as f:
        f.write(local)
        f.flush()
        os.fchmod(f.fileno(),0o755 if os.access(target,os.X_OK) else 0o644)
        subprocess.run(['/bin/mount','--bind',f.name,str(target)],check=True,timeout=3)
        subprocess.run(['/bin/mount','-o','remount,bind,ro',str(target)],check=True,timeout=3)
        if target.read_bytes()!=local: raise RuntimeError('profile not active')

# Adapt the reviewed firmware in the unit's mount namespace. Never replace a
# file on the card. Keep vendor per-platform config, reader loop and sync.
FIRMWARE = {
    AUTO:'6ecefa92477d0dec8948f23065215b6dccc51ccc969894353cc939f4a551a384',
    RA:'40a4d6d096a724d7d8776325bbff50e9775dcd9064e3059beaa0c3b57b18771d',
    NDS:'3add121412a61c8999310090c09556a8c2295e6336893e2ef15f1cbbd77d9943',
}
PORT_PROFILES = {
    '5f22abc36a828400fe7e25aacdcc826743733273fb680ed4de6db20f2f2b201e':('mono Celeste.exe',2),
    'd244f602378c04508ad38d08cd133e9606be07736797cd84ff2a4d2f10d3494b':('mono StardewValley.exe',3),
    '1400d2d20712d0166c2ab027169f23e80fa42e675ade1f1c718eb0e4e70c8350':('./${RE3} 2>&1',3),
    '68565943535887059a55a1557629e3dee003632fdfd7384f7a01bb9f1e25c75e':('mono --ffast-math',2),
    'd46d9759f213475c8e4b41bcd1f0869005dea74495b6fab6379bbb2fb22d61c1':('/box86/box86 ShovelKnight',2),
}

# Bash in the session only. Refuse migration, deletion or a stale symlink.
SAVE_LINK=r"""
aurora_save_link() {
    local dst="$1" target="$2"
    mkdir -p -- "$target" "$(dirname -- "$dst")" || return 1
    if [[ -L "$dst" ]]; then
        [[ "$dst" -ef "$target" ]]
    elif [[ ! -e "$dst" ]]; then
        ln -sT -- "$target" "$dst"
    else
        return 1
    fi
}
"""
LINKS={
    'StardewValley': '"$HOME/.config/StardewValley" "$gamedir/savedata"',
    'Tribute': '"$XDG_DATA_HOME/Tribute Games/TMNT" "$gamedir/savedata"',
    'Yacht': '"$HOME/.local/share/Yacht Club Games" "$GAMEDIR/Yacht Club Games"',
}

def patch_script(path,raw):
    digest=hashlib.sha256(raw).hexdigest()
    if path in FIRMWARE and digest!=FIRMWARE[path]:
        raise ValueError('unreviewed firmware launcher')
    if path not in FIRMWARE and digest not in PORT_PROFILES:
        if b'$(pidof gptokeyb)' in raw:
            raise ValueError('unscoped controller cleanup')
        return raw
    text=raw.decode()
    if path==RA:
        # The script can invoke the emulator repeatedly after reading a guide.
        # KillMode already owns evtest/mpv. A host-wide pkill can hit other jobs.
        text=text.replace('    eval ${RUNTHIS}', '    eval ${RUNTHIS}\n    aurora_rc=$?')
        text=text.replace('pkill -f evtest\npkill -f mpv',':')
        text=text.replace('sync\nexit 0','sync\nexit "${aurora_rc:-42}"')
    elif path==AUTO:
        text=text.replace('libretro.so" "$2"','libretro.so" "$2"\n    aurora_rc=$?')
        text=text.replace('    exit 0','    exit "${aurora_rc:-42}"')
        text=text.replace('    done\n    user_quit','    done\n    aurora_rc=42\n    user_quit')
        text=text.replace('if check_log; then','if (( aurora_rc != 0 )) || check_log; then')
    elif path==NDS:
        text=text.replace('\n\tstop_nds\n','\n\t:\n')
        text=text.replace('./drastic  "$1"','./drastic  "$1"\n\tlocal aurora_rc=$?')
        text=text.replace('\tsync\n}', '\tsync\n\treturn "$aurora_rc"\n}')
    else:
        # Capture the first command of each reviewed game pipeline before
        # tee, umount, console resets or an implicit successful shell exit.
        needle,branches=PORT_PROFILES[digest]
        lines=[]
        hits=0
        for line in text.splitlines():
            if 'kill -9 $(pidof gptokeyb)' in line: continue
            if 'rm -rf ' in line:
                links=[v for token,v in LINKS.items() if token in line]
                if links:
                    lines.append(SAVE_LINK+'aurora_save_link '+links[0]+' || exit 42')
                    continue
            if 'ln -s' in line and ('savedata' in line or 'Yacht' in line): continue
            lines.append(line)
            if needle in line:
                lines.append('  aurora_rc=${PIPESTATUS[0]}')
                hits+=1
        if hits!=branches: raise ValueError('port branches changed')
        text='\n'.join(lines)+'\nexit "${aurora_rc:-42}"\n'
    if 'aurora_rc=' not in text or 'pkill -f' in text or '$(pidof gptokeyb)' in text:
        raise ValueError('launcher adapter mismatch')
    return text.encode()

def prepare(args):
    if args[0]!='/bin/bash': return
    if args[1]==RA:
        if args[2]==LOCAL_CORE:
            raw=(HERE/LOCAL_CORE).read_bytes()
            if raw[:5]!=b'\x7fELF\x01' or raw[18:20]!=b'\x28\x00':
                raise ValueError('expected 32-bit ARM core')
            args[2]='fake08_libretro.so'
            bind_private(CORES/args[2],raw)
        platform=PurePosixPath(args[-1]).parts[4]
        if platform in ('FBNEO','NEOGEO','MAME','HBMAME','VARCADE') or platform.startswith('CPS'):
            bind_private(Path(AUTO),patch_script(AUTO,Path(AUTO).read_bytes()))
    path=Path(args[1])
    original=path.read_bytes()
    adapted=patch_script(str(path),original)
    if adapted!=original:
        bind_private(path,adapted)

def selected(game_id,variant):
    rows=json.loads((HERE/'db.json').read_text('utf8'))[1]
    root,=[g for g in rows if g['i']==game_id]
    versions=[root]+root['alt']
    if not 0<=variant<len(versions): raise ValueError('unknown version')
    game=versions[variant]
    if game.get('disabled'): raise ValueError('disabled entry')
    return plan(game)

def observed():
    # Only descendants of this service count. No emulator-specific PID matches.
    procs=Path('/sys/fs/cgroup/system.slice')/UNIT/'cgroup.procs'
    for pid in procs.read_text().split():
        try:
            for fd in (Path('/proc')/pid/'fd').iterdir():
                if os.readlink(fd) in ('/dev/mali0','/dev/fb0','/dev/dri/card0'):
                    return True
        except OSError: continue
    return False

def restore_board(limit):
    from hardware import Board,read
    import display
    board=Board(limit)
    try:
        board.sample(force=True)
        if read('nds_pwrkey')=='1':
            import hardware
            (hardware.POWER/'nds_pwrkey').write_text('0\n')
    finally: board.close()

def acquire_power():
    import display,fcntl
    class Power(display.Display):
        def blank(self): return 'suspend'
    power=Power()
    try:
        if power.fd is None or os.readlink('/proc/self/fd/%d'%power.fd)!='/dev/input/event0':
            raise OSError('power input unavailable')
        # Only the PMIC node. The pad and volume keys remain shared.
        fcntl.ioctl(power.fd,0x40044590,1)  # EVIOCGRAB
        return power
    except BaseException:
        power.close()
        raise

def suspend(power,board):
    # Direct upstream binary in its own process, including its SIGALRM handler.
    try:
        subprocess.run([str(HERE/'mususpend'),'--state','mem'],check=True)
    finally:
        power.down=None
        power.block=time.monotonic()+.65
        if power.fd is not None:
            import display
            display.lib.power_wait(power.fd,1)
        board.keys(False)
        board.reset_levels()
        board.sample(force=True)

def foreground(parent, birth, owner, limit, args):
    from hardware import GameKeys
    import display,select
    board=GameKeys(limit)
    if owner=='psp': board.settle=.34
    power=None
    def stop(*_):
        raise SystemExit(42)
    signal.signal(signal.SIGTERM,stop)
    signal.signal(signal.SIGINT,stop)
    ctrl = Controller(owner)
    try:
        if not birth or identity(parent)!=birth: return 42
        for index,name in enumerate(('axp2202-pek','ANBERNIC-keys')):
            if Path('/sys/class/input/event%d/device/name'%index).read_text().strip()!=name:
                raise RuntimeError('wrong input device')
        # Some stock launchers use pidof/killall, even if a different session
        # owns the process. Reject that collision before running any script.
        unsafe={'port':['gptokeyb'],'nds':['drastic'],'retro':['retroarch','evtest','mpv'],'psp':['PPSSPPSDL']}
        for name in unsafe[owner]:
            if subprocess.run(['/usr/bin/pgrep','-x',name],stdout=subprocess.DEVNULL).returncode!=1:
                raise RuntimeError('busy: '+name)
        board.lib.rt_watch()
        if not board.lib.rt_suspend_capable(): raise RuntimeError('stock suspend unavailable')
        bind_audio()
        board.gate=ALSA_DIR/'aurora.play'
        prepare(args)
        power=acquire_power()
        board.keys(False)
        ctrl.start()
        board.sample()
        if board.route_key is None and not display.external():
            raise RuntimeError('audio routing unavailable')
        game = subprocess.Popen(args, stdin=subprocess.DEVNULL)
        retry_power=0
        active=False
        next_check = time.monotonic()+1
        while True:
            ready_fds=[fd for fd in (board.fd,getattr(power,'fd',None)) if fd is not None]
            select.select(ready_fds,[],[],.06)
            result=game.poll()
            if result is not None: return result if result or active else 42
            try:
                if power is None and time.monotonic()>=retry_power:
                    retry_power=time.monotonic()+2
                    power=acquire_power()
                if power is not None:
                    event=power.tick(0)
                    if event=='error':
                        power.close()
                        power=None
                        retry_power=time.monotonic()+2
                    elif event in ('suspend','shutdown'):
                        suspend(power,board)
                board.dispatch()
            except (OSError,subprocess.SubprocessError) as exc:
                print('Aurora: input recovery',exc,file=sys.stderr,flush=True)
            if not active:
                try: active=observed()
                except OSError: pass
            if identity(parent)!=birth: return 42
            if time.monotonic() >= next_check:
                try:
                    ctrl.watch()
                    next_check = time.monotonic()+1
                except (OSError,RuntimeError) as exc:
                    # Never discard an unsaved game if the hardware disappears.
                    print('Aurora: controller degraded',exc,file=sys.stderr,flush=True)
                    ctrl.retries=0
                    next_check = time.monotonic()+8
            board.sample()
    finally:
        if power: power.close()
        board.close()
        # systemd owns remaining descendants, including reparented and setsid children.

def service(owner,cwd,limit,args):
    if owner not in ('port','retro','psp','nds') or not 0<=limit<=100: raise ValueError('invalid profile')
    return ['/usr/bin/systemd-run','--quiet','--wait','--collect','--pipe','--unit='+UNIT,
            '--service-type=exec','--property=PrivateMounts=yes','--property=KillMode=control-group','--property=TimeoutStopSec=4',
            '--working-directory='+cwd,'--setenv=HOME=/','--setenv=TERM=linux',
            '--setenv=LANG=zh_CN.UTF-8','--setenv=LD_LIBRARY_PATH='+LIBS,
            '--',sys.executable,'-B',str(HERE/'session.py'),'--foreground',
            str(os.getpid()),identity(os.getpid()) or '',owner,str(limit),*args]

def launch(command,cwd,state,game_id):
    try: result=subprocess.run(command,cwd=cwd).returncode
    except OSError: return 42
    if result: return 42
    try:
        data=json.loads(state.read_text('utf8'))
        if data.get('history',True):
            ids=data.get('recent',[])
            data['recent']=[game_id]+[i for i in ids if i!=game_id][:39]
            preferences.save(state,data)
    except (OSError,ValueError,TypeError,AttributeError):
        print('Aurora: history unavailable',file=sys.stderr)
    return 0

def main(argv):
    if argv[0]=='--foreground':
        if len(argv)!=8 or argv[5]!='--entry': return 42
        owner,cwd,args=selected(int(argv[6]),int(argv[7]))
        if owner!=argv[3] or os.getcwd()!=cwd: return 42
        return foreground(int(argv[1]),argv[2],owner,int(argv[4]),args)
    game,variant,limit=map(int,argv)
    owner,cwd,args=selected(game,variant)
    import display
    import hardware
    volume=hardware.read('openbor_volume')
    try: level=display.lcd()
    except OSError: level=None
    try:
        result = launch(service(owner,cwd,limit,['--entry',str(game),str(variant)]),'/',HERE/'prefs.json',game)
    finally:
        # A controller killed mid-blank cannot restore the panel itself.
        try:
            if level and not display.external() and display.lcd()==0: display.lcd(level)
        except OSError: print('Aurora: panel unavailable',file=sys.stderr)
        try:
            changed = hardware.read('openbor_volume')
            if changed!=volume and changed.isdecimal() and int(changed)<len(hardware.VOLUME):
                hardware.mixer('sset','lineout volume',str(hardware.VOLUME[int(changed)]))
        except OSError: print('Aurora: mixer unavailable',file=sys.stderr)
        try: restore_board(limit)
        except OSError: print('Aurora: hardware recovery pending',file=sys.stderr)
    if result:
        RUN.touch()
    return 0

if __name__=='__main__':
    try: sys.exit(main(sys.argv[1:]))
    except (OSError,RuntimeError,ValueError,KeyError,subprocess.SubprocessError):
        if sys.argv[1:2]==['--foreground']: raise
        RUN.touch()
        sys.exit(0)
