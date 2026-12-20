@echo off
setlocal
call "%~dp0generate_gerbers.bat"
if errorlevel 1 exit /b 1
call "%~dp0generate_bom_cpl.bat"
if errorlevel 1 exit /b 1
echo Manufacturing files generated in "%~dp0".
