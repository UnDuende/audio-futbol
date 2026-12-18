@echo off
chcp 65001 >nul
title Generar frases del relator
cd /d "%~dp0"
echo ============================================
echo  Generando las frases del relator y del
echo  analista con las voces de la carpeta voces.
echo  Solo se crean los audios que faltan.
echo ============================================
set PY=
where python >nul 2>nul
if not errorlevel 1 set PY=python
if "%PY%"=="" (
  where py >nul 2>nul
  if not errorlevel 1 set PY=py
)
if "%PY%"=="" (
  echo.
  echo ERROR: No se encontro Python. Instala Python 3.10 o superior desde python.org,
  echo marcando la casilla "Add Python to PATH", y vuelve a abrir este archivo.
  goto fin
)
%PY% -c "import piper" >nul 2>nul
if errorlevel 1 (
  echo.
  echo Instalando Piper, el programa que crea las voces. Puede tardar un poco...
  %PY% -m pip install piper-tts
  if errorlevel 1 (
    echo.
    echo ERROR: No se pudo instalar Piper. Revisa tu conexion a internet.
    goto fin
  )
)
echo.
%PY% scripts\generar_frases.py %*
if errorlevel 1 (
  echo.
  echo Hubo errores. Revisa los mensajes de arriba.
  goto fin
)
echo.
echo LISTO. Los audios estan en la carpeta audios_generados.
:fin
echo.
pause
