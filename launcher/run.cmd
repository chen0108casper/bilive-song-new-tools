@echo off
chcp 65001 >nul
rem ============================================================
rem  bilive-song-tools - 完整流水线（切片 + 识曲改名）
rem  处理 config.yaml 里 source_dir 的全部录播
rem  没装 Whisper 时自动退化为"只切片"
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
"%PYTHON%" "%WS%\bilive-song-tools\run_v12.py" --config "%WS%\config.yaml" %*
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
endlocal & exit /b %RC%
