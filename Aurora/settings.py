import string, time
from desk import Desk,Job
from display import DELAYS
from wireless import Worker
from mustard_core import lib,flow,key_boxes,Keyboard,edit

PAGES=('1234567890abcdefghijklmnopqrstuvwxyz','1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ',string.punctuation+' ')
def timeout(prefs):
    value=prefs.get('screen_timeout',300)
    return value if value in DELAYS else 300

class Settings(Desk):
    def __init__(self):
        self.worker=Worker()
        self.pad=Keyboard()
        self.writer=Job()
        self.nets=[]
        self.notice=''
        self.secret=''
        self.open()

    def scan(self,action='scan'):
        self.page='wifi'
        self.row=0
        self.nets=[]
        if not self.worker.busy:
            self.notice='正在扫描附近网络…'
            self.worker.start(action)

    def poll(self):
        result=self.worker.poll()
        if not result:return False
        action,self.notice,nets=result
        if nets is not None:
            self.nets=nets
            self.row=0
        if action=='connect':
            self.note=self.notice
            if self.page=='wifi':self.scan()
        return True

    def draw(self,u):
        tx,rect=u.tx,u.rect
        def title(name,right):
            tx(26,94,name,26,u.fg)
            tx(614,94,right,18,u.mint,'r',320)
        def item(j,left,right,on,h=54):
            y=120+flow(5,1,592,h,0,7)[j][1]
            rect(24,y,592,h,u.mint if on else u.panel,10)
            tx(43,y+h//2,left,21,u.bg if on else u.fg,width=339)
            tx(596,y+h//2,right,18,u.bg if on else u.mint,'r',206)
        if self.page=='main':return self.home(u)
        if self.page in ('info','ask','test','colors'):return self.extra(u)
        if self.page=='wifi':
            title('Wi-Fi 网络',self.notice)
            top=max(0,min(self.row-2,len(self.nets)-5))
            for j,ap in enumerate(self.nets[top:top+5]):
                item(j,ap.name,('已连接' if ap.active else '已保存' if ap.saved else ap.security)+'   %d%%'%ap.signal,self.row==j+top,49)
            if not self.nets:tx(320,250,self.notice,21,u.muted,'m')
            tx(27,414,self.note or ('%d / %d   ·   选择网络后按 A'% (self.row+1,len(self.nets)) if self.nets else ''),17,u.mint)
            return 'A 选择    Y 刷新    X 重输密码    L2/R2 翻页    B 返回'
        if self.page=='password':
            title('输入密码',self.ap.name)
            rect(24,121,592,45,u.panel,8)
            tx(40,143,'*'*min(30,len(self.secret)),22,u.fg)
            tx(596,143,'%d / 63'%len(self.secret),17,u.mint,'r')
            for j,ch in enumerate(PAGES[self.bank]):
                x,y,w,h=key_boxes(PAGES[self.bank],588,202,6,6)[j];x+=24;y+=178
                on=j==self.k
                rect(x,y,w,h,u.mint if on else u.panel,7)
                tx(x+w//2,y+h//2,ch if ch!=' ' else '空格',22,u.bg if on else u.fg,'m')
            tx(28,406,self.note or '至少 8 位   ·   SELECT 切换小写、大写、符号',18,u.muted)
            return 'A 输入     X 删除     SELECT 切换     START 完成     B 取消'
        shutdown=self.page=='shutdown'
        title('电源' if shutdown else '连接网络','')
        tx(320,195,'要安全关机吗？' if shutdown else self.ap.name,27,u.fg,'m',550)
        tx(320,255,'确认后将同步数据并关机' if shutdown else '将切换无线连接，成功后由系统保存',19,u.muted,'m')
        tx(320,313,'A  确认关机' if shutdown else 'A  确认连接',22,u.mint,'m')
        if not shutdown and (lib.spaced(self.ap.ssid) or lib.spaced(self.secret.encode())):
            tx(320,370,'网络名或密码首尾有空格，将原样保留',18,u.mint,'m')
        return 'B 取消'

    def key(self,u,k):
        if self.writer.busy:return
        if self.page=='shutdown':
            if k=='a':return 'shutdown'
            if k=='b':return 'close'
            return
        if self.page=='wifi' and self.worker.action=='connect':return
        if self.page in ('main','info','ask','test','colors'):return self.select(u,k)
        elif self.page=='wifi':
            if k in ('b','start'):self.worker.cancel_scan();self.page='main';self.note='';return
            if self.worker.busy:return
            if k=='y':self.note='';self.scan();return
            if not self.nets:
                if k=='a':self.scan('enable' if self.notice.startswith('无线已关闭') else 'scan')
                return
            self.row=lib.wrap(self.row+dict(up=-1,down=1,l2=-5,r2=5).get(k,0),len(self.nets))
            self.note=''
            if k not in ('a','x'):return
            ap=self.ap=self.nets[self.row]
            if ap.active:self.note='当前网络已连接';return
            if ap.security=='开放' or (ap.saved and k=='a'):self.page='confirm'
            elif ap.security=='其他':self.note='此加密方式请从原厂菜单设置'
            else:
                self.secret=''
                self.bank=self.k=0
                self.page='password'
        elif self.page=='password':
            chars=PAGES[self.bank]
            self.note=''
            if k=='b':self.secret='';self.page='wifi'
            elif k=='start':
                if len(self.secret)>=8:self.page='confirm'
                else:self.note='密码至少需要 8 位'
            elif k=='x':self.secret=edit(self.secret,None,63)
            elif k=='select':self.bank=(self.bank+1)%len(PAGES);self.k=0
            elif k=='a':self.secret=edit(self.secret,chars[self.k],63)
            else:self.k=self.pad.move(chars,self.k,k)
        elif k in ('a','b'):
            if k=='a':
                self.notice='正在连接…'
                self.worker.start('connect',self.ap,self.secret)
                self.nets=[]
            self.secret=''
            self.page='wifi'
