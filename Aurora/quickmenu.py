"""Change only Ozone menu keys. Preserve ROM, save and input settings byte for byte."""
import os, re, stat, tempfile
from pathlib import Path

ROOT=Path('/.config/retroarch')
THEMES=(('暮紫',7),('石墨',1),('深海',8),('暖棕',3))

class RollbackError(OSError):pass

def options(p):
    size=p.get('ra_size',1)
    return {
        'menu_scale_factor':'1.500000',
        'ozone_font_scale':'2',
        'ozone_font_scale_factor_label':('1.000000','1.220000','1.300000')[size],
        'ozone_font_scale_factor_footer':'1.220000',
        'ozone_font_scale_factor_title':'0.960000',
        'ozone_font_scale_factor_time':'1.180000',
        'ozone_font_scale_factor_sublabel':'1.140000',
        'ozone_padding_factor':'1.000000',
        'ozone_menu_color_theme':str(THEMES[p.get('ra_theme',0)][1]),
        'menu_battery_level_enable':str(p.get('ra_status',0)==0).lower(),
        'menu_timedate_enable':str(p.get('ra_status',0)==1).lower(),
        'menu_show_sublabels':str(bool(p.get('ra_help'))).lower(),
        'menu_framebuffer_opacity':'1.000000',
        'menu_core_enable':'false',
        'quick_menu_show_savestate_submenu':str(bool(p.get('ra_sub'))).lower()
    }

def updated(data,values):
    for name,value in values.items():
        pat=rb'(?m)^([ \t]*'+re.escape(name.encode())+rb'[ \t]*=[ \t]*")[^"\r\n]*(".*)$'
        data,num=re.subn(pat,lambda m:m[1]+value.encode()+m[2],data)
        if not num:
            data=data.rstrip(b'\n')+b'\n'+name.encode()+b' = "'+value.encode()+b'"\n'
    return data

def replace(path,data):
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.chmod(tmp,stat.S_IMODE(path.stat().st_mode))
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)

def apply(prefs,root=ROOT,commit=None):
    if root==ROOT:
        for f in Path('/proc').glob('[0-9]*/comm'):
            try:task=f.read_text().strip()
            except (OSError,UnicodeError):continue
            if task.startswith('retroarch'):raise OSError('RetroArch is busy')
    changes={}
    for path in root.glob('retroarch*.cfg'):
        if path.is_symlink() or not re.fullmatch(r'retroarch(?:_[a-zA-Z0-9_-]+)?\.cfg',path.name):continue
        old=path.read_bytes()
        if not re.search(rb'(?m)^[ \t]*menu_driver[ \t]*=[ \t]*"ozone"[ \t]*\r?$',old):continue
        changes[path]=(old,updated(old,options(prefs)))
    if root/'retroarch.cfg' not in changes:raise OSError('Unsupported menu')
    done=[]
    try:
        for path,(old,new) in changes.items():
            if old==new:continue
            if path.read_bytes()!=old:raise OSError('Changed during update')
            replace(path,new)
            done.append(path)
            if path.read_bytes()!=new:raise OSError('Write failed')
        if commit:commit()
    except OSError:
        failed=False
        for path in reversed(done):
            old,new=changes[path]
            try:
                if path.read_bytes()!=new:failed=True
                else:replace(path,old)
            except OSError:failed=True
        if failed:raise RollbackError('concurrent change or recovery failure')
        raise
    return len(changes)
