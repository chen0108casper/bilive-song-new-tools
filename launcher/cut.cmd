@echo off
chcp 65001 >nul
rem ============================================================
rem  bilive-song-tools - 只切片（跳过 Whisper 识曲）
rem  用法:  cut.cmd "D:\录播\xxx.flv"
rem         也可以直接把视频文件拖到本文件上
rem  常用:  cut.cmd video.flv --dry-run        只看检测结果
rem         cut.cmd video.flv --precise        帧精确（重编码，慢）
rem         cut.cmd video.flv --min-duration 20 --threshold 0.45
rem ============================================================
setlocal
set "HERE=%~dp0"
for %%I in ("%HERE%..") do set "WS=%%~fI"
set "PYTHON=C:\Users\11418\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe"
set "PYTHONPATH=%HERE%python_env"
set "PYTHONUTF8=1"
set "PYTHONIOENCODING=utf-8"
set "TMP=%WS%\.tmp"
set "TEMP=%WS%\.tmp"
"%PYTHON%" "%HERE%cut.py" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
endlocal & exit /b %RC%
