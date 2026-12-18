@echo off
title Compilar AudioFutbol
cd /d "%~dp0"
echo ============================================
echo  Compilando AudioFutbol. Puede tardar varios
echo  minutos la primera vez. No cierres la ventana.
echo ============================================
where python >nul 2>nul
if errorlevel 1 where py >nul 2>nul
if errorlevel 1 where conda >nul 2>nul
if errorlevel 1 (
  echo.
  echo ERROR: No se encontro Python. Instala Python 3.10 o superior desde python.org,
  echo marcando la casilla "Add Python to PATH", y vuelve a abrir este archivo.
  goto fin
)
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\setup_and_build.ps1" -SkipTests -CleanAfter
if errorlevel 1 (
  echo.
  echo LA COMPILACION FALLO. Revisa los mensajes de arriba.
  goto fin
)
echo.
echo LISTO. Tu juego esta en la carpeta AudioFutbol_Portable
echo y en el archivo AudioFutbol_Portable.zip, dentro de esta misma carpeta.
if exist "%~dp0AudioFutbol_Portable\AudioFutbol.exe" start "" explorer "%~dp0AudioFutbol_Portable"
:fin
echo.
pause
