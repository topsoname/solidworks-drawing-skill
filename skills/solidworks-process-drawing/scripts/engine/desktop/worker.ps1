param([Parameter(Mandatory=$true)][string]$RequestFile)
$ErrorActionPreference='Stop'
$request=Get-Content -LiteralPath $RequestFile -Encoding UTF8 -Raw|ConvertFrom-Json
$result=[ordered]@{ok=$false;operation=$request.operation;time=(Get-Date).ToString('o');startup=$false;documents=@();error=$null}
try{
 Add-Type -Path $request.interop
 Add-Type -Path "$PSScriptRoot/SwBinding.cs" -ReferencedAssemblies @($request.interop,"System.dll","System.Core.dll")
 $session=$request.session
 $sw=[BrokerSwBinding]::Bind($session.pid,[long]$session.creation_filetime,$session.exe)
 $result.rot="SolidWorks_PID_$($session.pid)"
 $result.start_utc=(Get-Process -Id $session.pid).StartTime.ToUniversalTime().ToString('o')
 $result.startup=[BrokerSwBinding]::Ready($sw)
 if($request.operation -eq 'initialize'){[BrokerSwBinding]::Show($sw)}
 if($request.operation -eq 'run'){
  if(!$result.startup){throw 'Startup not completed; no task executed'}
  $outputRoot=$request.workroot
  $context=[pscustomobject]@{pid=$session.pid;start_utc=$result.start_utc;creation_filetime=$session.creation_filetime;exe=$session.exe;rot=$result.rot;desktop=$request.desktop;workroot=$outputRoot;lease_id=$request.lease_id}
  $context|ConvertTo-Json -Depth 8|Set-Content -Encoding utf8 -LiteralPath $request.binding_file
  & $request.script -Sw $sw -Session $context -OutputRoot $outputRoot -Payload $request.payload *> $request.log_file
  if(!$?){throw 'Task returned an unsuccessful status'}
 }
 if($request.operation -eq 'release'){[BrokerSwBinding]::CloseSavedOwned($sw,$request.workroot)}
 if($request.operation -eq 'shutdown'){[BrokerSwBinding]::ExitEmpty($sw)}else{$result.documents=@([BrokerSwBinding]::Documents($sw));$result.startup=[BrokerSwBinding]::Ready($sw)}
 if(!$result.startup){$result.windows=@([BrokerSwBinding]::DiagnosticWindows($session.pid))}
 $result.ok=$true
}catch{
 $result.error=$_.Exception.ToString()
 if($null -ne $sw){try{$result.documents=@([BrokerSwBinding]::Documents($sw))}catch{$result.document_query_error=$_.Exception.Message}}
}
$temp=$request.result_file+'.tmp'
$result|ConvertTo-Json -Depth 10|Set-Content -Encoding utf8 -LiteralPath $temp
Move-Item -LiteralPath $temp -Destination $request.result_file -Force
