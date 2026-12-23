# 在独立 PowerShell 进程运行。目标目录必须不存在。
param(
    [Parameter(Mandatory)][string]$Python,
    [Parameter(Mandatory)][string]$Wheels,
    [Parameter(Mandatory)][string]$Cache,
    [Parameter(Mandatory)][string]$Target
)
$ErrorActionPreference = 'Stop'
function Invoke-CheckedTool([string]$Tool, [string[]]$Arguments) {
    & $Tool @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Tool 失败 ($LASTEXITCODE)" }
}
if ((& node -v) -ne 'v24.18.0' -or (& npm.cmd -v) -ne '12.0.0') { throw '请核对 Node 和 npm 版本' }
$root = (Resolve-Path "$PSScriptRoot/../..").Path
$Target = [IO.Path]::GetFullPath($Target)
if ($Target.StartsWith("$root\", [StringComparison]::OrdinalIgnoreCase)) { throw '请选择仓库外目录' }
$Python = (Resolve-Path $Python).Path
$Wheels = (Resolve-Path $Wheels).Path
$env:npm_config_cache = (Resolve-Path $Cache).Path
$env:npm_config_offline = 'true'
$env:XDG_CACHE_HOME = "$Target/cache"
$env:TEMP = $env:TMP = "$Target/tmp"
New-Item -ItemType Directory $Target | Out-Null
New-Item -ItemType Directory "$Target/tmp","$Target/contracts","$Target/engineering" | Out-Null
Copy-Item "$root/contracts/v1" "$Target/contracts" -Recurse
Copy-Item $PSScriptRoot "$Target/engineering" -Recurse
Set-Location "$Target/engineering/ci"
Invoke-CheckedTool $Python @('-I','-c','import sys; assert sys.version_info[:3] == (3,13,17)')
Invoke-CheckedTool $Python @('-I','-m','venv',"$Target/python")
$venv = "$Target/python/Scripts/python.exe"
$flags = @('-I','-S','-B','-X','utf8','offline.py')
Invoke-CheckedTool $venv ($flags + @('install',$Wheels))
Invoke-CheckedTool $venv ($flags + 'check')
Invoke-CheckedTool $venv ($flags + 'test')
Invoke-CheckedTool 'npm.cmd' @('ci','--offline','--ignore-scripts','--no-fund','--no-audit','--no-update-notifier')
Invoke-CheckedTool 'node' @('verify.mjs')
