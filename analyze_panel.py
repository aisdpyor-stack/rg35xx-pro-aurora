"""Read H700 crop and IRQ samples. No access to the device or player files."""
from pathlib import Path
from device_bench import summary
import sys,json

def measure(base):
    samples=json.loads(Path(base+'.samples').read_text())
    edges=json.loads(Path(base+'.json').read_text())
    first,last=samples[0],samples[-1]
    rate=(last[1]-first[1])*1e9/(last[0]-first[0])
    print(Path(base).name,'IRQ/s %.3f'%rate,'poll_ms',
          summary([(b[0]-a[0])/1e6 for a,b in zip(samples,samples[1:])]))
    # Keep one status per refresh interval. The last crop observed before
    # the next IRQ is a proxy. It cannot tell when a pixel changed on glass.
    seen={}
    for t,i,frame in samples:
        seen[i]=t,frame
    assert len(seen)==last[1]-first[1]+1
    changes=[i for i in seen if i!=first[1] and seen[i][1]!=seen[i-1][1]]
    flips=[t for (_,_,a),(t,_,b) in zip(samples,samples[1:]) if a!=b]
    for group,intervals in edges.items():
        start,end=intervals[0][0],intervals[-1][1]
        per=[[t-a for t in flips if a<=t<b] for a,b in intervals]
        print(group,len(intervals),'windows','first_crop_ms',summary([ts[0]/1e6 for ts in per if ts]),
              'last_crop_ms',summary([ts[-1]/1e6 for ts in per if ts]))
        ids=[[i for i in changes if a<=seen[i][0]<b] for a,b in intervals]
        print('changes_by_irq',sum(map(len,ids)),summary(list(map(len,ids))),
              'span_fps',summary([(len(v)-1)*rate/(v[-1]-v[0]) for v in ids if len(v)>1]),
              'gap_ms',summary([(y-x)*1000/rate for v in ids for x,y in zip(v,v[1:])]))
        all_changes=[i for i in changes if start<=seen[i][0]<end]
        print('window_fps %.2f'%(len(all_changes)*1e9/(end-start)),
              'window_changes',len(all_changes),'seconds %.3f'%((end-start)/1e9),
              'window_gap_ms_including_pauses',summary([(b-a)*1000/rate for a,b in zip(all_changes,all_changes[1:])]))

if __name__=='__main__':
    for arg in sys.argv[1:]:measure(arg)
