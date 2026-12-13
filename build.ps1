param([string]$MaxSdk = $env:MAX_SDK_BASE)
$ErrorActionPreference = 'Stop'
if (!$MaxSdk) { $MaxSdk = Join-Path $PSScriptRoot 'max-sdk-base' }
$max = (Resolve-Path -LiteralPath "$MaxSdk\c74support\max-includes").Path
$msp = (Resolve-Path -LiteralPath "$MaxSdk\c74support\msp-includes").Path
if ($env:VSCMD_ARG_TGT_ARCH -ne 'x64') {
    $vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
    $vs = & $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
    if (!$vs) { throw 'Install Visual Studio Build Tools with Desktop development with C++.' }
    Import-Module "$vs\Common7\Tools\Microsoft.VisualStudio.DevShell.dll"
    Enter-VsDevShell -VsInstallPath $vs -SkipAutomaticLocation -DevCmdArguments '-arch=x64 -host_arch=x64'
}
$build = (New-Item -ItemType Directory -Force "$PSScriptRoot\build").FullName
$dist = (New-Item -ItemType Directory -Force "$PSScriptRoot\dist").FullName
& cl.exe /nologo /std:c++17 /EHsc /O2 /MT /LD /utf-8 "/I$max" "/I$msp" "/Fo$build\tap.obj" "$PSScriptRoot\tap.cpp" /link /Brepro "/OUT:$dist\lyaudiotap~.mxe64" "/IMPLIB:$build\tap.lib" "$max\x64\MaxAPI.lib" "$msp\x64\MaxAudio.lib"
if ($LASTEXITCODE) { throw 'Max external build failed' }
& node "$PSScriptRoot\device.cjs"
if ($LASTEXITCODE) { throw 'Device build failed' }
