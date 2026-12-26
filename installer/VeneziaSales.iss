; ===== مُثبّت برنامج المبيعات =====
; بيتبني أوتوماتيك على GitHub Actions (.github/workflows/build.yml)
#ifndef AppVer
  #define AppVer "0.3.0"
#endif
#define AppName "Ceramica Venezia"
[Setup]
AppId={{5D1E9C3A-7F2B-4E61-9B0D-2C8A00000002}
AppName={#AppName}
AppVersion={#AppVer}
AppPublisher=Mohamed Hazem Nawar
AppPublisherURL=
AppCopyright=Copyright (C) 2026 Mohamed Hazem Nawar - All rights reserved
VersionInfoCompany=Mohamed Hazem Nawar
VersionInfoCopyright=Copyright (C) 2026 Mohamed Hazem Nawar - All rights reserved
VersionInfoProductName=Ceramica Venezia ERP
VersionInfoDescription=Ceramica Venezia - Sales, Inventory & E-Invoicing System
; التسطيب في Program Files زي أي برنامج ويندوز عادي (الملفات محميّة، مفيش عبث بالصور)
; مكان ثابت باسم البرنامج — أي نسخة جديدة بتستبدل القديمة في نفس المكان (مفيش نسختين)
DefaultDirName={autopf}\Ceramica Venezia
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
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
[InstallDelete]
; مسح ملفات النسخة القديمة قبل التحديث (الكود بس — البيانات في AppData مابتتمسّح أبدًا)
Type: filesandordirs; Name: "{app}\_internal"

[Files]
; البرنامج فولدر (onedir): أسرع في الفتح ومضاد الفيروسات مش بيشك فيه
Source: "..\dist\VeneziaSales\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; مساعدين التوقيع: البرنامج بيختار لوحده حسب ملف التوكن على الجهاز (32-bit أو 64-bit)
Source: "..\dist\VeneziaSigner32.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\dist\VeneziaSigner64.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\docs\IT_Setup_Guide.pdf"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
; ملف حسابات الفاتورة الإلكترونية (مشفّر بباسورد): لو موجود جنب ملف التسطيب بيتنسخ جوه البرنامج — مش بيترفع على GitHub
Source: "{src}\eta_initial.etacfg"; DestDir: "{app}"; Flags: external skipifsourcedoesntexist ignoreversion
[Tasks]
Name: "agent"; Description: "الجهاز ده عليه التوكن: شغّل «وسيط التوقيع» مع الويندوز"; Flags: unchecked
[Icons]
Name: "{commondesktop}\{#AppName}"; Filename: "{app}\VeneziaSales.exe"
Name: "{group}\{#AppName}"; Filename: "{app}\VeneziaSales.exe"
Name: "{commondesktop}\وسيط التوقيع"; Filename: "{app}\VeneziaSales.exe"; Parameters: "--agent"; IconFilename: "{app}\VeneziaSales.exe"
Name: "{group}\وسيط التوقيع"; Filename: "{app}\VeneziaSales.exe"; Parameters: "--agent"
Name: "{userstartup}\وسيط التوقيع"; Filename: "{app}\VeneziaSales.exe"; Parameters: "--agent --minimized"; Tasks: agent
Name: "{group}\دليل التركيب لقسم IT"; Filename: "{app}\IT_Setup_Guide.pdf"
[Run]
Filename: "{app}\VeneziaSales.exe"; Description: "تشغيل البرنامج الآن"; Flags: nowait postinstall skipifsilent

[Code]
{ ===== خطوة اختيار نوع الجهاز: سيرفر رئيسي (أدمن) أو عميل (يوزر) ===== }
var
  RolePage: TInputOptionWizardPage;

procedure InitializeWizard;
begin
  RolePage := CreateInputOptionPage(wpSelectTasks,
    'نوع الجهاز', 'هل الجهاز ده السيرفر الرئيسي ولا جهاز عميل؟',
    'اختار دور الجهاز في الشبكة (تقدر تغيّره من إعدادات البرنامج بعدين):',
    True, False);
  RolePage.Add('جهاز رئيسي / سيرفر (أدمن) — عليه قاعدة البيانات SQL Server، وبيعمل أول أدمن');
  RolePage.Add('جهاز عميل (يوزر) — بيتوصّل بالسيرفر الرئيسي');
  RolePage.SelectedValueIndex := 1;
end;

function GetRole(): String;
begin
  if RolePage.SelectedValueIndex = 0 then
    Result := 'server'
  else
    Result := 'client';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    SaveStringToFile(ExpandConstant('{app}\install_role.txt'), GetRole(), False);
end;
