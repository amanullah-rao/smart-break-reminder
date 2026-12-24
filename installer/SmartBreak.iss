; Inno Setup script for the Smart Break installer.
; Build the app first (see README), then compile this file:
;   iscc installer\SmartBreak.iss
; Options:  /DSourceExe=path\to\SmartBreak.exe   /DMyAppVersion=1.3.0   /O<output folder>

#ifndef MyAppVersion
  #define MyAppVersion "1.3.0"
#endif
#ifndef SourceExe
  #define SourceExe "..\dist\SmartBreak.exe"
#endif
#define MyAppName "Smart Break"
#define MyAppExe "SmartBreak.exe"

[Setup]
AppId={{7B1F3C52-5E0A-4D2B-9B8E-3A6C1D4F8E27}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=Amanullah
AppPublisherURL=https://github.com/amanullah-rao/smart-break-reminder
AppSupportURL=https://github.com/amanullah-rao/smart-break-reminder/issues
AppUpdatesURL=https://github.com/amanullah-rao/smart-break-reminder/releases
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; Installs for the current user only, so no administrator permission is needed.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\LICENSE
SetupIconFile=..\assets\smart_break.ico
UninstallDisplayIcon={app}\{#MyAppExe}
OutputDir=Output
OutputBaseFilename=SmartBreak-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
; If Smart Break is running during an update, offer to close it.
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked

[Files]
Source: "{#SourceExe}"; DestDir: "{app}"; DestName: "{#MyAppExe}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Registry]
; The app can add itself to Windows startup (Settings > "Start at login"). Remove that entry on uninstall.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueName: "BreakReminder"; ValueType: none; Flags: dontcreatekey uninsdeletevalue

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "Start {#MyAppName}"; Flags: nowait postinstall skipifsilent
