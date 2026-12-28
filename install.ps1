[CmdletBinding()]
param(
    [string]$SkillsRoot = $(if ($env:CODEX_HOME) {
        Join-Path $env:CODEX_HOME 'skills'
    } else {
        Join-Path $HOME '.codex/skills'
    }),
    [switch]$CheckOnly,
    [switch]$Portable,
    [string]$CoreConsole
)
$ErrorActionPreference = 'Stop'
$name = 'gb-mechanical-drawing'
$source = Join-Path $PSScriptRoot "skills/$name"
& (Join-Path $source 'scripts/check.ps1') -Portable:$Portable -CoreConsole $CoreConsole -FullPackage:(!$Portable)
$index = Get-Content -LiteralPath (Join-Path $source 'resources.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$files = @($index.core)
if (!$Portable) { $files += @($index.personal.PSObject.Properties.Name) }
$SkillsRoot = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($SkillsRoot)
$target = Join-Path $SkillsRoot $name
if (Test-Path -LiteralPath $target) {
    $existing = Get-Item -LiteralPath $target -Force
    if (!$existing.PSIsContainer -or ($existing.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw "保留现有链接或文件 $target"
    }
    $changes = foreach ($relative in $files) {
        $other = Join-Path $target $relative
        $directory = [IO.DirectoryInfo]::new([IO.Path]::GetDirectoryName($other))
        while ($directory -and $directory.FullName -ne $target) {
            if ($directory.Exists -and ($directory.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
                throw "已有目标目录含链接，保留原状 $relative"
            }
            $directory = $directory.Parent
        }
        if (!(Test-Path -LiteralPath $other -PathType Leaf) -or
            ((Get-Item -LiteralPath $other -Force).Attributes -band [IO.FileAttributes]::ReparsePoint) -or
            (Get-FileHash -LiteralPath (Join-Path $source $relative)).Hash -ne (Get-FileHash -LiteralPath $other).Hash) {
            $relative
        }
    }
    if ($Portable -and (Test-Path -LiteralPath (Join-Path $target 'assets'))) {
        $changes = @($changes) + 'assets/'
    }
    if ($changes) { throw "已有同名技能 $target，保留现场。差异文件 $($changes -join '、')" }
    Write-Output "所选文件已安装且一致 $target"
    return
}
if ($CheckOnly) {
    Write-Output "待安装位置 $target（未写入）"
    return
}
$stage = Join-Path $SkillsRoot ('.gb-drawing-' + [guid]::NewGuid().ToString('N'))
[IO.Directory]::CreateDirectory($stage) | Out-Null
try {
    foreach ($relative in $files) {
        $out = Join-Path $stage $relative
        [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($out)) | Out-Null
        [IO.File]::Copy((Join-Path $source $relative), $out, $false)
    }
    [IO.Directory]::Move($stage, $target)
} finally {
    if (Test-Path -LiteralPath $stage) { Remove-Item -LiteralPath $stage -Force -Recurse }
}
Write-Output "已安装 $target，打开新会话调用 $name。"
