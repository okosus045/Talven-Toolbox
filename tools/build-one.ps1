[CmdletBinding()]
param([Parameter(Mandatory=$true)][ValidatePattern('^[A-Za-z0-9._-]+$')][string]$Module,[ValidateSet('build','test')][string]$Mode='build')
$ErrorActionPreference='Stop'
if ($Module -in @('.','..')) { throw 'Invalid module.' }
$root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$tool=Join-Path $root 'toolbox.exe'
if (!(Test-Path -LiteralPath $tool -PathType Leaf)) { throw 'Build toolbox.exe first; see README.' }
$rel=& $tool --root $root path $Module; if ($LASTEXITCODE -ne 0) { throw 'Module not found.' }
$kind=& $tool --root $root kind $Module; if ($LASTEXITCODE -ne 0) { throw 'Invalid module.' }
$src=Join-Path $root $rel
$build=Join-Path (Join-Path $root '.toolbox-build') (Split-Path $src -Leaf)
switch ($kind) {
  'cargo' {
    & cargo $Mode --manifest-path (Join-Path $src 'Cargo.toml') --target-dir $build --offline --locked
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
  }
  'cmake' {
    & cmake -S $src -B $build
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    & cmake --build $build --config Release
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    if ($Mode -eq 'test') { & ctest --test-dir $build --build-config Release --output-on-failure; exit $LASTEXITCODE }
  }
  default { Write-Output "Read $rel/README.md for original requirements. No automatic installation or execution." }
}
