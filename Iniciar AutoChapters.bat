@echo off
chcp 65001 >nul
echo.
echo  ⚡ AutoChapters - Reaction Video Editor
echo  =========================================
echo.

:: Agregar FFmpeg al PATH de esta sesion
set PATH=%PATH%;%LOCALAPPDATA%\FFmpeg

:: Verificar Python
python --version >nul 2>&1
if %errorlevel% neq 0 (
    echo  [ERROR] Python no encontrado. Instala Python desde python.org
    pause
    exit /b 1
)

:: Verificar FFmpeg
ffmpeg -version >nul 2>&1
if %errorlevel% neq 0 (
    echo  [!] FFmpeg no encontrado. Ejecutando instalador...
    python setup_ffmpeg.py
    echo.
)

:: Lanzar la app
echo  Iniciando AutoChapters...
python main.py

if %errorlevel% neq 0 (
    echo.
    echo  [ERROR] La app cerro con un error.
    pause
)
