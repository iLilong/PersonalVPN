#define AppVersion "0.3.0"
[Setup]
AppId={{C230F8BD-0B7F-4D03-A863-8631D5F95C40}
AppName=Personal VPN
AppVersion={#AppVersion}
AppPublisher=Personal VPN contributors
AppPublisherURL=https://github.com/iLilong/PersonalVPN
AppSupportURL=https://github.com/iLilong/PersonalVPN/issues
DefaultDirName={autopf}\PersonalVPN
DefaultGroupName=Personal VPN
UninstallDisplayIcon={app}\PersonalVPN.exe
OutputDir=..\output
OutputBaseFilename=PersonalVPN-{#AppVersion}-Windows11-x64-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0.22000
PrivilegesRequired=admin
LicenseFile=..\LICENSE
CloseApplications=yes
RestartApplications=no
DisableProgramGroupPage=yes
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Files]
Source: "..\dist\PersonalVPN\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\SETUP.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD-PARTY-NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\build-notices\*"; DestDir: "{app}\licenses"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\Personal VPN"; Filename: "{app}\PersonalVPN.exe"
Name: "{group}\Setup guide"; Filename: "{app}\SETUP.md"
Name: "{group}\Uninstall Personal VPN"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Personal VPN"; Filename: "{app}\PersonalVPN.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\PersonalVPN.exe"; Description: "Launch Personal VPN"; Flags: nowait postinstall skipifsilent runasoriginaluser
