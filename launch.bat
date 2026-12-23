@echo off
cd /d "%~dp0"
if not exist "bin\super_eink_overlay.exe" (
    echo [Color2EInk] Native DX11 engine not found, compiling...
    powershell -ExecutionPolicy Bypass -File "scripts\build_native.ps1"
)
python -m color2eink gui
