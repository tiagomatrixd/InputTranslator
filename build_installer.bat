@echo off
cd /d "%~dp0"
set "ISCC=%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" set "ISCC=%ProgramFiles%\Inno Setup 6\ISCC.exe"
if not exist "%ISCC%" (
    echo Inno Setup 6 nao encontrado: https://jrsoftware.org/isdl.php
    exit /b 1
)
call build_exe.bat || exit /b 1
"%ISCC%" /Q installer.iss || exit /b 1
echo Pronto: dist\InputTranslator-Setup.exe
