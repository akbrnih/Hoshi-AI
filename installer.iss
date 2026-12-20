; Skrip Inno Setup: membuat AILokal-Setup.exe
#define AppName "AI Lokal"
#define AppVersion "1.1.1"

[Setup]
AppId={{B7C1F3A2-5E4D-4C8B-9A61-2D7E0F4A9C11}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\AILokal
DefaultGroupName={#AppName}
PrivilegesRequired=lowest
OutputDir=output
OutputBaseFilename=AILokal-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\AILokal.exe
AppMutex=AILokalMutex
CloseApplications=yes
RestartApplications=no

[Tasks]
Name: "desktopicon"; Description: "Buat ikon di Desktop"; Flags: checkedonce
Name: "autostart"; Description: "Jalankan AI otomatis saat laptop menyala"; Flags: checkedonce

[Files]
Source: "dist\AILokal\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\AI Lokal"; Filename: "{app}\AILokal.exe"
Name: "{autodesktop}\AI Lokal"; Filename: "{app}\AILokal.exe"; Tasks: desktopicon
Name: "{userstartup}\AI Lokal"; Filename: "{app}\AILokal.exe"; Tasks: autostart

[Run]
Filename: "{app}\AILokal.exe"; Description: "Jalankan AI Lokal sekarang"; Flags: nowait postinstall skipifsilent
