#define AppVersion "2.5.7"
#ifndef DesktopBuild
  #define DesktopBuild "..\dist\" + AppVersion + "\FormulaStudio"
#endif
#ifndef AddinBuild
  #define AddinBuild "..\build\" + AppVersion + "\addin\FormulaStudio.WordAddin\bin\Release"
#endif
[Setup]
AppId={{961B0A55-7CD7-4AE5-AC54-975611FAC643}
AppName=Formula Studio
AppVersion={#AppVersion}
VersionInfoVersion={#AppVersion}.0
VersionInfoProductVersion={#AppVersion}
AppPublisher=ZJL
AppPublisherURL=mailto:zjlchn@qq.com
DefaultDirName={localappdata}\Programs\FormulaStudio
DefaultGroupName=Formula Studio
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
OutputDir=..\dist\交付包-2.5.7
OutputBaseFilename=FormulaStudio-{#AppVersion}-Windows-x64-Offline-Setup
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
UninstallDisplayIcon={app}\FormulaStudio.exe
CloseApplications=yes
RestartApplications=no
DisableProgramGroupPage=yes
SetupLogging=yes

[Languages]
Name: "chinesesimplified"; MessagesFile: "ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "快捷方式："; Flags: unchecked

[Files]
Source: "{#DesktopBuild}\*"; DestDir: "{app}"; Excludes: "\Addin\*"; Flags: ignoreversion recursesubdirs createallsubdirs
; VSTO 加载项：DLL、两份 VSTO utilities、应用清单与部署清单（.vsto）。
; 未构建加载项时跳过这些条目，安装器仍然可用（只装桌面程序）。
Source: "{#AddinBuild}\FormulaStudio.WordAddin.dll*"; DestDir: "{app}\Addin"; Excludes: "*.pregam"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#AddinBuild}\FormulaStudio.WordAddin.vsto"; DestDir: "{app}\Addin"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#AddinBuild}\Microsoft.Office.Tools.*.dll"; DestDir: "{app}\Addin"; Flags: ignoreversion skipifsourcedoesntexist

[Registry]
; 方案 §5.2：HKCU 不被 WOW64 重定向，32/64 位 Word 共用一份；Manifest 由 [Code] 转成 file:/// URL。
; 没构建出加载项时不写注册键，避免留下指向不存在文件的死注册。
Root: HKCU; Subkey: "Software\Microsoft\Office\Word\Addins\FormulaStudio.WordAddin"; ValueType: string; ValueName: "FriendlyName"; ValueData: "Formula Studio 公式工具"; Flags: uninsdeletekey; Check: AddinPresent
Root: HKCU; Subkey: "Software\Microsoft\Office\Word\Addins\FormulaStudio.WordAddin"; ValueType: string; ValueName: "Description"; ValueData: "截图识别、LaTeX 与 Word 原生公式互转"; Flags: uninsdeletevalue; Check: AddinPresent
Root: HKCU; Subkey: "Software\Microsoft\Office\Word\Addins\FormulaStudio.WordAddin"; ValueType: dword; ValueName: "LoadBehavior"; ValueData: "3"; Flags: uninsdeletevalue; Check: AddinPresent
Root: HKCU; Subkey: "Software\Microsoft\Office\Word\Addins\FormulaStudio.WordAddin"; ValueType: string; ValueName: "Manifest"; ValueData: "{code:GetAddinManifest}"; Flags: uninsdeletevalue; Check: AddinPresent

[Icons]
Name: "{group}\Formula Studio"; Filename: "{app}\FormulaStudio.exe"; WorkingDir: "{app}"
Name: "{group}\User Manual"; Filename: "{app}\使用说明书.html"
Name: "{group}\Uninstall Formula Studio"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Formula Studio"; Filename: "{app}\FormulaStudio.exe"; Tasks: desktopicon; WorkingDir: "{app}"

[Run]
Filename: "{app}\FormulaStudio.exe"; Description: "Launch Formula Studio"; Flags: nowait postinstall skipifsilent

[Code]
const
  AddinManifestKey = 'Software\Microsoft\Office\Word\Addins\FormulaStudio.WordAddin';

function GetAddinManifest(Param: string): string;
var
  Path: string;
begin
  Path := ExpandConstant('{app}\Addin\FormulaStudio.WordAddin.vsto');
  StringChangeEx(Path, '\', '/', True);
  Result := 'file:///' + Path + '|vstolocal';
end;

function AddinPresent: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\Addin\FormulaStudio.WordAddin.vsto'))
    and FileExists(ExpandConstant('{app}\Addin\FormulaStudio.WordAddin.dll'));
end;

function DotNet48Installed: Boolean;
var
  Release: Cardinal;
begin
  Result := RegQueryDWordValue(HKLM, 'SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full', 'Release', Release)
    and (Release >= 528040);
end;

function VstoRuntimeVersion: string;
begin
  Result := '';
  if not RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\VSTO Runtime Setup\v4R', 'Version', Result) then
    RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\VSTO Runtime Setup\v4R', 'Version', Result);
end;

function WordInstalled: Boolean;
var
  Path: string;
begin
  Result := RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\WINWORD.EXE', '', Path)
    or RegQueryStringValue(HKLM32, 'SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\WINWORD.EXE', '', Path);
end;

function InitializeSetup: Boolean;
var
  Details: string;
begin
  Result := True;
  Details := '';
  if not WordInstalled then
    Details := Details + '未检测到 Word：加载项不会被加载，桌面程序仍可单独使用。' + #13#10;
  if VstoRuntimeVersion = '' then
    Details := Details + '未检测到 VSTO 4 运行时（vstor_redist）：需要先安装它，Word 才会加载“公式”选项卡。' + #13#10;
  if not DotNet48Installed then
    Details := Details + '未检测到 .NET Framework 4.8：加载项与桌面程序可能无法启动（Windows 10 2004 及以上自带）。' + #13#10;
  if Details <> '' then
    MsgBox('环境检查：' + #13#10 + #13#10 + Details + #13#10 + '可以继续安装，装完后再补齐缺少的组件。',
      mbInformation, MB_OK);
end;
