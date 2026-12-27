Unicode true
RequestExecutionLevel user
Name "MnemeDock Internal QA"
OutFile "setup.exe"
InstallDir "$LOCALAPPDATA\Programs\MnemeDockQA"
Section
 SetOutPath "$INSTDIR"
 File /r "publish\*"
 WriteUninstaller "$INSTDIR\Uninstall.exe"
 CreateShortcut "$SMPROGRAMS\MnemeDock QA.lnk" "$INSTDIR\MnemeDock.exe"
 CreateShortcut "$SMPROGRAMS\Remove MnemeDock QA.lnk" "$INSTDIR\Uninstall.exe"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MnemeDockQA" "DisplayName" "MnemeDock Internal QA"
 WriteRegStr HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MnemeDockQA" "UninstallString" '"$INSTDIR\Uninstall.exe"'
SectionEnd
Section "Uninstall"
 Delete "$SMPROGRAMS\MnemeDock QA.lnk"
 Delete "$SMPROGRAMS\Remove MnemeDock QA.lnk"
 DeleteRegKey HKCU "Software\Microsoft\Windows\CurrentVersion\Uninstall\MnemeDockQA"
 !include "uninstall.nsh"
 Delete "$INSTDIR\Uninstall.exe"
 RMDir "$INSTDIR"
SectionEnd
