"""仅回收本轮已正常退出的独立桌面留下的资源监视器，不改软件设置。"""
from pathlib import Path
import json
import os
import subprocess


# 子进程的句柄、文件、创建时间、会话、父进程及启动参数必须全部吻合。
# 在 CAD 正常退出以前从不结束监视器，不按名称批量清理。
_COMMAND = r"""
$ErrorActionPreference='Stop'
$k=$env:TURRET_WATCH | ConvertFrom-Json
$folder=Split-Path -Parent $k.exe
$mon=Join-Path $folder 'sldProcMon.exe'
$me=(Get-Process -Id $PID).SessionId
$parent=Get-Process -Id $k.parent -ErrorAction SilentlyContinue
if($k.phase -eq 'enroll'){
 if(!$parent -or $parent.Path -ne $k.exe -or $parent.SessionId -ne $me -or
    $parent.StartTime.ToFileTimeUtc().ToString() -ne $k.started){return}
}else{
 # 调度器会先返回 released，随后 SOLIDWORKS 才真正退出。只等待登记的原进程。
 if($parent){
  if($parent.Path -ne $k.exe -or $parent.StartTime.ToFileTimeUtc().ToString() -ne $k.started -or
     $parent.SessionId -ne $me -or !$parent.WaitForExit(55000)){return}
 }
 $guard=Get-Process -Id $k.child -ErrorAction SilentlyContinue
 if(!$guard){'gone';return}
 if($guard.ProcessName -ne 'sldProcMon' -or $guard.StartTime.ToFileTimeUtc().ToString() -ne $k.born){return}
 if($guard.WaitForExit(1500)){'gone';return}
}
$query="Name='sldProcMon.exe' AND ParentProcessId="+[int]$k.parent
$children=@(Get-CimInstance Win32_Process -Filter $query)
if($children.Count -ne 1){return}
$row=$children[0]
$proc=Get-Process -Id $row.ProcessId -ErrorAction SilentlyContinue
if(!$proc){return}
$h=$proc.Handle
$when=$proc.StartTime.ToFileTimeUtc()
if($row.SessionId -ne $me -or $proc.SessionId -ne $me -or $proc.Path -ne $mon -or $row.ExecutablePath -ne $mon -or
   $when -lt [long]$k.started -or $when-[long]$k.started -gt 600000000 -or
   (Invoke-CimMethod -InputObject $row -MethodName GetOwnerSid).Sid -ne [Security.Principal.WindowsIdentity]::GetCurrent().User.Value){return}
$pattern='^"?'+[regex]::Escape($mon)+'"?\s+--ppid='+[int]$k.parent+'\s+--sid=(\d{14}_29\.\d+\.\d+\.\d+)$'
if($row.CommandLine -notmatch $pattern){return}
$token=$Matches[1]
if($k.phase -eq 'enroll'){
 if($parent.HasExited){return}
 [pscustomobject]@{child=$proc.Id;born=$when.ToString();sid=$token}|ConvertTo-Json -Compress
}elseif($k.phase -eq 'retire' -and $proc.Id -eq $k.child -and $when.ToString() -eq $k.born -and
        $token -eq $k.sid -and !$proc.HasExited -and $proc.MainWindowHandle -eq 0){
 if(Get-Process -Id $k.parent -ErrorAction SilentlyContinue){return}
 $proc.Kill()
 if($proc.WaitForExit(3000)){'retired'}
}
"""


def _run(args,command=_COMMAND):
    if os.name!='nt':return ''
    env=dict(os.environ,TURRET_WATCH=json.dumps(args,ensure_ascii=False))
    proc=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',command],
             env=env,capture_output=True,timeout=70 if args.get('phase')=='retire' else 15,creationflags=0x08000000)
    return proc.stdout.decode('ascii').strip() if proc.returncode==0 else ''


