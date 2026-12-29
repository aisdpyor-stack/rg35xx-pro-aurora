"""Build only the optional ARMv7 libretro core from a pinned FAKE-08 checkout."""
import os,subprocess,re,concurrent.futures,sys,tempfile
from pathlib import Path
import ziglang
zig=Path(ziglang.__file__).parent/('zig.exe' if os.name=='nt' else 'zig')
root=Path(__file__).resolve().parent
out=root/'Aurora'
src=Path(sys.argv[1]).resolve()
def pinned(path,rev):
    def git(*args): return subprocess.check_output(['git','-C',str(path),*args]).decode().strip()
    if git('rev-parse','HEAD')!=rev or git('status','--porcelain','--untracked-files=no'):
        raise ValueError('expected clean checkout '+rev)
pinned(src,'814991a2571ad3970e386cef48f3b148aa1c27b9')
pinned(src/'libs/z8lua','e6928578d46b61fd5ea30cfcf547e855a30a0553')
os.chdir(src/'platform/libretro')
srcs=re.findall(r'\$\(CORE_DIR\)/(\S+\.(?:c|cpp))\b',Path('Makefile.common').read_text())
flags=['-target','arm-linux-gnueabihf.2.28','-mcpu=cortex_a53','-fPIC','-O2','-D__LIBRETRO__','-DMINIZ_NO_TIME','-ffunction-sections']+['-I../../'+d for d in ['source','libs/z8lua','libs/lodepng','libs/miniz','libs/simpleini','platform/libretro']]
def build(file):
    obj=str(Path(temp)/(Path(file).stem+'.o'))
    subprocess.run([zig,'c++','-std=gnu++17','-fno-rtti','-x','c++',*flags,'-c','../../'+file,'-o',obj],check=True)
    return obj
assert len(srcs)==len(set(Path(f).stem for f in srcs))==56
local=tempfile.TemporaryDirectory()
temp=local.name
with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
    objs=list(pool.map(build,srcs))
print(len(objs),flush=True)
subprocess.run([zig,'c++',*flags,'-shared','-s','-Wl,--version-script=link.T',*objs,'-o',str(out/'aurora_fake08_libretro.so')],check=True)

local.cleanup()
notices=['FAKE-08 by jtothebell and contributors, https://github.com/jtothebell/fake-08',
         'Unmodified source at 814991a2571ad3970e386cef48f3b148aa1c27b9',
         (src/'LICENSE.MD').read_text('utf8'),
         'Copyright (C) 1994-2015'+(src/'libs/z8lua/lua.h').read_text('utf8').split('* Copyright (C) 1994-2015')[-1]]
(out/'fake08-NOTICE.txt').write_bytes(('\n'.join(notices)+'\n').encode())
