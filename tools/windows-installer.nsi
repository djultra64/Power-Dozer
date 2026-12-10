Unicode true
RequestExecutionLevel user
CRCCheck force
SetCompressor /SOLID lzma

!include "MUI2.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!include "FileFunc.nsh"

!define PRODUCT "Power Dozer"
!define INSTALL_PATH "$LOCALAPPDATA\Programs\Power Dozer"
!define UNINSTALL_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\PowerDozer"
!define OWNERSHIP ".power-dozer-installer-v1"
!define OWNER_TEXT "Power Dozer installer directory v1"
Name "${PRODUCT} v${SETUP_VERSION}"
OutFile "power-dozer-installer.exe"
InstallDir "${INSTALL_PATH}"
VIProductVersion "${WINDOWS_VERSION}"
VIAddVersionKey "ProductName" "${PRODUCT}"
VIAddVersionKey "FileDescription" "${PRODUCT} offline installer"
VIAddVersionKey "ProductVersion" "${SETUP_VERSION}"
VIAddVersionKey "FileVersion" "${SETUP_VERSION}"
VIAddVersionKey "LegalCopyright" "See the included license notices"
VIAddVersionKey "Comments" "Contains Power Dozer runtime v${RUNTIME_VERSION}"

!define MUI_WELCOMEPAGE_TEXT "This will install Power Dozer for your Windows user. Setup v${SETUP_VERSION} contains the v${RUNTIME_VERSION} game runtime.$\r$\n$\r$\nClose Power Dozer before continuing."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Var Stage
Var Previous
Var PayloadDir
Var Retained

; Windows releases the named mutex when the owning process exits.
!macro Initialize
  SetShellVarContext current
  SetRegView 64
  StrCpy $Stage "$INSTDIR.pd-stage"
  StrCpy $Previous "$INSTDIR.pd-previous"
  System::Call 'kernel32::CreateMutexW(p 0, i 0, w "Local\PowerDozerSetup") p.r0 ?e'
  Pop $1
  ${If} $0 == 0
  ${OrIf} $1 == 183
    MessageBox MB_OK|MB_ICONSTOP "Close the other Power Dozer setup or uninstall window and try again." /SD IDOK
    SetErrorLevel 1
    Abort
  ${EndIf}
!macroend

; Do not follow junctions when deleting or moving installer state.
!macro CheckOwnedDirectory Path Failure
  System::Call 'kernel32::GetFileAttributesW(w "${Path}") i.r0'
  ${If} $0 != -1
    IntOp $1 $0 & 0x410
    IntCmp $1 16 +2
    Goto ${Failure}
  ${EndIf}
!macroend

!macro RequireOwnership Path Failure
  !insertmacro CheckOwnedDirectory "${Path}" ${Failure}
  ClearErrors
  FileOpen $0 "${Path}\${OWNERSHIP}" r
  IfErrors ${Failure}
  FileRead $0 $1
  FileClose $0
  StrCmp $1 "${OWNER_TEXT}" +2
  Goto ${Failure}
!macroend

!macro CheckGameClosed
  ${If} ${FileExists} "$INSTDIR\power-dozer.exe"
    System::Call 'kernel32::CreateFileW(w "$INSTDIR\power-dozer.exe", i 0x40000000, i 0, p 0, i 3, i 0, p 0) p.r0'
    ${If} $0 == -1
      MessageBox MB_OK|MB_ICONSTOP "Close Power Dozer before changing its installation." /SD IDOK
      SetErrorLevel 1
      Abort
    ${EndIf}
    System::Call 'kernel32::CloseHandle(p r0)'
  ${EndIf}
!macroend

