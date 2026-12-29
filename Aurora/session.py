"""The single Aurora -> game boundary. No shell command strings."""
import os, re, sys, subprocess, json, time, signal
from pathlib import Path, PurePosixPath
import preferences
import hashlib, tempfile

HERE = Path(__file__).resolve().parent
BIN = Path('/mnt/vendor/bin')
RA = '/mnt/mod/ctrl/RA_launch.sh'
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
    required = [Path(args[0]), HERE/'runtime.so', Path('/usr/bin/systemd-run')]
    if owner == 'retro':
        required.append(Path('/mnt/vendor/deep/retro/retroarch'))
        if args[1] == RA:
            required.extend([Path(RA), Path('/mnt/vendor/deep/retro/cores')/game['c']])
    if owner == 'nds': required.extend([Path(NDS),Path('/mnt/vendor/deep/drastic/drastic')])
    if owner in HELPERS: required.append(HELPERS[owner])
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

def bind_audio():
    if os.path.samefile('/proc/self/ns/mnt','/proc/1/ns/mnt'):
        raise RuntimeError('private mounts required')
    raw=ASOUND.read_bytes()
    if hashlib.sha256(raw).hexdigest()!=STOCK_ALSA:
        raise RuntimeError('unverified ALSA profile')
    local=session_audio(raw)
    with tempfile.NamedTemporaryFile(dir='/run') as f:
        f.write(local)
        f.flush()
        os.fchmod(f.fileno(),0o644)
        subprocess.run(['/bin/mount','--bind',f.name,str(ASOUND)],check=True,timeout=3)
        subprocess.run(['/bin/mount','-o','remount,bind,ro',str(ASOUND)],check=True,timeout=3)
        if ASOUND.read_bytes()!=local: raise RuntimeError('audio profile not active')

def foreground(parent, birth, owner, limit, args):
    from hardware import Board
    import display
    board = Board(limit)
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
        bind_audio()
        ctrl.start()
        board.sample()
        if board.route_key is None and not display.external():
            raise RuntimeError('audio routing unavailable')
        game = subprocess.Popen(args, stdin=subprocess.DEVNULL)
        next_check = time.monotonic()+1
        while True:
            try: return game.wait(timeout=.5)
            except subprocess.TimeoutExpired: pass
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
        return foreground(int(argv[1]),argv[2],argv[3],int(argv[4]),argv[5:])
    game,owner,cwd,limit = argv[:4]
    import display
    import hardware
    volume=hardware.read('openbor_volume')
    try: level=display.lcd()
    except OSError: level=None
    try:
        result = launch(service(owner,cwd,int(limit),argv[4:]),'/',HERE/'prefs.json',int(game))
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
    if result:
        RUN.touch()
    return 0

if __name__=='__main__': sys.exit(main(sys.argv[1:]))
