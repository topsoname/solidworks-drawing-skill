"""Windows process/desktop resource operations; no UI input or desktop switching."""
import ctypes as c,ctypes.wintypes as w,os,subprocess,time,sys
from pathlib import Path

class STARTUPINFO(c.Structure):
    _fields_=[('cb',w.DWORD),('reserved',w.LPWSTR),('desktop',w.LPWSTR),('title',w.LPWSTR),('x',w.DWORD),('y',w.DWORD),('width',w.DWORD),('height',w.DWORD),('xc',w.DWORD),('yc',w.DWORD),('fill',w.DWORD),('flags',w.DWORD),('show',w.WORD),('reserved2',w.WORD),('data2',c.c_void_p),('stdin',w.HANDLE),('stdout',w.HANDLE),('stderr',w.HANDLE)]
class PROCESSINFO(c.Structure):
    _fields_=[('process',w.HANDLE),('thread',w.HANDLE),('pid',w.DWORD),('tid',w.DWORD)]
class MEMORY(c.Structure):
    _fields_=[('length',w.DWORD),('load',w.DWORD)]+[(n,c.c_ulonglong)for n in ['total_phys','avail_phys','total_page','avail_page','total_virtual','avail_virtual','avail_extended']]

def canonical(p):return os.path.normcase(os.path.realpath(p))

