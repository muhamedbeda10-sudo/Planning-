# Portable Node.js LTS for the ATC app (no install, no admin): official zip from nodejs.org, SHA256 checked,
# unpacked to E:\CL\97_App\tools\node. Run:  powershell -ExecutionPolicy Bypass -File E:\CL\97_App\tools\get_node.ps1
$ErrorActionPreference = 'Stop'
$v = 'v26.14.0'
$sha = '3a86e25cddbf8d669289f91130c59ba6b0d4a0f4726a5a1d85f26ea50806920c'
$d = Split-Path -Parent $MyInvocation.MyCommand.Path
$z = Join-Path $d "node-$v-win-x64.zip"
Write-Host "Downloading Node.js $v ..."
Invoke-WebRequest "https://nodejs.org/dist/$v/node-$v-win-x64.zip" -OutFile $z -UseBasicParsing
$h = (Get-FileHash $z -Algorithm SHA256).Hash.ToLower()
if ($h -ne $sha) { Remove-Item $z; throw "Checksum mismatch ($h). Nothing was installed." }
Expand-Archive $z $d -Force
Remove-Item $z
if (Test-Path (Join-Path $d 'node')) { Remove-Item -Recurse -Force (Join-Path $d 'node') }
Rename-Item (Join-Path $d "node-$v-win-x64") 'node'
Write-Host ("Node " + (& (Join-Path $d 'node\node.exe') -v) + " ready in " + (Join-Path $d 'node'))
