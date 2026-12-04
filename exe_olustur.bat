@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo SaklazKobi.exe olusturuluyor...
py -3 -m pip install --upgrade pyinstaller || python -m pip install --upgrade pyinstaller
py -3 -m PyInstaller --noconfirm --onefile --name SaklazKobi --add-data "static;static" SaklazKobi.py || python -m PyInstaller --noconfirm --onefile --name SaklazKobi --add-data "static;static" SaklazKobi.py
echo.
echo Hazir: dist\SaklazKobi.exe
pause
