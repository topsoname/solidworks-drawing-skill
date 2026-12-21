param($Sw,$Session,[string]$OutputRoot,$Payload)
$ErrorActionPreference="Stop"
if(!$Session -or !$Payload.program -or $Payload.program -notmatch '^[a-zA-Z0-9_-]+$'){throw 'Expected one job'}
if($Session.desktop -notmatch '^SW2021_' -or $Session.workroot -ne $OutputRoot){throw "Mismatched SW instance"}
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;
public static class ReviewRelay{
 [DllImport("ole32.dll",PreserveSig=false)]static extern void CreateStreamOnHGlobal(IntPtr h,[MarshalAs(UnmanagedType.Bool)]bool del,out IStream stream);
 [DllImport("ole32.dll",PreserveSig=false)]static extern void CoMarshalInterface(IStream stream,ref Guid iid,IntPtr unk,int context,IntPtr ctx,int flags);
 public static string MarshalApplication(object sw){
   var iid=new Guid("00020400-0000-0000-C000-000000000046");
   IStream stream;CreateStreamOnHGlobal(IntPtr.Zero,true,out stream);
   IntPtr ptr=Marshal.GetIUnknownForObject(sw);
   try{
    CoMarshalInterface(stream,ref iid,ptr,0,IntPtr.Zero,0);
    System.Runtime.InteropServices.ComTypes.STATSTG ss;stream.Stat(out ss,1);
    byte[] x=new byte[(int)ss.cbSize];stream.Seek(0,0,IntPtr.Zero);stream.Read(x,x.Length,IntPtr.Zero);
    return Convert.ToBase64String(x);
   }finally{Marshal.Release(ptr);Marshal.ReleaseComObject(stream);}
 }
}
'@

if ($Payload.program -cnotmatch '^(turret_job|sample|audit|assembly|register|inspect|views)-[a-f0-9]{32}$') {throw 'Unknown task'}
$settings=Get-Content -LiteralPath (Join-Path $OutputRoot 'scripts\interpreter.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if ($settings.home -ne $Payload.source) {throw 'Changed workspace'}
$env:SW_PROCESS_HOME=$settings.home
$env:PYTHONUTF8="1"
$env:PYTHONDONTWRITEBYTECODE="1"
$env:REVIEW_ROOT=$OutputRoot
$env:REVIEW_PID=$Session.pid
$env:REVIEW_COM=[ReviewRelay]::MarshalApplication($Sw)
$report=Join-Path $OutputRoot 'task-out.txt'
$errorreport=Join-Path $OutputRoot 'task-err.txt'
$start=[System.Diagnostics.ProcessStartInfo]::new()
$start.FileName=$settings.python
$start.Arguments='-B -X utf8 -u "' + $settings.entry + '" ' + $Payload.program
$start.UseShellExecute=$false
$start.WorkingDirectory=$OutputRoot
$start.CreateNoWindow=$true
$start.RedirectStandardOutput=$true
$start.RedirectStandardError=$true
$start.StandardOutputEncoding=[Text.Encoding]::UTF8
$start.StandardErrorEncoding=[Text.Encoding]::UTF8
$proc=[Diagnostics.Process]::Start($start)
Remove-Item -LiteralPath Env:REVIEW_COM
$stdout=$proc.StandardOutput.ReadToEndAsync()
$stderr=$proc.StandardError.ReadToEndAsync()
$proc.WaitForExit()
[IO.File]::WriteAllText($report,$stdout.Result)
[IO.File]::WriteAllText($errorreport,$stderr.Result)
if ($proc.ExitCode -ne 0) {throw "CAD worker returned $($proc.ExitCode). Check task-err.txt."}
