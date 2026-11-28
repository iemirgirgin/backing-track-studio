#ifndef Variant
  #define Variant "GPU"
#endif
#define AppVersion "0.2.0"

#if Variant == "CPU"
  #define DistSub "cpu"
#else
  #define DistSub "gpu"
#endif

[Setup]
AppName=Backing Track Studio
AppVersion={#AppVersion}
AppPublisher=Backing Track Studio
DefaultDirName={localappdata}\Programs\BackingTrackStudio
DefaultGroupName=Backing Track Studio
PrivilegesRequired=lowest
UninstallDisplayIcon={app}\BackingTrackStudio.exe
SetupIconFile=icon.ico
OutputDir=..\dist\installer
OutputBaseFilename=BackingTrackStudio-{#AppVersion}-{#Variant}-Setup
Compression=lzma2/fast
SolidCompression=no
DiskSpanning=no
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern

[Languages]
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\{#DistSub}\BackingTrackStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Backing Track Studio"; Filename: "{app}\BackingTrackStudio.exe"
Name: "{group}\{cm:UninstallProgram,Backing Track Studio}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Backing Track Studio"; Filename: "{app}\BackingTrackStudio.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\BackingTrackStudio.exe"; Description: "{cm:LaunchProgram,Backing Track Studio}"; Flags: nowait postinstall skipifsilent
