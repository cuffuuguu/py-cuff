Unicode true
RequestExecutionLevel user
ManifestDPIAware true
SetCompressor /SOLID lzma
SetCompressorDictSize 8
Name "py-cuff"
Caption "py-cuff ${VERSION} Setup"
OutFile "py-cuff-setup-x64.exe"
Icon "app.ico"
UninstallIcon "app.ico"
InstallDir "$LOCALAPPDATA\Programs\py-cuff"
AutoCloseWindow true
ShowInstDetails nevershow
Page instfiles
UninstPage instfiles
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "py-cuff"
VIAddVersionKey "FileDescription" "py-cuff Windows x64 installer"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "py-cuff contributors"

!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "x64.nsh"
!define ARP "Software\Microsoft\Windows\CurrentVersion\Uninstall\py-cuff"
Var portable
Function .onInit
  ${IfNot} ${RunningX64}
    MessageBox MB_OK|MB_ICONSTOP "py-cuff requires 64-bit Windows." /SD IDOK
    SetErrorLevel 1
    Abort
  ${EndIf}
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\py-cuff"
  StrCpy $portable 0
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/PORTABLE" $1
  ${IfNot} ${Errors}
    StrCpy $portable 1
    StrCpy $INSTDIR "$EXEDIR\py-cuff-portable"
  ${EndIf}
FunctionEnd

Section
  SetShellVarContext current
  SetOutPath "$INSTDIR"
  SetOverwrite on
  File /r "payload\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  ${If} $portable == 1
    FileOpen $0 "$INSTDIR\portable.flag" w
    FileClose $0
  ${Else}
    nsExec::ExecToLog '"$INSTDIR\runtime\python\python.exe" -I -B "$INSTDIR\app\register.py" add'
    Pop $0
    ${If} $0 != 0
      MessageBox MB_OK|MB_ICONSTOP "Could not register py-cuff on your user PATH." /SD IDOK
      SetErrorLevel 2
      Abort
    ${EndIf}
    WriteRegStr HKCU "${ARP}" "DisplayName" "py-cuff"
    WriteRegStr HKCU "${ARP}" "DisplayVersion" "${VERSION}"
    WriteRegStr HKCU "${ARP}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${ARP}" "DisplayIcon" "$INSTDIR\bin\py-cuff-gui.exe"
    WriteRegStr HKCU "${ARP}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
    WriteRegStr HKCU "${ARP}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
    WriteRegStr HKCU "${ARP}" "URLInfoAbout" "https://github.com/cuffuuguu/py-cuff"
    WriteRegDWORD HKCU "${ARP}" "NoModify" 1
    WriteRegDWORD HKCU "${ARP}" "NoRepair" 1
    CreateShortcut "$SMPROGRAMS\py-cuff.lnk" "$INSTDIR\bin\py-cuff-gui.exe"
    IfSilent done
    Exec '"$INSTDIR\bin\py-cuff-gui.exe"'
  ${EndIf}
  done:
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  IfFileExists "$INSTDIR\app\register.py" +3
    SetErrorLevel 1
    Abort
  MessageBox MB_YESNO|MB_ICONQUESTION "Remove py-cuff? Environments and snapshots will be kept." /SD IDYES IDYES confirmed
  Abort
  confirmed:
  Sleep 600
  SetOutPath "$TEMP"
  IfFileExists "$INSTDIR\portable.flag" files
  ${If} $INSTDIR != "$LOCALAPPDATA\Programs\py-cuff"
    SetErrorLevel 1
    Abort
  ${EndIf}
  nsExec::ExecToLog '"$INSTDIR\runtime\python\python.exe" -I -B "$INSTDIR\app\register.py" remove'
  Pop $0
  ${If} $0 != 0
    SetErrorLevel 2
    Abort
  ${EndIf}
  DeleteRegKey HKCU "${ARP}"
  Delete "$SMPROGRAMS\py-cuff.lnk"
  files:
  Delete "$INSTDIR\portable.flag"
  !include "installed-files.nsh"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
