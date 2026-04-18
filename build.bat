@echo off
setlocal

set APP_NAME=SATPhotoProcessor
set ENTRY=main.py

echo Installing dependencies...
uv pip install -r requirements.txt
if %ERRORLEVEL% neq 0 (
    echo Dependency install failed.
    pause
    exit /b %ERRORLEVEL%
)

echo.
echo Building %APP_NAME%.exe...

pyinstaller ^
    --onefile ^
    --windowed ^
    --name "%APP_NAME%" ^
    --hidden-import PIL._imaging ^
    --hidden-import PIL.JpegImagePlugin ^
    --hidden-import PIL.PngImagePlugin ^
    --hidden-import PIL.BmpImagePlugin ^
    --hidden-import PIL.TiffImagePlugin ^
    --collect-submodules PIL ^
    --collect-all numpy ^
    --distpath dist ^
    --workpath build ^
    --specpath . ^
    %ENTRY%

if %ERRORLEVEL% equ 0 (
    echo.
    echo Build successful: dist\%APP_NAME%.exe
) else (
    echo.
    echo Build FAILED with error %ERRORLEVEL%
)

endlocal
pause