!macro CreateStage Failure
  ; Publish only a staging directory whose ownership marker has been written.
  ClearErrors
  CreateDirectory "$LOCALAPPDATA\Programs"
  GetTempFileName $2 "$LOCALAPPDATA\Programs"
  IfErrors ${Failure}
  Delete "$2"
  CreateDirectory "$2"
  FileOpen $0 "$2\${OWNERSHIP}" w
  IfErrors ${Failure}
  FileWrite $0 "${OWNER_TEXT}"
  FileClose $0
  IfErrors ${Failure}
  Rename "$2" "$Stage"
  IfErrors ${Failure}
!macroend

!macro DeploymentFunctions Prefix

; Retired deployments may contain files with names unknown to this setup.
; Delete only the paths listed by this setup, preserving every remaining file.
Function ${Prefix}ClearPayload
  StrCpy $Retained ""
  !include "uninstall-files.nsh"
  Delete "$PayloadDir\Uninstall.exe"
cleanup_done:
  ; If no other files remain, discard our marker and the empty directory.
  FindFirst $0 $1 "$PayloadDir\*"
  ${DoWhile} $1 != ""
    ${If} $1 != "."
    ${AndIf} $1 != ".."
    ${AndIf} $1 != "${OWNERSHIP}"
      FindClose $0
      Goto retain
    ${EndIf}
    FindNext $0 $1
  ${Loop}
  FindClose $0
  StrCpy $3 0
  Goto move_payload

retain:
  StrCpy $3 1
move_payload:
  ClearErrors
  GetTempFileName $0 "$LOCALAPPDATA\Programs"
  IfErrors cleanup_failed
  ${GetFileName} "$0" $1
  Delete "$0"
  StrCpy $Retained "$INSTDIR.pd-retained-$1"
  Rename "$PayloadDir" "$Retained"
  IfErrors cleanup_failed
  ${If} $3 == 0
    Delete "$Retained\${OWNERSHIP}"
    RMDir "$Retained"
  ${Else}
    DetailPrint "Other files were kept in $Retained"
  ${EndIf}
  Return

cleanup_failed:
  MessageBox MB_OK|MB_ICONSTOP "Power Dozer could not retire $PayloadDir. Close any applications using its files, then run setup again." /SD IDOK
  SetErrorLevel 1
  Abort
FunctionEnd

Function ${Prefix}RecoverDeployment
  ${If} ${FileExists} "$INSTDIR"
    !insertmacro RequireOwnership "$INSTDIR" unmanaged
  ${EndIf}
  ${If} ${FileExists} "$Previous"
    !insertmacro RequireOwnership "$Previous" unmanaged
  ${EndIf}
  ${If} ${FileExists} "$Stage"
    !insertmacro RequireOwnership "$Stage" unmanaged
  ${EndIf}

  SetOutPath "$TEMP"
  ${If} ${FileExists} "$Previous"
    ${IfNot} ${FileExists} "$INSTDIR"
      ; Setup stopped between the two directory renames. Restore the old version.
      ${If} ${FileExists} "$Stage\data"
        ${If} ${FileExists} "$Previous\data"
          Goto unmanaged
        ${EndIf}
        ClearErrors
        Rename "$Stage\data" "$Previous\data"
        IfErrors recovery_failed
      ${EndIf}
      ClearErrors
      Rename "$Previous" "$INSTDIR"
      IfErrors recovery_failed
    ${Else}
      ; The replacement is already active. Retire the old directory.
      StrCpy $PayloadDir "$Previous"
      Call ${Prefix}ClearPayload
    ${EndIf}
  ${EndIf}
  ${If} ${FileExists} "$Stage"
    StrCpy $PayloadDir "$Stage"
    Call ${Prefix}ClearPayload
  ${EndIf}
  Return

unmanaged:
  MessageBox MB_OK|MB_ICONSTOP "Setup found an existing folder or file it does not manage in $LOCALAPPDATA\Programs. Move the Power Dozer folder or installer staging folders to a safe location before trying again." /SD IDOK
  SetErrorLevel 1
  Abort

recovery_failed:
  MessageBox MB_OK|MB_ICONSTOP "Setup could not restore the previous Power Dozer installation. Close applications using its files and run setup again." /SD IDOK
  SetErrorLevel 1
  Abort
