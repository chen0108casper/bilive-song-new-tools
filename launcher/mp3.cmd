@echo off
chcp 65001 >nul
rem ============================================================
rem  把切片 mp4 转成 MP3（自动加「（翻唱：谭思慧）」+ ID3 标签 + 封面）
rem  用法:  mp3.cmd "源目录" "目标目录"
rem         mp3.cmd                     默认 output\谭思慧_20261129_唱歌
rem         mp3.cmd --retag "目录"      只重写已有 mp3 的标签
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
  "%PYTHON%" "%HERE%to_mp3.py"
) else if "%~2"=="" (
  if "%~1"=="--retag" (
    "%PYTHON%" "%HERE%to_mp3.py" --retag "%WS%\output\谭思慧_20261129_唱歌"
  ) else (
    "%PYTHON%" "%HERE%to_mp3.py" --src "%~1"
  )
) else (
  "%PYTHON%" "%HERE%to_mp3.py" --src "%~1" --dst "%~2"
)
set "RC=%ERRORLEVEL%"
if not "%RC%"=="0" pause
endlocal & exit /b %RC%
