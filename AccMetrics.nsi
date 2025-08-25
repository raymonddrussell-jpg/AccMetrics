!define APPNAME "AccMetrics"
!define COMPANY  "ETSD"
!define VERSION  "1.0.0"
!define INSTALLDIR "$PROGRAMFILES\${COMPANY}\${APPNAME}"

OutFile "AccMetrics-Setup-${VERSION}.exe"
InstallDir "${INSTALLDIR}"
ShowInstDetails nevershow
RequestExecutionLevel admin

Section "Install"
  SetOutPath "$INSTDIR"
  File /r "dist\AccMetrics\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortCut "$DESKTOP\AccMetrics.lnk" "$INSTDIR\AccMetrics.exe"
  CreateShortCut "$SMPROGRAMS\${APPNAME}.lnk" "$INSTDIR\AccMetrics.exe"
SectionEnd

Section "Uninstall"
  Delete "$DESKTOP\AccMetrics.lnk"
  Delete "$SMPROGRAMS\${APPNAME}.lnk"
  RMDir /r "$INSTDIR"
SectionEnd
