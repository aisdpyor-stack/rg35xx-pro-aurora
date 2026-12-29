"""Use the stock NetworkManager over the system bus. Never log SSIDs or secrets."""
import time, threading, queue, ctypes, ipaddress
from mustard_core import lib
lib.association.argtypes=[ctypes.c_int]*3+[ctypes.c_char_p]
lib.spaced.argtypes=[ctypes.c_char_p]
from dataclasses import dataclass

NM='org.freedesktop.NetworkManager'
ROOT='/org/freedesktop/NetworkManager'
WIFI='802-11-wireless'
SEC=WIFI+'-security'
PROPS='org.freedesktop.DBus.Properties'

@dataclass(frozen=True)
class Network:
    ssid: bytes
    security: str
    signal: int
    path: str
    saved: str
    active: bool

    @property
    def name(self):
        return ''.join(c if c.isprintable() else '?' for c in self.ssid.decode('utf8','replace'))

def security(p):
    flags=p['WpaFlags']|p['RsnFlags']
    if flags&0x100:return 'WPA'
    if flags&0x400:return 'WPA3'
    return '其他' if flags or p['Flags']&1 else '开放'

class Manager:
    def __init__(self):
        import dbus
        self.dbus=dbus
        self.bus=dbus.SystemBus(private=True)
        self.manager=self.interface(ROOT)
        self.dev=self.manager.GetDeviceByIpIface('wlan0')
        self.radio=self.interface(self.dev,'.Device.Wireless')

    def interface(self,path,part=''):
        return self.dbus.Interface(self.bus.get_object(NM,path,introspect=False),NM+part)

    def prop(self,path,part,key):
        return self.bus.get_object(NM,path,introspect=False).Get(NM+part,key,dbus_interface=PROPS,timeout=4)

    def enable(self,cancel):
        self.bus.get_object(NM,ROOT).Set(NM,'WirelessEnabled',self.dbus.Boolean(True),dbus_interface=PROPS)
        time.sleep(1.5)
        return self.scan(cancel)

    def scan(self,cancel):
        if cancel.is_set():return '',[]
        if not self.prop(ROOT,'','WirelessEnabled'):return '无线已关闭，按 A 开启',[]
        prev=self.prop(self.dev,'.Device.Wireless','LastScan')
        try:
            self.radio.RequestScan(self.dbus.Dictionary({},signature='sv'),timeout=4)
            for _ in range(24):
                if cancel.wait(.22):return '',[]
                if self.prop(self.dev,'.Device.Wireless','LastScan')!=prev:break
        except self.dbus.DBusException:
            pass  # NetworkManager may rate-limit consecutive requests.
        profiles={}
        for path in self.interface(ROOT+'/Settings','.Settings').ListConnections(timeout=4):
            if cancel.is_set():return '',[]
            try:
                conf=self.interface(path,'.Settings.Connection').GetSettings(timeout=4)
                if WIFI not in conf:continue
                sec=conf.get(SEC,{}).get('key-mgmt','')
                kind={'':'开放','wpa-psk':'WPA','sae':'WPA3'}.get(sec,'其他')
                profiles[bytes(conf[WIFI]['ssid']),kind]=path
            except (KeyError,self.dbus.DBusException):continue
        active=self.prop(self.dev,'.Device.Wireless','ActiveAccessPoint')
        result={}
        for path in self.radio.GetAllAccessPoints(timeout=4):
            if cancel.is_set():return '',[]
            try:
                p=self.bus.get_object(NM,path,introspect=False).GetAll(NM+'.AccessPoint',dbus_interface=PROPS,timeout=4)
                ssid=bytes(p['Ssid'])
                if not ssid:continue
                key=ssid,security(p)
                ap=Network(*key,int(p['Strength']),path,profiles.get(key,''),path==active)
                old=result.get(key)
                if not old or (ap.active,ap.signal)>(old.active,old.signal):result[key]=ap
            except self.dbus.DBusException:continue
        nets=sorted(result.values(),key=lambda ap:(ap.active,ap.signal),reverse=True)
        return ('可用网络  %d'%len(nets) if nets else '未找到网络，按 Y 重试'),nets

    def address(self,active):
        for version in (4,6):
            cfg='IP%dConfig'%version
            path=self.prop(active,'.Connection.Active','Ip%dConfig'%version)
            if not path or path=='/':continue
            for item in self.prop(path,'.'+cfg,'AddressData'):
                try:ip=ipaddress.ip_address(str(item['address']))
                except (ValueError,KeyError):continue
                if not (ip.is_unspecified or ip.is_loopback or ip.is_link_local):return str(ip).encode()
        return b''

    def connect(self,ap,secret):
        # Only called after explicit confirmation. Roll back on failed association.
        if self.prop(self.dev,'.Device.Wireless','ActiveAccessPoint')==ap.path:
            return '当前网络已连接',None
        previous=self.prop(self.dev,'.Device','ActiveConnection')
        old=self.prop(previous,'.Connection.Active','Connection') if previous!='/' else None
        profile=None
        active=None
        try:
            if ap.saved and not secret:
                active=self.manager.ActivateConnection(self.dbus.ObjectPath(ap.saved),self.dev,self.dbus.ObjectPath(ap.path))
            else:
                config={WIFI:{'ssid':self.dbus.ByteArray(ap.ssid)}}
                if ap.security!='开放':
                    if not 8<=len(secret)<=63 or ap.security not in ('WPA','WPA3'):return '请检查密码格式',None
                    config[SEC]={'key-mgmt':'sae' if ap.security=='WPA3' else 'wpa-psk','psk':secret}
                profile,active,_=self.manager.AddAndActivateConnection2(
                    self.dbus.Dictionary(config,signature='sa{sv}'),self.dev,self.dbus.ObjectPath(ap.path),
                    self.dbus.Dictionary({'persist':'memory'},signature='sv'))
            deadline=time.monotonic()+25
            for tick in range(122):
                time.sleep(.2)
                state=self.prop(active,'.Connection.Active','State')
                owner=state==2 and self.prop(self.dev,'.Device','ActiveConnection')==active
                ip=self.address(active) if owner else b''
                decision=lib.association(tick==0,state,owner,ip)
                if decision>0:
                    if profile:
                        try:
                            self.interface(profile,'.Settings.Connection').Save()
                            if self.prop(profile,'.Settings.Connection','Unsaved'):return '已连接，仅本次有效',None
                        except self.dbus.DBusException:return '已连接，仅本次有效',None
                    return '已连接并保存',None
                if decision<0 or time.monotonic()>=deadline:break
        except self.dbus.DBusException:pass
        if profile:
            try:self.interface(profile,'.Settings.Connection').Delete()
            except self.dbus.DBusException:pass
        # A separate NetworkManager client may have connected elsewhere by now.
        if old and self.prop(self.dev,'.Device','ActiveConnection') in ('/',active):
            self.manager.ActivateConnection(old,self.dev,self.dbus.ObjectPath('/'))
        return '连接失败，请检查密码',None

