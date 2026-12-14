#define AppVersion "2.5.3"
[Setup]
AppId={{961B0A55-7CD7-4AE5-AC54-975611FAC643}
AppName=Formula Studio
AppVersion={#AppVersion}
AppPublisher=ZJL
AppPublisherURL=mailto:zjlchn@qq.com
DefaultDirName={localappdata}\Programs\FormulaStudio
DefaultGroupName=Formula Studio
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
OutputDir=..\dist\交付包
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
Source: "..\dist\FormulaStudio\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Formula Studio"; Filename: "{app}\FormulaStudio.exe"; WorkingDir: "{app}"
Name: "{group}\User Manual"; Filename: "{app}\使用说明书.html"
Name: "{group}\Uninstall Formula Studio"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Formula Studio"; Filename: "{app}\FormulaStudio.exe"; Tasks: desktopicon; WorkingDir: "{app}"

[Run]
Filename: "{app}\FormulaStudio.exe"; Description: "Launch Formula Studio"; Flags: nowait postinstall skipifsilent
