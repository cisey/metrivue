@echo off
setlocal
cd /d "%~dp0"
set "RUN=py -3"
%RUN% -c "import sys, tkinter; assert sys.version_info >= (3,9)" >nul 2>&1
if not errorlevel 1 goto install
set "RUN=python"
%RUN% -c "import sys, tkinter; assert sys.version_info >= (3,9)" >nul 2>&1
if errorlevel 1 goto missing
:install
echo Google raporlari icin istege bagli kutuphaneler kuruluyor...
%RUN% -m pip install -r "%~dp0requirements.txt"
if errorlevel 1 goto failed
echo Kurulum tamamlandi. baslat.bat ile Metrivue'yu acabilirsiniz.
pause
exit /b 0
:missing
echo Python 3.9 veya daha yeni surum ve Tkinter gerekli.
pause
exit /b 1
:failed
echo Kurulum basarisiz. Yukaridaki hata mesajini kontrol edin.
pause
exit /b 1