def observe(session_file,lease,host):
    try:
        session=json.loads(Path(session_file).read_text(encoding='utf-8-sig'))
        state=json.loads((Path(lease['broker_root'])/'state.json').read_text(encoding='utf-8-sig'))
        own=[s for s in state['sessions'].values()if s.get('lease_id')==lease.get('lease_id')]
        if (not lease.get('lease_id') or len(own)!=1 or session['desktop']!=own[0]['desktop']
            or not session['desktop'].startswith('SW2021_') or Path(session['exe'])!=Path(host)
            or int(session['pid'])<=0 or not Path(host).is_file()
            or Path(session_file).parent.parent.resolve()!=Path(lease['workroot']).resolve()
            or session.get('lease_id',lease['lease_id'])!=lease['lease_id']
            or any(own[0]['process'][k]!=session[k] for k in ('pid','exe','creation_filetime'))):
            return None
        spec=dict(parent=int(session['pid']),started=str(int(session['creation_filetime'])),exe=str(host))
        match=json.loads(_run(dict(spec,phase='enroll')))
        return dict(spec,child=int(match['child']),born=str(int(match['born'])),sid=match['sid'],
                    lease_id=lease['lease_id'])
    except (OSError,subprocess.SubprocessError,ValueError,KeyError,AttributeError,TypeError):
        return None


def retire(ticket,lease,done):
    if not ticket or not lease.get('lease_id') or ticket['lease_id']!=lease['lease_id']:
        return 'unregistered'
    if done.get('lease_state')!='released' and done.get('state')!='closed':
        return 'running'
    try:
        state=_run(dict(ticket,phase='retire'))
        if state in ('gone','retired'):return state
    except (OSError,subprocess.SubprocessError,ValueError,TypeError):
        pass
    return 'preserved'


_ORPHANS=r"""
$ErrorActionPreference='Stop'
$k=$env:TURRET_WATCH|ConvertFrom-Json
$mon=Join-Path (Split-Path -Parent $k.exe) 'sldProcMon.exe'
$me=(Get-Process -Id $PID).SessionId
$owner=[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
$seen=@()
foreach($row in @(Get-CimInstance Win32_Process -Filter "Name='sldProcMon.exe'")){
 if($row.SessionId -ne $me -or $row.ExecutablePath -ne $mon -or $row.ParentProcessId -le 0){continue}
 if(Get-Process -Id $row.ParentProcessId -ErrorAction SilentlyContinue){continue}
 $proc=Get-Process -Id $row.ProcessId -ErrorAction SilentlyContinue
 if(!$proc -or $proc.MainWindowHandle -ne 0 -or $proc.Path -ne $mon -or
    ((Get-Date)-$proc.StartTime).TotalSeconds -lt 90){continue}
 $h=$proc.Handle
 $pattern='^"?'+[regex]::Escape($mon)+'"?\s+--ppid='+$row.ParentProcessId+'\s+--sid=(\d{14})_29\.\d+\.\d+\.\d+$'
 if($row.CommandLine -notmatch $pattern){continue}
 $stamp=[datetime]::ParseExact($Matches[1],'yyyyMMddHHmmss',[Globalization.CultureInfo]::InvariantCulture)
 if([Math]::Abs(($proc.StartTime-$stamp).TotalSeconds) -gt 10 -or
    [Math]::Abs(($proc.StartTime-$row.CreationDate).TotalMilliseconds) -gt 50 -or
    (Invoke-CimMethod -InputObject $row -MethodName GetOwnerSid).Sid -ne $owner){continue}
 $seen+=[pscustomobject]@{process=$proc;parent=$row.ParentProcessId;cmd=$row.CommandLine;before=$proc.CPU}
}
if($seen.Count -gt 0){Start-Sleep -Milliseconds 550}
foreach($n in $seen){
 $proc=$n.process
 if($proc.HasExited -or $proc.CPU-$n.before -lt 0.15){continue}
 $check=Get-CimInstance Win32_Process -Filter ("ProcessId="+$proc.Id)
 if(!$check -or $check.CommandLine -ne $n.cmd -or $check.ParentProcessId -ne $n.parent -or $proc.HasExited){continue}
 if(Get-Process -Id $n.parent -ErrorAction SilentlyContinue){continue}
 $proc.Refresh()
 if($proc.MainWindowHandle -ne 0){continue}
 if($k.phase -eq 'reap'){
  $proc.Kill()
  if(!$proc.WaitForExit(3000)){continue}
 }
 Write-Output $proc.Id
}
"""


def stale(host,*,clean=False):
    """仅同账户同版本、父进程确已消失至少两次、持续耗用 CPU 的无窗口监视器。"""
    host=Path(host)
    if os.name!='nt' or host.name.lower()!='sldworks.exe' or not host.is_file():return []
    try:
        ids=_run(dict(exe=str(host),phase='reap' if clean else 'inspect'),_ORPHANS)
        return [int(pid) for pid in ids.split() if pid.isdigit()]
    except (OSError,subprocess.SubprocessError,ValueError):
        return []