FunctionEnd

Function ${Prefix}ActivateStage
  ; Staging and activation take place on the same volume.
  SetOutPath "$TEMP"
  ${If} ${FileExists} "$INSTDIR"
    !insertmacro CheckGameClosed
    ClearErrors
    Rename "$INSTDIR" "$Previous"
    IfErrors activate_failed
    ${If} ${FileExists} "$Previous\data"
      Rename "$Previous\data" "$Stage\data"
      IfErrors rollback
    ${EndIf}
  ${EndIf}
  ClearErrors
  Rename "$Stage" "$INSTDIR"
  IfErrors rollback
  Return

rollback:
  Call ${Prefix}RecoverDeployment
activate_failed:
  MessageBox MB_OK|MB_ICONSTOP "Setup could not replace the Power Dozer directory. Close applications using its files and run setup again." /SD IDOK
  SetErrorLevel 1
  Abort
FunctionEnd
!macroend

!insertmacro DeploymentFunctions ""
!insertmacro DeploymentFunctions "un."

Function .onInit
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_OK|MB_ICONSTOP "Power Dozer requires 64-bit Windows 10 or later." /SD IDOK
    SetErrorLevel 1
    Abort
  ${EndIf}
  StrCpy $INSTDIR "${INSTALL_PATH}"
  !insertmacro Initialize
FunctionEnd

Function un.onInit
  ${If} $INSTDIR != "${INSTALL_PATH}"
    MessageBox MB_OK|MB_ICONSTOP "Start the Power Dozer uninstaller from Windows Settings or its installation folder." /SD IDOK
    SetErrorLevel 1
    Abort
  ${EndIf}
  !insertmacro Initialize
FunctionEnd

Section "Power Dozer"
  Call RecoverDeployment
  !insertmacro CreateStage install_failed
  StrCpy $PayloadDir "$Stage"
  ClearErrors
  SetOverwrite try
  !include "install-files.nsh"
  IfErrors install_failed
  WriteUninstaller "$Stage\Uninstall.exe"
  IfErrors install_failed
  Call ActivateStage

  ClearErrors
  SetOutPath "$INSTDIR"
  CreateShortcut "$SMPROGRAMS\Power Dozer.lnk" "$INSTDIR\power-dozer.exe"
  SetOutPath "$TEMP"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayName" "${PRODUCT}"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayIcon" "$INSTDIR\power-dozer.exe"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${UNINSTALL_KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKCU "${UNINSTALL_KEY}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL_KEY}" "NoRepair" 1
  WriteRegStr HKCU "${UNINSTALL_KEY}" "DisplayVersion" "${SETUP_VERSION}"
  IfErrors install_failed
  Call RecoverDeployment
  Return

install_failed:
  MessageBox MB_OK|MB_ICONSTOP "Setup could not complete. Close Power Dozer and run setup again." /SD IDOK
  SetErrorLevel 1
  Abort
SectionEnd

Section "Uninstall"
  Call un.RecoverDeployment
  !insertmacro CreateStage uninstall_failed
  ; Keep the uninstaller callable until cleanup and deregistration finish.
  CopyFiles /SILENT "$INSTDIR\Uninstall.exe" "$Stage"
  IfErrors uninstall_failed
  Call un.ActivateStage
  Call un.RecoverDeployment
  ClearErrors
  Delete "$SMPROGRAMS\Power Dozer.lnk"
  IfErrors uninstall_failed
  DeleteRegKey HKCU "${UNINSTALL_KEY}"
  IfErrors uninstall_failed
  Delete "$INSTDIR\Uninstall.exe"
  ; Leave the ownership marker beside the preserved data for future setup.
  Return

uninstall_failed:
  MessageBox MB_OK|MB_ICONSTOP "Uninstall could not complete. Close Power Dozer and try again." /SD IDOK
  SetErrorLevel 1
  Abort
SectionEnd
