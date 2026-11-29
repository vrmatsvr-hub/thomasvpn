@echo off
title THOMASVPN Installer
setlocal EnableDelayedExpansion
cd /d "%~dp0"

:: ================= Ask for administrator rights =================
net session >nul 2>&1
if %errorlevel% neq 0 (
    echo Asking for administrator rights...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs"
    exit /b
)

echo.
echo  =========================================
echo          THOMASVPN  -  SETUP
echo  =========================================
echo.

if not exist "%~dp0thomasvpn.py" (
    echo  ERROR: thomasvpn.py must be in the same folder as this file.
    pause
    exit /b 1
)

:: ================= Check internet =================
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 10 https://www.python.org > $null; exit 0 } catch { exit 1 }"
set ONLINE=%errorlevel%

where winget >nul 2>&1
set HAVE_WINGET=%errorlevel%

set "TMPDIR=%TEMP%\thomasvpn_setup"
if not exist "%TMPDIR%" mkdir "%TMPDIR%"

:: ================= 1. Python =================
call :find_python
if defined PY goto :python_ok
if %ONLINE% neq 0 goto :offline
echo  [1/2] Installing Python...
if %HAVE_WINGET% equ 0 (
    winget install -e --id Python.Python.3.12 --scope machine --silent --accept-source-agreements --accept-package-agreements
    call :find_python
)
if not defined PY (
    echo        winget didn't work, downloading Python from python.org...
    powershell -NoProfile -Command "Invoke-WebRequest -UseBasicParsing 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile '%TMPDIR%\python-setup.exe'"
    if exist "%TMPDIR%\python-setup.exe" (
        "%TMPDIR%\python-setup.exe" /quiet InstallAllUsers=1 PrependPath=1 Include_launcher=1
    )
    call :find_python
)
if not defined PY (
    echo  ERROR: Python could not be installed. Get it from https://www.python.org/downloads/
    pause
    exit /b 1
)
:python_ok
echo  [OK] Python: !PY!

:: ================= 2. WireGuard =================
set "WG=C:\Program Files\WireGuard\wireguard.exe"
if exist "%WG%" goto :wg_ok
if %ONLINE% neq 0 goto :offline
echo  [2/2] Installing WireGuard...
if %HAVE_WINGET% equ 0 (
    winget install -e --id WireGuard.WireGuard --silent --accept-source-agreements --accept-package-agreements
)
if not exist "%WG%" (
    echo        winget didn't work, downloading WireGuard from wireguard.com...
    powershell -NoProfile -Command "Invoke-WebRequest -UseBasicParsing 'https://download.wireguard.com/windows-client/wireguard-installer.exe' -OutFile '%TMPDIR%\wireguard-setup.exe'"
    if exist "%TMPDIR%\wireguard-setup.exe" (
        "%TMPDIR%\wireguard-setup.exe"
        timeout /t 5 >nul
    )
)
if not exist "%WG%" (
    echo  ERROR: WireGuard could not be installed. Get it from https://www.wireguard.com/install/
    pause
    exit /b 1
)
:wg_ok
echo  [OK] WireGuard installed

:: The WireGuard app opens itself after installing; THOMASVPN doesn't need its window
taskkill /im wireguard.exe /f >nul 2>&1

:: ================= 3. Check Python can run THOMASVPN =================
"!PY!" -c "import json, urllib.request, ctypes, msvcrt, base64, secrets" >nul 2>&1
if %errorlevel% neq 0 (
    echo  ERROR: Python is missing parts THOMASVPN needs. Reinstall Python from python.org.
    pause
    exit /b 1
)
echo  [OK] Everything THOMASVPN needs is installed (no extra packages needed)

:: ================= 4. Desktop shortcut =================
set "LNK=%USERPROFILE%\Desktop\THOMASVPN.lnk"
if not exist "%LNK%" (
    powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut('%LNK%'); $s.TargetPath='%~f0'; $s.WorkingDirectory='%~dp0'; $s.IconLocation='%WG%,0'; $s.Save()" >nul 2>&1
    if exist "%LNK%" echo  [OK] THOMASVPN shortcut added to your desktop
)

rmdir /s /q "%TMPDIR%" >nul 2>&1

echo.
echo  Starting THOMASVPN...
timeout /t 2 >nul
cls
"!PY!" "%~dp0thomasvpn.py"
exit /b

:: ================= helpers =================

:find_python
set "PY="
for %%P in (
    "C:\Program Files\Python313\python.exe"
    "C:\Program Files\Python312\python.exe"
    "C:\Program Files\Python311\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    "%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
) do (
    if not defined PY if exist %%P set "PY=%%~P"
)
if not defined PY (
    py -3 --version >nul 2>&1 && for /f "delims=" %%I in ('py -3 -c "import sys;print(sys.executable)"') do set "PY=%%I"
)
exit /b

:offline
echo.
echo  ERROR: No internet connection, so I can't download what THOMASVPN needs.
echo  Connect to the internet and run this file again.
pause
exit /b 1
