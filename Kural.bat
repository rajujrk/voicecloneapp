@echo off
rem Double-click to open Kural on Windows. The first time, it downloads everything it needs.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\bootstrap.ps1" %*
if errorlevel 1 pause