class Worker:
    def __init__(self):
        self.cancel=None
        self.results=queue.Queue()
        self.action=None
        self.busy=False

    def start(self,action,*args):
        if self.busy:return
        cancel=self.cancel=threading.Event()
        if action!='connect':lib.scan_state(1)
        self.busy=True
        self.action=action
        def work():
            try:
                manager=Manager()
                try:result=manager.connect(*args) if action=='connect' else getattr(manager,action)(cancel)
                finally:manager.bus.close()
            except Exception:
                result='操作失败，请检查无线服务',None
            if not cancel.is_set():self.results.put((cancel,action,*result))
        threading.Thread(target=work,daemon=action!='connect').start()

    def cancel_scan(self):
        if self.action in ('scan','enable'):
            self.cancel.set()
            lib.scan_state(-1)
            self.action=None
            self.busy=False

    def poll(self):
        if self.action in ('scan','enable') and lib.scan_state(0)<0:
            self.cancel_scan()
            return ('scan','扫描超时，按 Y 重试',[])
        while True:
            try:ticket,*result=self.results.get_nowait()
            except queue.Empty:return
            if ticket is self.cancel and not ticket.is_set():break
        if self.action!='connect':lib.scan_state(2)
        self.busy=False
        self.action=None
        return tuple(result)
