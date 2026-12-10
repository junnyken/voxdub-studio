$ErrorActionPreference = 'Stop'
New-Item -ItemType Directory -Force -Path release-evidence | Out-Null
$chocoRoot = $env:ChocolateyInstall
if (-not $chocoRoot -or -not [IO.Path]::IsPathFullyQualified($chocoRoot)) { throw 'Missing absolute Chocolatey root' }
$toolsRoot = Join-Path $chocoRoot 'lib/ffmpeg/tools'
if (-not (Test-Path -LiteralPath $toolsRoot -PathType Container)) { throw 'Missing installed ffmpeg tools' }
$toolsRoot = (Resolve-Path -LiteralPath $toolsRoot).Path
$preferred = Join-Path $toolsRoot 'ffmpeg/bin'
if ((Test-Path -LiteralPath (Join-Path $preferred 'ffmpeg.exe') -PathType Leaf) -and
    (Test-Path -LiteralPath (Join-Path $preferred 'ffprobe.exe') -PathType Leaf)) {
  $candidates = @((Get-Item -LiteralPath $preferred))
} else {
  $candidates = @(Get-ChildItem -LiteralPath $toolsRoot -Filter ffmpeg.exe -File -Recurse |
    Where-Object { Test-Path -LiteralPath (Join-Path $_.DirectoryName 'ffprobe.exe') -PathType Leaf } |
    ForEach-Object { $_.Directory } | Sort-Object FullName -Unique)
}
if ($candidates.Count -ne 1) { throw "Ambiguous installed binary pair: $($candidates.Count)" }
$sourceDir = $candidates[0].FullName
$destination = (Resolve-Path -LiteralPath 'dist/VoxDub').Path
$isolatedCwd = Join-Path $env:RUNNER_TEMP ([guid]::NewGuid().ToString())
New-Item -ItemType Directory -Path $isolatedCwd -ErrorAction Stop | Out-Null
function Test-ToolVersion([string]$binary, [string]$workingDirectory, [string]$log) {
  $info = [Diagnostics.ProcessStartInfo]::new()
  $info.FileName = $binary
  $info.ArgumentList.Add('-version')
  $info.WorkingDirectory = $workingDirectory
  $info.UseShellExecute = $false
  $info.RedirectStandardOutput = $true
  $info.RedirectStandardError = $true
  # Installed tools on PATH must not rescue relocated executables.
  $info.Environment['PATH'] = Join-Path $env:SystemRoot 'System32'
  $process = [Diagnostics.Process]::new()
  $process.StartInfo = $info
  try {
    if (-not $process.Start()) { throw "Cannot start $binary" }
    $stdout = $process.StandardOutput.ReadToEndAsync()
    $stderr = $process.StandardError.ReadToEndAsync()
    if (-not $process.WaitForExit(15000)) {
      $process.Kill($true)
      if (-not $process.WaitForExit(5000)) { throw "Cannot stop $binary" }
      throw "Version check timed out: $binary"
    }
    if (-not [Threading.Tasks.Task]::WaitAll([Threading.Tasks.Task[]]@($stdout, $stderr), 5000)) {
      throw "Version output timed out: $binary"
    }
    $output = $stdout.Result + $stderr.Result
    $output | Set-Content -LiteralPath $log
    $toolName = [IO.Path]::GetFileNameWithoutExtension($binary)
    if ($process.ExitCode -ne 0 -or $output -notmatch ('(?m)^' + [regex]::Escape($toolName) + ' version ')) {
      throw "Invalid tool version: $binary (exit $($process.ExitCode))"
    }
  } finally {
    $process.Dispose()
  }
}
# Fail closed: validate both sources before copying either executable.
foreach ($tool in @('ffmpeg', 'ffprobe')) {
  Test-ToolVersion (Join-Path $sourceDir "$tool.exe") $isolatedCwd "release-evidence/$tool-source-version.log"
}
foreach ($tool in @('ffmpeg', 'ffprobe')) {
  Copy-Item -LiteralPath (Join-Path $sourceDir "$tool.exe") -Destination $destination -ErrorAction Stop
}
# Preserve sibling DLLs for dynamic builds (static packages need none).
Get-ChildItem -LiteralPath $sourceDir -Filter '*.dll' -File | ForEach-Object {
  Copy-Item -LiteralPath $_.FullName -Destination $destination -ErrorAction Stop
}
foreach ($tool in @('ffmpeg', 'ffprobe')) {
  Test-ToolVersion (Join-Path $destination "$tool.exe") $isolatedCwd "release-evidence/$tool-copied-version.log"
}
