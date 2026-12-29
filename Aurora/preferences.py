"""Validate the original JSON schema and retain the last known good file."""
import json,os,tempfile
from pathlib import Path
from mustard_core import lib,number

def valid(p,db,options):
    if not isinstance(p,dict):raise ValueError('preferences')
    for key,(choices,_,default) in options.items():
        if key not in p:continue
        v=p[key]
        if type(default)==int and type(v)==int:v=number(v,32767)
        if type(v)!=type(default) or v not in choices:p.pop(key)
    for key in ('fav','recent'):
        ids=p.get(key)
        p[key]=list(dict.fromkeys(x for x in ids if type(x)==int and x in db)) if isinstance(ids,list) else []
    for i,g in db.items():
        k='v'+str(i)
        if k in p and (type(p[k])!=int or number(p[k],len(g['alt'])) is None):p.pop(k)
    last=p.get('last')
    if not (isinstance(last,list) and len(last)==5 and type(last[0])==int and last[0] in range(5)
            and type(last[1])==int and isinstance(last[4],str) and len(last[4])<=18):p.pop('last',None)
    filters=p.get('filters')
    if not (isinstance(filters,list) and len(filters)==2 and
            all(isinstance(f,list) and all(isinstance(x,str) for x in f) for f in filters)):p.pop('filters',None)
    return p

def load(path,db,options):
    for file in (path,path.with_suffix('.bak')):
        try:return valid(json.loads(file.read_text('utf8')),db,options)
        except (OSError,ValueError,RecursionError):pass
    return valid({},db,options)

def write(path,data):
    path=path.absolute()
    if os.name=='posix':
        if lib.persist(os.fsencode(path),data):
            # Directory fsync can fail after the rename succeeded.
            if path.read_bytes()!=data:raise OSError('write failed')
        return
    fd,name=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as out:
            out.write(data);out.flush();os.fsync(out.fileno())
        os.replace(name,path)
    finally:Path(name).unlink(missing_ok=True)

def save(path,p):
    data=json.dumps(p,ensure_ascii=True).encode()
    if path.exists():
        old=path.read_bytes()
        if old==data:return
        try:
            if isinstance(json.loads(old.decode('utf8')),dict):write(path.with_suffix('.bak'),old)
        except (ValueError,RecursionError):pass
    write(path,data)
