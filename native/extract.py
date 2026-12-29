"""Verify or refresh upstream excerpts against a local pinned Git checkout."""
from pathlib import Path
import subprocess, sys, hashlib

REV = '439c6fd5bebec4cac9ead1bc567233641d8541c4'
root = Path(__file__).resolve().parent / 'upstream'
repo = Path(sys.argv[1])
tree = dict((a.split('\t')[1],a.split()[2]) for a in subprocess.check_output(['git','ls-tree','-r',REV],cwd=repo).decode().splitlines())
def extract(name, *sections):
    data = b''
    for path, *ranges in sections:
        raw = (Path(sys.argv[2]) if len(sys.argv)>2 and not sys.argv[2].startswith('--') else repo).joinpath(path).read_bytes()
        expected = tree[path]
        if hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()!=expected:
            raise ValueError(path)
        if not ranges:
            data += raw
        for start,end in ranges:
            data += ('// MustardOS/frontend %s %s:%d-%d\n'%(REV,path,start,end)).encode()
            data += b''.join(raw.splitlines(keepends=True)[start-1:end])+b'\n'
    if ranges:data=data.rstrip(b'\n')+b'\n'
    dest=root/name
    if '--update' in sys.argv:
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(data)
    if dest.read_bytes()!=data:raise ValueError(name)
    print(name,len(data))

for file in ('LICENSE','common/config/config_value.h','common/config/config_value.c'):
    extract(file,(file,))
extract('clock.c',('mux/src/clock.c',))
extract('timing.h',('common/base/options.h',(23,23),(41,41),(44,48)))
for name in ('mux.h','mux_sdl.h','src/core.h','src/item.c','src/look.c','src/layout.c',
             'src/paint.c','src/screen.c','src/shape.c','src/font.c','src/field.c','src/keys.c','src/text.c','src/option.c'):
    extract('mux/'+name,('mux/'+name,))
for file in ('vendor/stb/stb_truetype.h','mux/src/picture.c','mux/src/picture.h','mux/src/gpu.c','mux/src/gpu.h','module/muxnetscan.c','module/muxnetprofile.c',
             'common/content/lookup.c','common/content/lookup.h','common/ui/osk.c','common/compat/sdl.h','common/compat/sdl2_core.h','common/platform/input.c',
             'common/platform/input.h','common/runtime/init.c','common/runtime/perf.c','common/runtime/perf.h',
             'common/platform/battery.c','common/ui/grid.c','common/ui/grid.h','common/ui/nav/list_nav.c','common/ui/nav/grid_nav.c',
             'common/ui/image.c','common/ui/modal.c','common/ui/modal.h','input/devices/h700/h700.c'):
    extract(file,(file,))
extract('wait.inc',('module/mususpend.c',(27,28),(37,42),(88,88),(311,359)))
extract('linux.inc',('module/mususpend.c',(20,20),(33,35),(101,124),(229,274),(297,309)),
        ('common/storage/file_rename.c',(10,39)),('common/config/var_store.c',(17,17),(323,371)))

for file in ('module/muhotkey.c','module/mubattery.c','module/muaudio.c'):
    extract(file,(file,))

extract('power.inc',('module/mususpend.c',(101,124),(196,213),(642,665)))
extract('module/mususpend.c',('module/mususpend.c',))
