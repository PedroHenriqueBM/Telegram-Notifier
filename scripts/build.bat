@echo off
REM Double-click wrapper for build.ps1
powershell -ExecutionPolicy Bypass -File "%~dp0build.ps1" %*
pause
