"""Run the actual ARM64 ELF on Unicorn, with deterministic Linux calls."""
import struct
from pathlib import Path
from elftools.elf.elffile import ELFFile
from unicorn import Uc,UC_ARCH_ARM64,UC_MODE_ARM,UC_HOOK_CODE
from unicorn.arm64_const import UC_ARM64_REG_X0 as X,UC_ARM64_REG_SP as SP,UC_ARM64_REG_LR as LR,UC_ARM64_REG_PC as PC

def test(path):
    cpu=Uc(UC_ARCH_ARM64,UC_MODE_ARM)
    base=0x100000
    cpu.mem_map(base,0x200000)
    stubs={}
    with path.open('rb') as f:
        elf=ELFFile(f)
        assert elf.header.e_machine=='EM_AARCH64'
        for seg in elf.iter_segments():
            if seg.header.p_type=='PT_LOAD':
                assert base+seg.header.p_vaddr+seg.header.p_memsz<0x170000
                cpu.mem_write(base+seg.header.p_vaddr,seg.data())
        symbols=elf.get_section_by_name('.dynsym')
        exports={s.name:base+s['st_value'] for s in symbols.iter_symbols() if s['st_value']}
        for name in ('.rela.dyn','.rela.plt'):
            if not elf.get_section_by_name(name):continue
            for r in elf.get_section_by_name(name).iter_relocations():
                if r['r_info_type']==1027:addr=base+r['r_addend']
                else:
                    assert r['r_info_type']==1026
                    symbol=symbols.get_symbol(r['r_info_sym']).name
                    if symbol in exports:addr=exports[symbol]
                    else:
                        addr=0x260000+len(stubs)*4
                        stubs[addr]=symbol
                        cpu.mem_write(addr,bytes.fromhex('c0035fd6'))
                cpu.mem_write(base+r['r_offset'],struct.pack('<Q',addr))
    events=[]
    now=500
    sizes={}
    heap=0x190000
    opened=[];closed=[]
    cycles=[]
    callbacks=[]
    for method in ('wait','next','ticks','counter','frequency','before','idle'):
        address=0x26f000+len(callbacks)*4
        callbacks.append(address)
        stubs[address]=method
        cpu.mem_write(address,bytes.fromhex('c0035fd6'))
    cpu.mem_write(0x188000,struct.pack('<7Q',*callbacks))
    def stub(c,addr,size,_):
        nonlocal heap,now
        name=stubs[addr];v=c.reg_read(X);dst=c.reg_read(X+1)
        result=0
        if name=='clock_gettime':c.mem_write(dst,struct.pack('<qq',now//1000,now%1000*1000000))
        elif name=='poll':
            result=int(bool(events));c.mem_write(v+6,struct.pack('<h',result))
        elif name=='read':
            if events:
                data=struct.pack('<qqHHi',0,0,*events.pop(0))
                assert c.reg_read(X+2)==len(data)
                c.mem_write(dst,data);result=len(data)
            else:
                c.mem_write(0x180000,struct.pack('<I',11));result=-1
        elif name=='__errno_location':result=0x180000
        elif name in ('malloc','calloc','realloc'):
            n=v if name=='malloc' else dst*v if name=='calloc' else dst
            result=heap;heap+=(n+15)&~15
            if name=='realloc' and v:
                c.mem_write(result,bytes(c.mem_read(v,min(sizes[v],n))))
            sizes[result]=n
        elif name=='memset':
            c.mem_write(v,bytes([dst&255])*c.reg_read(X+2));result=v
        elif name in ('memcpy','memmove'):
            c.mem_write(v,bytes(c.mem_read(dst,c.reg_read(X+2))));result=v
        elif name=='open':
            result=10+len(opened);opened.append(result)
        elif name=='close':closed.append(v)
        elif name=='ioctl':
            buf=c.reg_read(X+2)
            if dst&255==6:
                c.mem_write(buf,b'ANBERNIC-keys\0' if v==10 else b'axp2202-pek\0')
            elif dst&255==32:c.mem_write(buf,b'\x02')
            elif dst&255==33 and v>=12:c.mem_write(buf+14,b'\x10')
        elif name=='strcmp':
            result=int(c.mem_read(v,12)!=c.mem_read(dst,12))
        elif name=='frequency':result=1000
        elif name in ('ticks','counter'):result=now
        elif name=='wait':
            i=len(cycles)
            if i in (1,5,6):
                c.mem_write(v,struct.pack('<III2B',0x602,now&0xffffffff,4,0,{1:2,5:8,6:0}[i]))
                result=1
            elif i==0:now+=dst
        elif name=='before':
            if len(cycles)==2:now+=207
            if len(cycles)==3:now+=1
            if len(cycles)==4:now+=96
        elif name=='idle':
            buf=c.reg_read(X+3)
            cycles.append([struct.unpack('<i',c.mem_read(buf+i*36,4))[0] for i in range(v)])
            result=int(len(cycles)>=7)
        elif name not in ('free','next','snprintf'):raise RuntimeError(name)
        c.reg_write(X,result)
    cpu.hook_add(UC_HOOK_CODE,stub,begin=0x260000,end=0x26ffff)
    def call(name,*args):
        cpu.reg_write(SP,0x2fff00);cpu.reg_write(LR,0x170000)
        for i,v in enumerate(args):cpu.reg_write(X+i,v)
        cpu.emu_start(exports[name],0x170000,count=100000)
        assert cpu.reg_read(PC)==0x170000
        return cpu.reg_read(X)&0xffffffff
    assert call('arm_ms')==350 and call('cooldown')==256
    assert call('open_power')==12 and closed==[10,11],(opened,closed)
    events.extend([(1,116,1),(1,116,0)])
    assert call('power_wait',3,1)==2 and not events
    events.extend((1,i,1) for i in range(512) if i!=116)
    events.extend([(1,116,0),(1,116,2),(3,116,1)])
    assert call('power_wait',3,0)==2 and not events
    events.append((1,116,1))
    assert call('power_wait',3,0)==0
    assert call('configure',208,96,5)==7
    # Put the native monotonic clock immediately before uint32 wrap.
    now=500+2**32-129
    assert call('frontend',4,0x188000,1)==0
    assert cycles==[[],[19],[],[-19],[-19],[18],[]],cycles
    assert call('row',7,10,4,1)==9 and call('navigate',0,5,1,6)==3
    now=500+2**32+500
    cpu.mem_write(0x181000,b'\0')
    assert [call('gauge',0x181000,0,n,100) for n in (60,61,61,61,61)]==[60,60,60,60,61]
    call('slide',23)
    x=[]
    for t in (500,540,590,700,750):
        now=2**32+500+t;x.append(call('frame'))
    assert x==sorted(x,reverse=True) and x[0]==23 and x[-1]==0 and not call('running')
    call('tab_slide',23)
    even=[]
    for t in range(0,273,17):
        now=2**32+1250+t
        even.append(call('frame'))
    assert all(a>b for a,b in zip(even[:15],even[1:16])) and even[15]==0,even
    print('PASS: ARM64 native tab curve',even)
    print('PASS: ARM64 instructions, 514 non-wake events, power key, mux_input_task, repeat across wrap, focus, gauge and motion',x)

if __name__=='__main__':test(Path(__file__).resolve().parent/'Aurora/mustard.so')
