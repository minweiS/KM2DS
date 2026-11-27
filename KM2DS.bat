@echo off
setlocal
cd /d "%~dp0"

rem "cli pad" = 强制走命令行模式；shift 后 %1 %2 就是真正的参数
if /i "%~1"=="cli" (shift & goto cli)

rem 逐个候选解释器真的去 import PyQt5，不再只看 pythonw.exe 存在与否。
set "GUIPY="
set "PYW="
for /f "delims=" %%P in ('where pythonw 2^>nul') do if not defined PYW set "PYW=%%P"
call :try "%PYW%"
call :try "%LOCALAPPDATA%\Programs\Python\Python313\pythonw.exe"
call :try "%LOCALAPPDATA%\Programs\Python\Python312\pythonw.exe"
call :try "%LOCALAPPDATA%\Programs\Python\Python311\pythonw.exe"
call :try "C:\ProgramData\anaconda3\pythonw.exe"
call :try "%PROGRAMDATA%\anaconda3\pythonw.exe"
if not defined GUIPY goto cli

start "" "%GUIPY%" "%~dp0app\gui.py"
exit /b 0

:try
rem %1 = 候选路径；已找到就跳过，路径不存在或 import PyQt5 失败也跳过
if defined GUIPY exit /b 0
if "%~1"=="" exit /b 0
if not exist "%~1" exit /b 0
"%~1" -c "import PyQt5" >nul 2>&1
if errorlevel 1 exit /b 0
set "GUIPY=%~1"
exit /b 0

:cli
rem 没有可用 GUI 解释器就退回命令行模式（控制台里能看到完整输出）
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0app\km2ds.ps1" %1 %2
exit /b %errorlevel%
