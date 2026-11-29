@echo off
chcp 65001 >nul
rem ============================================================
rem  构建 / 扩充歌词库（网易云音乐来源）
rem  用法:  lyrics.cmd                    按 songs.txt 构建
rem         lyrics.cmd --stats          查看歌词库现状
rem         lyrics.cmd --song "晴天 - 周杰伦"
rem         lyrics.cmd --list 我的歌单.txt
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
if "%~1"=="" (
  "%PYTHON%" "%HERE%lyrics.py" --list "%WS%\songs.txt"
) else (
  "%PYTHON%" "%HERE%lyrics.py" %*
)
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
endlocal & exit /b %RC%
