[CmdletBinding()]
param([string]$CoreConsole, [switch]$Portable, [switch]$FullPackage)
$ErrorActionPreference = 'Stop'
$skill = Split-Path -Parent $PSScriptRoot
$index = Get-Content -LiteralPath (Join-Path $skill 'resources.json') -Raw -Encoding UTF8 | ConvertFrom-Json
if (!$FullPackage -and !(Test-Path -LiteralPath (Join-Path $skill 'assets'))) { $Portable = $true }
$items = @($index.core)
if (!$Portable) { $items += @($index.personal.PSObject.Properties.Name) }
foreach ($relative in $items) {
    if ([IO.Path]::IsPathRooted($relative) -or $relative -match '(^|[\\/])\.\.([\\/]|$)') {
        throw "资源路径超出包目录 $relative"
    }
    if ($relative -match '(^|/)local(/|$)' -or $relative.Contains('\') -or ($Portable -and $relative.StartsWith('assets/'))) {
        throw "不能分发此路径 $relative"
    }
    $file = Join-Path $skill $relative
    if (!(Test-Path -LiteralPath $file -PathType Leaf)) { throw "缺少资源 $relative" }
    $item = Get-Item -LiteralPath $file -Force
    if (!$item.Length -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "资源为空或为链接 $relative"
    }
    $parent = $item.Directory
    while ($parent -and $parent.FullName -ne $skill) {
        if ($parent.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "资源目录含链接 $relative" }
        $parent = $parent.Parent
    }
    $known = $index.personal.PSObject.Properties[$relative]
    if ($known -and (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $known.Value) {
        throw "个人资源 SHA256 不符 $relative"
    }
}
Write-Output "已检查技能资源 $($items.Count) 项。"
if (!$Portable) { Write-Output '个人图框和样图 SHA256 一致。' }
if (!$Portable -and $env:OS -eq 'Windows_NT') {
    $keys = @('HKLM:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts',
              'HKCU:\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts')
    $fontFiles = foreach ($key in $keys) {
        if (!(Test-Path -LiteralPath $key)) { continue }
        foreach ($entry in (Get-ItemProperty -LiteralPath $key).PSObject.Properties) {
            if ($entry.Name -notmatch 'HYSWLongFangSong|汉仪长仿宋体') { continue }
            $fontName = [Environment]::ExpandEnvironmentVariables([string]$entry.Value)
            if ([IO.Path]::IsPathRooted($fontName)) {
                $fontName
            } else {
                Join-Path "$env:WINDIR\Fonts" $fontName
                Join-Path "$env:LOCALAPPDATA\Microsoft\Windows\Fonts" $fontName
            }
        }
    }
    $found = @($fontFiles | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Sort-Object -Unique)
    if (!$found.Count) { Write-Warning '未发现已注册的汉仪长仿宋体，个人版定稿前需核实实际字体。' }
    foreach ($font in $found) {
        Write-Output "长仿宋候选 $font"
        if ((Get-FileHash -LiteralPath $font).Hash -ne '2906A5F79B73256E0CC947860C3293A03878B25B7CDE3CFB1D40472EC7112A70') {
            Write-Warning '字体版本与样图不同，请复核字符宽度和打印效果。'
        }
    }
}
if ($CoreConsole) {
    if (!(Test-Path -LiteralPath $CoreConsole -PathType Leaf)) { throw '请核对 -CoreConsole 路径。' }
    Write-Output "指定的 AutoCAD 控制台 $CoreConsole"
} elseif ($env:OS -eq 'Windows_NT') {
    $installs = @(Get-ChildItem -Path "$env:ProgramFiles\Autodesk\AutoCAD *\accoreconsole.exe" -File -ErrorAction SilentlyContinue)
    if (!$installs.Count) { Write-Warning '默认位置未发现 AutoCAD 控制台。仅原生 DWG 流程需要兼容引擎。' }
    $installs | ForEach-Object { Write-Output "AutoCAD 控制台 $($_.FullName)" }
}
foreach ($command in @('FreeCADCmd', 'blender', 'kicad-cli', 'openscad', 'librecad', 'qcad', 'qelectrotech')) {
    $app = Get-Command -Name $command -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($app) { Write-Output "$command  $($app.Source)" }
}
Write-Output '仅检查文件和工具位置。可另运行 python scripts/check.py --json 查看跨平台工具和可选依赖。'
