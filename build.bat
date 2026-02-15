@echo off
echo ===========================================
echo   BUILDING VIGILSIDDHI TRANSCODER
echo ===========================================

echo.
echo 1. Cleaning previous builds...
if exist build rmdir /s /q build
if exist dist rmdir /s /q dist
if exist *.spec del *.spec


echo.
echo 2. Building Main Transcoder (VigilSiddhi.exe)...
echo    - Mode: GUI (No Console)
echo    - Bundling: FFmpeg, Static UI, Branding, Dependencies
echo    - Icon: branding/logo.ico
pyinstaller --noconsole --onefile --clean ^
    --name "VigilSiddhi" ^
    --icon "branding/logo.ico" ^
    --add-data "app/static;app/static" ^
    --add-data "branding;branding" ^
    --add-binary "ffmpeg.exe;." ^
    --add-binary "ffprobe.exe;." ^
    --collect-all "yt_dlp" ^
    --collect-all "uvicorn" ^
    --collect-all "fastapi" ^
    --collect-all "psutil" ^
    --collect-all "cryptography" ^
    main.py

echo.
echo ===========================================
echo   BUILD COMPLETE
echo ===========================================
echo   Artifact located in 'dist\':
echo.
echo   [1] VigilSiddhi.exe 
echo       - Distribute this to client machines.
echo       - It will generate 'system.id' on first run.
echo.
pause
