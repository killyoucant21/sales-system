; ===== مُثبّت برنامج المبيعات =====
; بيتبني أوتوماتيك على GitHub Actions (.github/workflows/build.yml)
#ifndef AppVer
  #define AppVer "0.2.0"
#endif
#define AppName "برنامج المبيعات"
[Setup]
AppId={{5D1E9C3A-7F2B-4E61-9B0D-2C8A00000002}
AppName={#AppName}
AppVersion={#AppVer}
AppPublisher=Mohamed Hazem Nawar
DefaultDirName=C:\VeneziaSales
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=VeneziaSales_Setup_{#AppVer}
SetupIconFile=..\assets\app.ico
UninstallDisplayIcon={app}\VeneziaSales.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
CloseApplications=yes
[Files]
Source: "..\dist\VeneziaSales.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\IT_Setup_Guide.pdf"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
[Icons]
Name: "{commondesktop}\{#AppName}"; Filename: "{app}\VeneziaSales.exe"
Name: "{group}\{#AppName}"; Filename: "{app}\VeneziaSales.exe"
Name: "{group}\دليل التركيب لقسم IT"; Filename: "{app}\IT_Setup_Guide.pdf"
[Run]
Filename: "{app}\VeneziaSales.exe"; Description: "تشغيل البرنامج الآن"; Flags: nowait postinstall skipifsilent
