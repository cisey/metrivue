@echo off
echo Gerekli kutuphaneler kuruluyor...
python -m pip install --upgrade -r "%~dp0requirements.txt"
echo.
echo Bitti. Bu pencereyi kapatip analytics_analiz.pyw dosyasina cift tiklayabilirsin.
pause
