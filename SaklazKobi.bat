@echo off
chcp 65001 >nul
title SaklazKobi
cd /d "%~dp0"
where py >nul 2>nul && (py -3 SaklazKobi.py & goto :eof)
where python >nul 2>nul && (python SaklazKobi.py & goto :eof)
echo Python bulunamadi. Lutfen https://www.python.org/downloads/ adresinden Python 3 kurun
echo (kurulumda "Add python.exe to PATH" kutusunu isaretleyin).
pause
