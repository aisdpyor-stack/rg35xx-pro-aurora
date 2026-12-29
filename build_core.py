"""Build the host or RG35XX PRO core from the pinned sources with Zig 0.14.1."""
from pathlib import Path
import tempfile
from native.port import generate,runtime
import subprocess,sys,os,shutil,importlib.util

root=Path(__file__).resolve().parent
def build(target='host'):
    zig=os.getenv('ZIG') or shutil.which('zig')
    if not zig:
        package=importlib.util.find_spec('ziglang')
        if not package:raise SystemExit('Install ziglang==0.14.1 or set ZIG')
        zig=str(Path(package.origin).with_name('zig.exe' if os.name=='nt' else 'zig'))
    if target not in ('host','device'):raise ValueError(target)
    cross=['-s','-target','aarch64-linux-gnu.2.28'] if target=='device' else []
    path=root/'Aurora'/('mustard.so' if cross else 'mustard.dll' if os.name=='nt' else 'mustard_host.so')
    path.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        generate(Path(tmp))
        if cross:
            runtime(Path(tmp))
            subprocess.run([zig,'cc','-O2',*cross,'native/upstream/module/mususpend.c',
                            '-o',str(path.with_name('mususpend'))],cwd=root,check=True)
            subprocess.run([zig,'cc','-O2','-shared','-fvisibility=hidden','-I',tmp,*cross,
                            'native/runtime.c','-o',str(path.with_name('runtime.so'))],cwd=root,check=True)
        subprocess.run([zig,'cc','-Wno-duplicate-decl-specifier','-DMU_SDL_MAJOR=2','-I',tmp,'-O2','-shared','-fvisibility=hidden','-I','native','-I','native/upstream','-I','native/upstream/mux/src','-I','native/upstream/vendor','-I',str(Path(tmp)/'include'),'-I',str(Path(tmp)/'include/freetype2'),'-I',str(Path(tmp)/'include/aarch64-linux-gnu'),
                    *cross,*(['-ldl'] if cross else []),'native/bridge.c','native/widgets.c','native/labels.c','native/typeface.c','native/graphics.c','native/covers.c','native/services.c',*map(str,sorted(Path(tmp).glob('*.c'))),'-o',str(path)],cwd=root,check=True)
    print(target,path.name,path.stat().st_size)
if __name__=='__main__':build(*sys.argv[1:])
