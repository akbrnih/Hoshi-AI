; Skrip Inno Setup: membuat AILokal-Setup.exe
#define AppName "Hoshicorn"
#define AppVersion "1.2.0"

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
SetupIconFile=assets\hoshicorn_logo.ico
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
Name: "{group}\Hoshicorn"; Filename: "{app}\AILokal.exe"
Name: "{autodesktop}\Hoshicorn"; Filename: "{app}\AILokal.exe"; Tasks: desktopicon
Name: "{userstartup}\Hoshicorn"; Filename: "{app}\AILokal.exe"; Tasks: autostart

[Run]
Filename: "{app}\AILokal.exe"; Description: "Jalankan Hoshicorn sekarang"; Flags: nowait postinstall skipifsilent
