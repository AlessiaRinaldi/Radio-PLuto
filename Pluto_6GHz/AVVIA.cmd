@echo off
setlocal
cd /d "%~dp0"
set "PY=py -3"
%PY% -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>nul
if errorlevel 1 (
  set "PY=python"
  python -c "import sys; sys.exit(sys.version_info < (3,10))" >nul 2>nul
  if errorlevel 1 goto missing
)
:menu
echo.
echo   ADALM-PLUTO   /   1R1T   /   192.168.2.1
echo   1   Stato in sola lettura
echo   2   Salva il backup iniziale
echo   3   Estendi il profilo [flash, con conferma]
echo   4   Verifica AD9364 dopo il riavvio
echo   5   Prova RX LO e ripristina la frequenza
echo   6   Ripristina il backup [flash, con conferma]
echo   7   Confronta con il backup dopo il riavvio
echo   8   Apri la guida
echo   9   Test offline senza Pluto
echo   0   Esci
choice /c 1234567890 /n /m "Scelta: "
set "N=%errorlevel%"
if "%N%"=="10" exit /b 0
if "%N%"=="1" %PY% pluto.py stato
if "%N%"=="2" %PY% pluto.py backup
if "%N%"=="3" %PY% pluto.py estendi
if "%N%"=="4" %PY% pluto.py verifica
if "%N%"=="5" %PY% pluto.py test-rx
if "%N%"=="6" %PY% pluto.py ripristina
if "%N%"=="7" %PY% pluto.py confronta
if "%N%"=="8" start "" "documenti\Guida_Pluto_6GHz.pdf"
if "%N%"=="9" %PY% -m unittest discover -s tests -v
pause
goto menu
:missing
echo Installa Python 3.10 o successivo e riapri AVVIA.cmd.
pause
exit /b 1