class Windows:
    def __init__(self):
        self.u=c.WinDLL('user32',use_last_error=True);self.k=c.WinDLL('kernel32',use_last_error=True);self.handles={}
        self.u.CreateDesktopExW.argtypes=[w.LPCWSTR,c.c_void_p,c.c_void_p,w.DWORD,w.DWORD,c.c_void_p,w.ULONG,c.c_void_p];self.u.CreateDesktopExW.restype=w.HANDLE
        self.u.OpenDesktopW.argtypes=[w.LPCWSTR,w.DWORD,w.BOOL,w.DWORD];self.u.OpenDesktopW.restype=w.HANDLE
        self.u.CloseDesktop.argtypes=[w.HANDLE];self.u.CloseDesktop.restype=w.BOOL
        self.u.GetUserObjectInformationW.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD,c.POINTER(w.DWORD)];self.u.GetUserObjectInformationW.restype=w.BOOL
        self.k.CreateProcessW.argtypes=[w.LPCWSTR,w.LPWSTR,c.c_void_p,c.c_void_p,w.BOOL,w.DWORD,c.c_void_p,w.LPCWSTR,c.POINTER(STARTUPINFO),c.POINTER(PROCESSINFO)];self.k.CreateProcessW.restype=w.BOOL
        self.k.OpenProcess.argtypes=[w.DWORD,w.BOOL,w.DWORD];self.k.OpenProcess.restype=w.HANDLE
        self.k.CloseHandle.argtypes=[w.HANDLE];self.k.GetProcessTimes.argtypes=[w.HANDLE,c.POINTER(w.FILETIME),c.POINTER(w.FILETIME),c.POINTER(w.FILETIME),c.POINTER(w.FILETIME)]
        self.k.GetExitCodeProcess.argtypes=[w.HANDLE,c.POINTER(w.DWORD)];self.k.GetExitCodeProcess.restype=w.BOOL
        self.k.QueryFullProcessImageNameW.argtypes=[w.HANDLE,w.DWORD,w.LPWSTR,c.POINTER(w.DWORD)]
        self.u.GetGuiResources.argtypes=[w.HANDLE,w.DWORD];self.u.GetGuiResources.restype=w.DWORD
        self.k.K32EnumProcesses.argtypes=[c.POINTER(w.DWORD),w.DWORD,c.POINTER(w.DWORD)];self.k.ProcessIdToSessionId.argtypes=[w.DWORD,c.POINTER(w.DWORD)]
        self.k.GlobalMemoryStatusEx.argtypes=[c.POINTER(MEMORY)]
        sid=w.DWORD();self.k.ProcessIdToSessionId(os.getpid(),c.byref(sid));self.session_id=sid.value
    def desktop(self,name,heap,existing=False):
        if not name.startswith('SW2021_')or not name.replace('_','').isalnum():raise ValueError('Invalid managed desktop name')
        if name not in self.handles:
            h=self.u.OpenDesktopW(name,0,False,0x1ff)if existing else self.u.CreateDesktopExW(name,None,None,0,0x1ff,None,heap,None)
            if not h:raise c.WinError(c.get_last_error())
            self.handles[name]=h
        size=w.DWORD();needed=w.DWORD()
        if not self.u.GetUserObjectInformationW(self.handles[name],5,c.byref(size),4,c.byref(needed)):raise c.WinError(c.get_last_error())
        return size.value
    def close_desktop(self,name):
        h=self.handles.pop(name,None)
        if h and not self.u.CloseDesktop(h):raise c.WinError(c.get_last_error())
    def launch(self,desktop,exe,args,cwd,console=False):
        if desktop not in self.handles:raise ValueError('Desktop handle not owned')
        si=STARTUPINFO();si.cb=c.sizeof(si);si.desktop='WinSta0\\'+desktop;si.flags=1;si.show=0
        pi=PROCESSINFO();cmd=c.create_unicode_buffer(subprocess.list2cmdline([str(exe),*map(str,args)]))
        if not self.k.CreateProcessW(str(exe),cmd,None,None,False,0x08000000 if console else 0,None,str(cwd),c.byref(si),c.byref(pi)):raise c.WinError(c.get_last_error())
        self.k.CloseHandle(pi.thread);self.k.CloseHandle(pi.process)
        identity=self.identity(pi.pid)
        if not identity or canonical(identity['exe'])!=canonical(exe):raise RuntimeError('New process identity mismatch')
        return identity
    def identity(self,pid):
        h=self.k.OpenProcess(0x1000,False,int(pid))
        if not h:return None
        try:
            exit_code=w.DWORD()
            if not self.k.GetExitCodeProcess(h,c.byref(exit_code))or exit_code.value!=259:return None
            times=[w.FILETIME()for _ in range(4)]
            if not self.k.GetProcessTimes(h,*map(c.byref,times)):return None
            buf=c.create_unicode_buffer(32768);length=w.DWORD(len(buf))
            if not self.k.QueryFullProcessImageNameW(h,0,buf,c.byref(length)):return None
            return dict(pid=int(pid),creation_filetime=(times[0].dwHighDateTime<<32)|times[0].dwLowDateTime,exe=buf.value)
        finally:self.k.CloseHandle(h)
    def matches(self,identity):
        now=self.identity(identity['pid'])
        return bool(now and now['creation_filetime']==identity['creation_filetime']and canonical(now['exe'])==canonical(identity['exe']))
    def resources(self):
        pids=(w.DWORD*16384)();needed=w.DWORD()
        if not self.k.K32EnumProcesses(pids,c.sizeof(pids),c.byref(needed)):raise c.WinError(c.get_last_error())
        rows={};unreadable=[]
        for pid in pids[:needed.value//4]:
            sid=w.DWORD()
            if not self.k.ProcessIdToSessionId(pid,c.byref(sid))or sid.value!=self.session_id:continue
            h=self.k.OpenProcess(0x400,False,pid)
            if not h:unreadable.append(pid);continue
            try:rows[str(pid)]=dict(gdi=int(self.u.GetGuiResources(h,0)),user=int(self.u.GetGuiResources(h,1)))
            finally:self.k.CloseHandle(h)
        mem=MEMORY();mem.length=c.sizeof(mem)
        if not self.k.GlobalMemoryStatusEx(c.byref(mem)):raise c.WinError(c.get_last_error())
        return dict(time=time.time(),processes=rows,gdi=sum(x['gdi']for x in rows.values()),user=sum(x['user']for x in rows.values()),free_ram_gib=mem.avail_phys/2**30,commit_headroom_gib=mem.avail_page/2**30,unreadable_pids=unreadable,session_id=self.session_id,heap_usage_measured=False)

    def prepare_journal(self,folder):
        """Brief HKCU handoff; preserve value and restore on journal creation/timeout.
        External launches do not share our serialization; record this limitation.
        """
        import winreg,json
        self.restore_journal()
        if getattr(self,'journal',None):raise RuntimeError('JOURNAL_STARTUP_HANDOFF_BUSY; retry acquire after startup')
        folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
        key=r'Software\SolidWorks\SOLIDWORKS 2021\ExtReferences';name='SolidWorks Journal Folders'
        addin_key=r'Software\SolidWorks\AddInsStartup\{0D35F027-B5B8-4346-9777-0B581934E1F8}'
        addin=None
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,addin_key,0,winreg.KEY_QUERY_VALUE|winreg.KEY_SET_VALUE)as a:
                av,ak=winreg.QueryValueEx(a,'')
                if ak==winreg.REG_DWORD:addin=dict(key=addin_key,before=av,kind=ak,temporary=0)
        except FileNotFoundError:pass
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,key,0,winreg.KEY_QUERY_VALUE|winreg.KEY_SET_VALUE)as k:
            try:before,kind=winreg.QueryValueEx(k,name);exists=True
            except FileNotFoundError:before=None;kind=winreg.REG_SZ;exists=False
            record=dict(key=key,name=name,before=before,kind=kind,exists=exists,temporary=str(folder.resolve()),started=time.time(),restored=False,inspection_startup=addin)
            recordfile=folder/'registry-before.json';recordfile.write_text(json.dumps(record,indent=2),encoding='utf-8')
            subprocess.Popen([sys.executable,str(Path(__file__).with_name('journal_guard.py')),str(recordfile),json.dumps(self.identity(os.getpid()))],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=0x08000000,close_fds=True)
            winreg.SetValueEx(k,name,0,winreg.REG_SZ,record['temporary'])
            self.journal=(record,recordfile)
            if addin:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER,addin_key,0,winreg.KEY_SET_VALUE)as a:winreg.SetValueEx(a,'',0,addin['kind'],0)
    def restore_journal(self,force=False):
        import winreg,json
        current=getattr(self,'journal',None)
        if not current:return
        record,f=current
        created=any(Path(record['temporary']).glob('swxJRNL.*'))
        if not force and time.time()-record['started']<45 and (record.get('inspection_startup') or not created):return
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,record['key'],0,winreg.KEY_QUERY_VALUE|winreg.KEY_SET_VALUE)as k:
            try:value,_=winreg.QueryValueEx(k,record['name'])
            except FileNotFoundError:value=None
            if value==record['temporary']:
                if record['exists']:winreg.SetValueEx(k,record['name'],0,record['kind'],record['before'])
                else:winreg.DeleteValue(k,record['name'])
                record['restored']=True
            else:record['restore_conflict']='Value changed externally; not overwritten'
        addin=record.get('inspection_startup')
        if addin:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,addin['key'],0,winreg.KEY_QUERY_VALUE|winreg.KEY_SET_VALUE)as a:
                av,ak=winreg.QueryValueEx(a,'')
                if av==addin['temporary'] and ak==addin['kind']:
                    winreg.SetValueEx(a,'',0,addin['kind'],addin['before']);addin['restored']=True
                else:addin['restore_conflict']='Value changed externally; not overwritten'
        record.update(finished=time.time(),journal_created=created)
        f.write_text(json.dumps(record,indent=2),encoding='utf-8');self.journal=None
