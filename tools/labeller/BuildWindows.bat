@echo off
REM Builds dist\Flam-E\Flam-E.exe and dist\Flam-E-windows.zip. Run on a Windows PC, from the Flam-E folder:
REM     tools\labeller\BuildWindows.bat
REM Needs Python 3.11, 3.12 or 3.13 from python.org ("Add python.exe to PATH" ticked during install).
REM It makes its own virtual environment in build_venv, so nothing else on your PC changes.
setlocal

set "PY="
if defined PYTHON set "PY=%PYTHON%"
if not defined PY (
    for %%V in (3.11 3.12 3.13) do (
        if not defined PY (
            py -%%V --version >nul 2>&1 && set "PY=py -%%V"
        )
    )
)
if not defined PY (
    echo Need Python 3.11, 3.12 or 3.13 from python.org. Install one and run this again.
    exit /b 1
)
%PY% -c "import sys; raise SystemExit(0 if (3, 11) <= sys.version_info[:2] <= (3, 13) else 1)" || exit /b 1
echo Using %PY%

if exist build_venv rmdir /s /q build_venv
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
%PY% -m venv build_venv || exit /b 1
call build_venv\Scripts\activate.bat
python -m pip install --upgrade pip || exit /b 1
python -m pip install -r tools\labeller\requirements-windows.txt pyinstaller || exit /b 1

python tools\labeller\MakeIcon.py build\Flam-E.ico || exit /b 1

pyinstaller --noconfirm --windowed --name Flam-E ^
  --icon build\Flam-E.ico ^
  --add-data "tools\labeller\assets;assets" ^
  --paths . ^
  --exclude-module rumps --exclude-module objc --exclude-module AppKit --exclude-module Quartz ^
  --exclude-module tools.labeller.MacScreen --exclude-module tools.labeller.MacCards ^
  --hidden-import pynput.keyboard._win32 ^
  --hidden-import pynput.mouse._win32 ^
  --hidden-import pystray._win32 ^
  tools\labeller\Main.py || exit /b 1

REM smoke test: the built program starts, imports everything and quits
echo Testing the built program...
dist\Flam-E\Flam-E.exe --selftest
REM a --windowed program prints nothing to this window, so check the exit code instead
if errorlevel 1 (
    echo The built program failed its self test.
    exit /b 1
)

powershell -NoProfile -Command "Compress-Archive -Path dist\Flam-E -DestinationPath dist\Flam-E-windows.zip -Force"
echo.
echo Done: dist\Flam-E-windows.zip
echo Send that zip. On the other PC: unzip, open the Flam-E folder, double-click Flam-E.exe.
echo Windows may say "Windows protected your PC": click More info, then Run anyway.
endlocal
