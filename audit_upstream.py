"""Rebuild a line disposition ledger and history from the upstream Git objects.
No checkout, execution of upstream scripts, network, authors or personal data.
"""
from pathlib import Path
import argparse,csv,hashlib,itertools,json,re,subprocess,collections
from native.port import files,up

REV='439c6fd5bebec4cac9ead1bc567233641d8541c4'
URL='https://github.com/MustardOS/frontend/'
def run():
    parser=argparse.ArgumentParser()
    parser.add_argument('repo')
    parser.add_argument('--tree',type=Path,help='optional extracted source tree')
    parser.add_argument('--out',type=Path,default=Path('dist/muos-audit'))
    parser.add_argument('--index-only',action='store_true')
    parser.add_argument('--frontend-history',action='store_true',help='exclude legacy font distributions only')
    args=parser.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    git=['git','-C',args.repo,'--no-lazy-fetch','-c','core.quotePath=false']
    def read(*cmd):return subprocess.check_output(git+list(cmd))
    def write(name,header,rows):
        with (args.out/name).open('w',encoding='utf-8-sig',newline='') as f:
            table=csv.writer(f)
            table.writerow(header)
            table.writerows(rows)
    tree={}
    for entry in read('ls-tree','-rz',REV).split(b'\0'):
        if not entry:continue
        meta,path=entry.decode().split('\t')
        tree[path]=meta.split()[2]
    spans=collections.defaultdict(list)
    for dst,(src,ranges,changes) in files.items():
        for a,b in ranges:spans[src].append((a,b,dst))
        for a,b in changes:spans[src].append((a,b,'平台改动 '+dst))
    for name in ['linux.inc','wait.inc','timing.h']:
        data=(up/name).read_text('utf8')
        for src,a,b in re.findall(REV+r' ([^:]+):(\d+)-(\d+)',data):
            spans[src].append((int(a),int(b),name))
    for path in ('vendor/stb/stb_truetype.h','mux/src/picture.h','mux/src/gpu.h','common/content/lookup.h','mux/mux.h','mux/mux_sdl.h','mux/src/core.h','common/compat/sdl.h','common/compat/sdl2_core.h','common/config/config_value.c',
                 'common/config/config_value.h','common/runtime/perf.h','common/ui/grid.h','mux/src/clock.c'):
        spans[path].append((1,None,'完整编译输入'))
    changed=collections.defaultdict(set)
    titles={}
    history={}
    for line in read('log','--raw','--no-renames','--no-abbrev','--diff-merges=first-parent',
                     '--format=@@%H %s',REV).decode('utf8','replace').splitlines():
        if line.startswith('@@'):
            rev,_,title=line[2:].partition(' ')
            titles[rev]=title.split(' - ')[0][:150]
            history[rev]=set()
        elif line.startswith(':'):
            path=line.split('\t',1)[1]
            changed[path].add(rev)
            history[rev].add(path)
    if len(history)!=int(read('rev-list','--count',REV)):raise ValueError('history incomplete')
    ledger=[]
    adopted=[]
    totals=collections.Counter()
    with subprocess.Popen(git+['cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        for path,oid in tree.items():
            if args.tree:raw=(args.tree/path).read_bytes()
            else:
                proc.stdin.write((oid+'\n').encode());proc.stdin.flush()
                header=proc.stdout.readline().split()
                if len(header)!=3:raise ValueError('missing '+path)
                raw=proc.stdout.read(int(header[2]))
                proc.stdout.read(1)
            if hashlib.sha1(b'blob %d\0'%len(raw)+raw).hexdigest()!=oid:raise ValueError(path)
            if b'\0' in raw:
                ledger.append([path,oid,'','','二进制',len(changed[path]),URL+'blob/'+REV+'/'+path])
                totals['二进制文件']+=1
                continue
            lines=raw.splitlines(keepends=True)
            status=['未接入']*len(lines)
            for a,b,dst in spans.get(path,()):
                end=b or len(lines)
                if not 1<=a<=end<=len(lines):raise ValueError((path,a,b))
                status[a-1:end]=[dst]*(end-a+1)
            if path in spans and not args.index_only:
                blame=read('blame','--no-follow','--line-porcelain',REV,'--',path)
                records=re.findall(rb'^([0-9a-f]{40}) (\d+) (\d+)(?: \d+)?$',blame,re.M)
                if len(records)!=len(lines):raise ValueError(path)
                for oid0,old,current in records:
                    number=int(current)
                    if status[number-1]=='未接入':continue
                    adopted.append([path,number,status[number-1],hashlib.sha256(lines[number-1]).hexdigest(),
                                    oid0.decode(),int(old),URL+'commit/'+oid0.decode()])
            start=1
            for why,group in itertools.groupby(status):
                n=sum(1 for _ in group)
                end=start+n-1
                kind='平台改动' if why.startswith('平台改动') else '原文选入' if why!='未接入' else why
                totals[kind]+=n
                ledger.append([path,oid,start,end,why,len(changed[path]),URL+'blob/'+REV+'/'+path+f'#L{start}-L{end}'])
                start=end+1
            if not lines:ledger.append([path,oid,'','','空文件',len(changed[path]),URL+'blob/'+REV+'/'+path])
        proc.stdin.close()
        if proc.wait():raise ValueError('cat-file')
    write('source.csv',['路径','Git blob','起始','结束','构建去向','涉及提交数','原文'],ledger)
    write('history.csv',['提交','上游标题','路径数','涉及移植来源','链接'],
          ([rev,"'"+titles[rev],len(paths),' '.join(sorted(paths&spans.keys())),URL+'commit/'+rev] for rev,paths in history.items()))
    totals.update({'提交':len(history),'文件':len(tree),'历史路径':len(changed),
                   '涉及移植来源的提交':sum(bool(paths&spans.keys()) for paths in history.values())})
    print(dict(totals),flush=True)
    if args.index_only:return
    write('lines.csv',['来源','行号','构建去向','原始行 SHA256','最近修改','当时行号','历史'],adopted)
    totals['选入或适配行的来源提交']=len(set(row[4] for row in adopted))
    # Read the patch for every commit against its first parent, including merges.
    # Hash every changed line in order and store the hunk ranges for review.
    extra=[]
    if args.frontend_history:
        extra=['--',':(exclude)font/**',':(exclude)common/font/**']
    with subprocess.Popen(git+['log','--full-history','--sparse','-p','-U0','--no-color','--no-ext-diff','--no-textconv','--no-renames',
             '--diff-merges=first-parent','--format=@@%H',REV,*extra],stdout=subprocess.PIPE) as proc:
        def hunks():
            count=0
            h=None
            for line in proc.stdout:
                if line.startswith((b'@@ ',b'@@',b'diff --git ')):
                    if h:
                        yield [rev,path,ranges,plus,minus,h.hexdigest(),URL+'commit/'+rev]
                        h=None
                    if line.startswith(b'@@ '):
                        ranges=line.split(b'@@')[1].strip().decode()
                        h=hashlib.sha256()
                        plus=minus=0
                        totals['差异段']+=1
                    elif line.startswith(b'@@'):
                        rev=line[2:].strip().decode()
                        count+=1
                    else:path=line.decode('utf8','replace').split(' b/',1)[-1].strip()
                elif h and line[:1] in (b'+',b'-'):
                    h.update(line)
                    if line[:1]==b'+':plus+=1;totals['增加行']+=1
                    else:minus+=1;totals['删除行']+=1
            if h:yield [rev,path,ranges,plus,minus,h.hexdigest(),URL+'commit/'+rev]
            if count!=len(history):raise ValueError('patch history incomplete')
        write('patches.csv',['提交','路径','原范围与新范围','增加','删除','带符号行摘要 SHA256','链接'],hunks())
        if proc.wait():raise ValueError('patches')
    (args.out/'summary.json').write_text(json.dumps(dict(totals),ensure_ascii=False,indent=2),'utf8')
    print(dict(totals))

if __name__=='__main__':run()
