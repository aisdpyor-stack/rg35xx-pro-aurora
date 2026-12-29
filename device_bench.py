"""Analyze a frame-meter trace off-device. No input injection or device settings."""
import math,statistics,sys
from pathlib import Path

def summary(samples):
    values=sorted(samples)
    if not values:return 'n=0'
    return 'n=%d median=%.2f p95=%.2f max=%.2f'%(len(values),statistics.median(values),
        values[math.ceil(.95*len(values))-1],values[-1])

def analyze(lines,edges):
    rows=[]
    for line in lines:
        kind,*fields=line.split()
        rows.append((kind,*map(int,fields)))
    for name,points in edges.items():
        complete=[]
        for start,end in points:
            done=[r[1] for r in rows if r[0]=='present' and len(r)>5 and not r[5] and start<=r[1]<end]
            if done:complete.append((done[0]-start)/1e6)
        if complete:print(name,'first_present_no_pending_ms',summary(complete))
        nav=[];submit=[];present=[];gap=[];fps=[];visible=[];counts=[]
        for start,end in points:
            batch=[r for r in rows if start<=r[1]<end]
            inputs=[r for r in batch if r[0]=='nav']
            if len(inputs)!=1:continue
            t=inputs[0][1]
            sent=[r[1] for r in batch if r[0]=='submit' and r[1]>=t]
            frames=[r for r in batch if r[0]=='present' and r[1]>=t]
            if not sent or not frames:continue
            nav.append((t-start)/1e6)
            submit.append((sent[0]-start)/1e6)
            present.append((frames[0][1]-start)/1e6)
            counts.append(len(frames))
            if len(frames)<2:continue
            span=(frames[-1][1]-frames[0][1])/1e9
            gap.extend((b[1]-a[1])/1e6 for a,b in zip(frames,frames[1:]))
            fps.append((len(frames)-1)/span)
            visible.append(sum(a[2]!=b[2] for a,b in zip(frames,frames[1:]))/span)
        print(name,'requested',len(points),'accepted',len(nav))
        for label,values in [('nav_ms',nav),('submit_ms',submit),('present_ms',present),('frames',counts),
                             ('frame_gap_ms',gap),('present_fps',fps),('offset_changes_per_sec',visible)]:
            print(label,summary(values))
    print('GPU mode/command counts',sorted({(row[3],row[4]) for row in rows if row[0]=='present'}))

if __name__=='__main__':
    import json
    analyze(Path(sys.argv[1]).read_text().splitlines(),json.loads(Path(sys.argv[2]).read_text()))
