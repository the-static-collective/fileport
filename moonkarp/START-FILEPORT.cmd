@echo off
cd /d "%~dp0"
if exist "voice\engine-path.txt" set /p WHISPER_CLI=<"voice\engine-path.txt"
if exist "voice\tiny.en-q5_1.bin" set "WHISPER_MODEL=%~dp0voice\tiny.en-q5_1.bin"
where py >nul 2>nul
if errorlevel 1 (python server.py) else (py -3 server.py)
pause
