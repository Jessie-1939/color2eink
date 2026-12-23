$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Src  = Join-Path $Root "native\src\super_eink_overlay.cpp"
$OutDir = Join-Path $Root "bin"
$OutExe = Join-Path $OutDir "super_eink_overlay.exe"

if (!(Test-Path $OutDir)) {
    New-Item -ItemType Directory -Path $OutDir | Out-Null
}

$gpp = Get-Command g++ -ErrorAction SilentlyContinue
if ($gpp) {
    Write-Host "[Color2EInk] Building native DX11 overlay with MinGW g++..." -ForegroundColor Cyan
    & $gpp.Source -O3 -std=c++17 -Wall -Wextra -Wno-unused-parameter `
        $Src -o $OutExe `
        -ld3d11 -ldxgi -luser32 -lgdi32 -lshell32 -lwinmm `
        -static-libgcc -static-libstdc++
    if ($LASTEXITCODE -ne 0) {
        throw "g++ build failed with exit code $LASTEXITCODE"
    }
    Write-Host "[Color2EInk] Build succeeded: $OutExe" -ForegroundColor Green
    exit 0
}

$cl = Get-Command cl.exe -ErrorAction SilentlyContinue
if ($cl) {
    Write-Host "[Color2EInk] Building native DX11 overlay with MSVC cl.exe..." -ForegroundColor Cyan
    & $cl.Source /O2 /EHsc /DUNICODE_MAIN_NATIVE $Src /Fe:$OutExe `
        d3d11.lib dxgi.lib user32.lib gdi32.lib shell32.lib winmm.lib
    if ($LASTEXITCODE -ne 0) {
        throw "cl.exe build failed with exit code $LASTEXITCODE"
    }
    Write-Host "[Color2EInk] Build succeeded: $OutExe" -ForegroundColor Green
    exit 0
}

throw "Neither MinGW g++ nor MSVC cl.exe found in PATH."
