; Inno Setup script: builds packaging\Output\CivilsPrep.ai-Setup-<version>.exe
; Build with:  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" packaging\installer.iss
#define AppName "CivilsPrep.ai"
#define AppVersion "0.2.0"

[Setup]
AppId={{B7E5D2A4-3C91-4F6E-8A1D-9E2C4F7B1A35}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=CivilsPrep.ai contributors
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
; Installs for the current user only: no administrator rights needed.
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=CivilsPrep.ai-Setup-{#AppVersion}
SetupIconFile=..\assets\civilsprep.ico
UninstallDisplayIcon={app}\CivilsPrep.ai.exe
LicenseFile=..\LICENSE
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\dist\CivilsPrep.ai\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\CivilsPrep.ai.exe"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\CivilsPrep.ai.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\CivilsPrep.ai.exe"; Description: "Start CivilsPrep.ai now"; Flags: nowait postinstall skipifsilent

[Code]
function OllamaInstalled(): Boolean;
begin
  Result := FileExists(ExpandConstant('{localappdata}\Programs\Ollama\ollama.exe'))
    or FileExists(ExpandConstant('{commonpf}\Ollama\ollama.exe'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ErrorCode: Integer;
begin
  if (CurStep = ssPostInstall) and (not OllamaInstalled()) then
  begin
    if MsgBox('CivilsPrep.ai needs the free Ollama app to run AI models on your computer.' + #13#10 +
              'Open the Ollama download page now?', mbConfirmation, MB_YESNO) = IDYES then
      ShellExec('open', 'https://ollama.com/download/windows', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
  end;
end;
