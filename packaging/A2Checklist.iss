#ifndef AppVersion
  #error Run tools/build_installer.py to supply the canonical AppVersion.
#endif
#ifndef PayloadDir
  #define PayloadDir SourcePath + "..\dist\application\A2Checklist"
#endif
#ifndef ReleaseDir
  #define ReleaseDir SourcePath + "..\dist\release"
#endif

[Setup]
; Keep AppId unchanged in every future version: it identifies this installation.
#ifdef TestInstall
AppId={{BFC68180-85BA-4C19-9F37-058B76B913A5}
#else
AppId={{EAD1ABF9-02C7-4127-87E1-FDDCD47316DD}
#endif
AppName=A2Checklist
AppVersion={#AppVersion}
AppVerName=A2Checklist {#AppVersion}
AppPublisher=Glox
DefaultDirName={localappdata}\Programs\A2Checklist
#ifdef TestInstall
DefaultGroupName=A2Checklist QA
#else
DefaultGroupName=A2Checklist
#endif
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#ReleaseDir}
OutputBaseFilename=A2Checklist-Setup
SetupIconFile=..\src\aion_checklist\assets\app.ico
UninstallDisplayName=A2Checklist
UninstallDisplayIcon={app}\A2Checklist.exe
VersionInfoProductName=A2Checklist
VersionInfoDescription=A2Checklist Setup
VersionInfoVersion={#AppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
DisableWelcomePage=no
UsePreviousAppDir=yes
UsePreviousTasks=yes
CloseApplications=yes
CloseApplicationsFilter=*.exe,*.dll,*.pyd
RestartApplications=no
SetupLogging=yes

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#PayloadDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LEIA-ME.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\A2Checklist"; Filename: "{app}\A2Checklist.exe"; WorkingDir: "{app}"; IconFilename: "{app}\A2Checklist.exe"; AppUserModelID: "Glox.A2Checklist"
Name: "{autodesktop}\A2Checklist"; Filename: "{app}\A2Checklist.exe"; WorkingDir: "{app}"; IconFilename: "{app}\A2Checklist.exe"; AppUserModelID: "Glox.A2Checklist"; Tasks: desktopicon

[Run]
Filename: "{app}\A2Checklist.exe"; Description: "{cm:LaunchProgram,A2Checklist}"; Flags: nowait postinstall skipifsilent

[CustomMessages]
brazilianportuguese.NeedClose=Feche o A2Checklist antes de continuar a instalação. Depois, clique em Tentar novamente.
english.NeedClose=Close A2Checklist before continuing with the installation. Then click Retry.

[Code]
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
#ifndef TestInstall
  { Include the previously distributed standalone application. Never force close. }
  if (FindWindowByWindowName('A2Checklist') <> 0) or
     (FindWindowByWindowName('A2Checklist — Demonstração') <> 0) or
     (FindWindowByWindowName('A2Checklist — Demo') <> 0) or
     (FindWindowByWindowName('Aion 2 Checklist — MVP 4') <> 0) then
    Result := CustomMessage('NeedClose');
#endif
end;

// No AppData files, registry preferences or personal profiles are removed.
// Inno's uninstall log removes only files/shortcuts belonging to this setup.
