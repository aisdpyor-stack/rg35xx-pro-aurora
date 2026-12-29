"""Build against the matching firmware ALSA SDK. No SDK binaries shipped."""
import os, subprocess,sys,shutil
from pathlib import Path
root=Path(__file__).resolve().parent

def build(sdk,probe=False):
    zig=shutil.which('zig')
    if not zig:
        import ziglang
        zig=Path(ziglang.__file__).with_name('zig.exe' if os.name=='nt' else 'zig')
    sdk=Path(sdk).resolve()
    for abi,bits in [('aarch64-linux-gnu','64'),('arm-linux-gnueabihf','32')]:
        args=[str(zig),'cc','-O2','-s','-target',abi+'.2.28','-I',str(sdk),'-L',str(sdk/abi)]
        subprocess.run([*args,'-DPIC','-fPIC','-shared','native/quiet.c','-lasound',
                        '-o','Aurora/quiet'+bits+'.so'],cwd=root,check=True)
        if probe:
            subprocess.run([*args,'native/test_quiet.c','-lasound','-o',str(sdk/('probe'+bits))],cwd=root,check=True)

if __name__=='__main__':build(sys.argv[1],'--probe' in sys.argv)
