# Opens Kural on Windows; started by Kural.bat. Nothing needs to be installed first: whatever is missing
# is downloaded into this folder. Options: --setup-only  --all-models  --no-models
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'  # the progress bar makes downloads many times slower
[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
Set-Location -LiteralPath (Split-Path -Parent $PSScriptRoot)
$root = (Get-Location).ProviderPath
$tools = Join-Path $root '.tools'

function Get-Part($name, $version, $sha, $folder) {
  $target = Join-Path $tools $folder
  $mark = Join-Path $target '.version'
  if ((Test-Path -LiteralPath $mark) -and ((Get-Content -LiteralPath $mark -Raw).Trim() -eq $version)) { return }
  Write-Host "Downloading $name $version"
  Get-ChildItem -Path $tools -Filter 'download*' -ErrorAction SilentlyContinue | Remove-Item -Recurse -Force  # left over if an earlier start was interrupted
  $work = Join-Path $tools ('download-' + [Guid]::NewGuid().ToString('N'))
  $unpacked = Join-Path $work 'unpacked'
  New-Item -ItemType Directory -Force -Path $unpacked | Out-Null
  $file = Join-Path $work 'file.tgz'
  for ($try = 1; ; $try++) {
    try { Invoke-WebRequest -UseBasicParsing -Uri "https://registry.npmjs.org/$name/-/$name-$version.tgz" -OutFile $file; break }
    catch { if ($try -ge 3) { throw "Could not download $name. Check the internet connection and try again. $_" }; Start-Sleep -Seconds 2 }
  }
  if ((Get-FileHash -LiteralPath $file -Algorithm SHA512).Hash -ne $sha) { throw "The download of $name is damaged. Try again." }
  & tar -xzf $file -C $unpacked --strip-components 1
  if ($LASTEXITCODE -ne 0) { throw "Could not unpack $name." }
  Set-Content -LiteralPath (Join-Path $unpacked '.version') -Value $version
  if (Test-Path -LiteralPath $target) { Remove-Item -LiteralPath $target -Recurse -Force }
  Move-Item -LiteralPath $unpacked -Destination $target
  Remove-Item -LiteralPath $work -Recurse -Force
}

try {
  if (-not [Environment]::Is64BitOperatingSystem) { throw 'Kural needs 64-bit Windows.' }
  if (-not (Get-Command tar -ErrorAction SilentlyContinue)) { throw 'Kural needs Windows 10 version 1803 or newer.' }
  Get-Part 'node-win-x64' '24.24.0' 'dd95f8e707359b6b53dcdff0048a91d9696c9ab7632572668f1f7d891f0f79811d7f466761d4863d721309a9f19bd7d61bd7c64af8bb61e3de061a2233896abf' 'node'
  Get-Part 'npm' '11.21.3' 'e427fe8c4f9772d6e11ffce338ea970be8adcbb79e73f4e4938425dfcb5feb0fb586da76c183c7984e1cd51d44b370d8db6ec0735e3e48bae5609c2406271b4e' 'npm'
} catch {
  Write-Host "`n$($_.Exception.Message)`n" -ForegroundColor Red
  exit 1
}
$bin = Join-Path (Join-Path $tools 'node') 'bin'
$env:PATH = $bin + [IO.Path]::PathSeparator + $env:PATH
$env:NODE_USE_ENV_PROXY = '1'
$env:KURAL_HOME = $root
& (Join-Path $bin 'node.exe') (Join-Path (Join-Path $root 'scripts') 'start.mjs') @args
exit $LASTEXITCODE
