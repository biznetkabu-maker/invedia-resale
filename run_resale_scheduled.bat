@echo off
setlocal
chcp 65001 > nul
set PYTHONIOENCODING=utf-8
set ROOT=C:\Invedia\invedia-automation
cd /d %ROOT%
python scripts\resale_auto.py
endlocal
