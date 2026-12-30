@echo off
setlocal
cd /d "%~dp0"
set "RUN=py -3"
%RUN% -c "import sys, tkinter; assert sys.version_info >= (3,9)" >nul 2>&1
if not errorlevel 1 goto launch
set "RUN=python"
%RUN% -c "import sys, tkinter; assert sys.version_info >= (3,9)" >nul 2>&1
if errorlevel 1 goto missing
:launch
%RUN% "%~dp0metrivue.py"
if errorlevel 1 goto failed
exit /b 0
:missing
echo Python 3.9 veya daha yeni surum ve Tkinter gerekli.
echo Python kurulumunu kontrol edin: https://www.python.org/downloads/
pause
exit /b 1
:failed
echo Metrivue baslatilamadi. Yukaridaki hata mesajini kontrol edin.
pause
exit /b 1
