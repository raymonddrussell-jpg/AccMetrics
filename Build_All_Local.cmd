@echo off
REM Local One-Click: builds portable exe + NSIS installer + MSI (requires chocolatey for nsis/wix)
setlocal
python -m pip install -U pip
pip install -r requirements.txt
pip install pyinstaller
pyinstaller app_ci.spec || goto :eof

where choco >nul 2>&1
if %ERRORLEVEL% NEQ 0 (
  echo Installers require Chocolatey (choco). See https://chocolatey.org/install
  echo Portable exe is ready at dist\AccMetrics\AccMetrics.exe
  pause
  exit /b 0
)

choco install nsis -y
makensis AccMetrics.nsi

choco install wixtoolset -y
"C:\Program Files (x86)\WiX Toolset v3.11\bin\candle.exe" AccMetrics.wxs -out AccMetrics.wixobj
"C:\Program Files (x86)\WiX Toolset v3.11\bin\light.exe" AccMetrics.wixobj -out AccMetrics.msi

echo Done. Outputs:
echo  - dist\AccMetrics\AccMetrics.exe
echo  - AccMetrics-Setup-*.exe
echo  - AccMetrics.msi
pause
