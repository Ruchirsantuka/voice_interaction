@echo off
echo Installing dependencies...
pip install -r requirements.txt
echo.
echo Setting up VoiceInteraction executable...
copy /Y venv\Scripts\python.exe venv\Scripts\VoiceInteraction.exe
echo.
echo Done. Run with: run.bat
pause
