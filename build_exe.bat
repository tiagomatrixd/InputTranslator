@echo off
rem Gera dist\InputTranslator\ em um ambiente isolado (.venv).
rem Pasta em vez de arquivo unico: abre mais rapido e nao depende do %TEMP%.
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" python -m venv .venv || exit /b 1
.venv\Scripts\python -m pip install -q --disable-pip-version-check -r requirements-dev.txt || exit /b 1
.venv\Scripts\python -m PyInstaller --noconfirm --clean --noconsole --onedir ^
    --name InputTranslator --icon assets/icon.ico --add-data "assets;assets" ^
    --hidden-import PyQt6.QtSvg --collect-submodules winrt --collect-binaries winrt --exclude-module tkinter ^
    main.py || exit /b 1
echo Pronto: dist\InputTranslator\InputTranslator.exe
