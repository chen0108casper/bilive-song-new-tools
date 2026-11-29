@echo off
chcp 65001 >nul
rem  环境自检
setlocal
set "HERE=%~dp0"
for %%I in ("%HERE%..") do set "WS=%%~fI"
set "PYTHON=C:\Users\11418\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
set "PYTHONPATH=%HERE%python_env"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "TMP=%WS%\.tmp"
set "TEMP=%WS%\.tmp"
"%PYTHON%" "%HERE%doctor.py"
endlocal
