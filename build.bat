@echo off
echo [1/3] Cleaning old build files...
if exist "build" rmdir /s /q "build"
if exist "dist" rmdir /s /q "dist"

echo [2/3] Building with PyInstaller...
pyinstaller build.spec --noconfirm

echo [3/3] Checking result...
if exist "dist\GPR_Risk_Analysis\GPR_Risk_Analysis.exe" (
    echo Build SUCCESS!
    explorer "dist\GPR_Risk_Analysis"
) else (
    echo Build FAILED! Check errors above.
)

pause
