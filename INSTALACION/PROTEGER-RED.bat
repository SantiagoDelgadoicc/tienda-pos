@echo off
setlocal
title Punto y Fama - Proteger la red del cable

rem Fase 28. El 2026-10-21 el PC 2 perdio su direccion fija del cable (quedo con
rem 169.254.x.x) y la caja 2 no pudo vender. Esto, en cada PC:
rem   1. vuelve a poner la direccion fija y APAGA la automatica, que era lo que faltaba;
rem   2. deja una tarea de Windows que, al encender y cada 10 minutos, la comprueba y
rem      la repone sola si se pierde.
rem Sabe que direccion poner segun lo que diga red.json (principal o secundaria).
rem No toca la base de datos ni el programa. Se puede repetir sin riesgo.

net session >nul 2>&1
if errorlevel 1 (
    echo.
    echo   Pidiendo permisos de administrador...
    powershell -NoProfile -Command "Start-Process -FilePath '%~f0' -Verb RunAs" >nul 2>&1
    exit /b
)

set "ORIGEN=%~dp0"
if not defined DATOS set "DATOS=%LOCALAPPDATA%\TiendaPOS"
set "IP_PC1=192.168.50.1"
set "IP_PC2=192.168.50.2"

if not exist "%DATOS%\red.json" (
    echo.
    echo   ERROR: este PC no tiene la red configurada ^(falta red.json^).
    echo   Usa PASO-3 en el PC 1 o PASO-4 en el PC 2.
    echo.
    pause
    exit /b 1
)

set "MODO="
for /f "usebackq delims=" %%m in (`powershell -NoProfile -Command "try { ([IO.File]::ReadAllText('%DATOS%\red.json') | ConvertFrom-Json).modo } catch { '' }"`) do set "MODO=%%m"

set "IP="
if /i "%MODO%"=="servidor" (
    set "IP=%IP_PC1%"
    set "PAPEL=PC 1 (principal)"
)
if /i "%MODO%"=="caja" (
    set "IP=%IP_PC2%"
    set "PAPEL=PC 2 (secundaria)"
)
if not defined IP (
    echo.
    echo   ERROR: red.json no dice si este PC es el principal o la caja 2
    echo   ^(modo: "%MODO%"^). Usa PASO-3 en el PC 1 o PASO-4 en el PC 2.
    echo.
    pause
    exit /b 1
)

echo.
echo ===========================================================
echo   PROTEGER LA RED DEL CABLE
echo ===========================================================
echo.
echo   Este PC es:  %PAPEL%
echo   Direccion del cable:  %IP%
echo.
echo   *** NO TOCA LA BASE DE DATOS NI EL PROGRAMA ***
echo.
pause

powershell -NoProfile -ExecutionPolicy Bypass -File "%ORIGEN%_red_cable.ps1" -Ip %IP% -Proteger
if errorlevel 1 (
    echo.
    echo   No se pudo. Lee el mensaje de arriba.
    echo.
    pause
    exit /b 1
)

if /i "%MODO%"=="caja" (
    echo.
    echo   Probando la conexion con el PC 1...
    call "%ORIGEN%PROBAR-CONEXION.bat" %IP_PC1%
    exit /b 0
)

echo.
echo ===========================================================
echo   LISTO
echo ===========================================================
echo.
pause
exit /b 0
