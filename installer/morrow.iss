; Morrow — Windows installer (Inno Setup 6.6+)
; Build:  ISCC.exe installer\morrow.iss   (after packaging\morrow.spec has produced dist\Morrow)
;
; * Per-user install by default (no admin prompt); "install for all users" offered when elevated.
; * Upgrades in place: same AppId, previous folder reused, running Morrow is closed first.
; * User data lives in %APPDATA%\Morrow and is never touched by upgrades. On uninstall the
;   user is asked whether to keep it (default: keep). Silent uninstalls always keep it.

#define AppName "Morrow"
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define AppPublisher "Amir Mohammad Mofateh"
#define AppExe "Morrow.exe"
#define AppUrl "https://github.com/AMiR-Mofateh/Morrow"
#define Branding "..\branding\installer"

[Setup]
AppId={{C48FC8AD-1BAE-443F-AD87-9B8281B0B70D}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppUrl}
AppSupportURL={#AppUrl}/issues
AppUpdatesURL={#AppUrl}/releases
AppCopyright=© 2026 {#AppPublisher}
AppComments=Plan today. Shape tomorrow.
VersionInfoVersion={#AppVersion}.0
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} Setup
VersionInfoCompany={#AppName}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
; A running Morrow is closed gracefully by the [Code] section (via "Morrow.exe --quit").
CloseApplications=yes
CloseApplicationsFilter=*.exe,*.dll
RestartApplications=no
SetupIconFile=..\branding\morrow.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
OutputDir=..\dist\installer
OutputBaseFilename=Morrow-Setup-{#AppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes
WizardStyle=modern dark
WizardBackColor=#0D0E11
WizardImageBackColor=#07080B
WizardSmallImageBackColor=#0D0E11
WizardImageStretch=no
WizardSizePercent=110
WizardImageFile={#Branding}\wizard-large-0.png,{#Branding}\wizard-large-1.png,{#Branding}\wizard-large-2.png,{#Branding}\wizard-large-3.png,{#Branding}\wizard-large-4.png,{#Branding}\wizard-large-5.png,{#Branding}\wizard-large-6.png
WizardSmallImageFile={#Branding}\wizard-small-0.png,{#Branding}\wizard-small-1.png,{#Branding}\wizard-small-2.png,{#Branding}\wizard-small-3.png,{#Branding}\wizard-small-4.png,{#Branding}\wizard-small-5.png,{#Branding}\wizard-small-6.png
DisableWelcomePage=no
ShowLanguageDialog=no
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
WelcomeLabel1=Welcome to Morrow
WelcomeLabel2=Morrow brings your tasks, focus sessions, habits and goals together — and helps you plan tomorrow tonight.%n%nThis will install [name/ver] on your computer. Your data stays on this computer.
FinishedHeadingLabel=Morrow is ready
FinishedLabel=Morrow has been installed. You can find it in the Start menu.
FinishedLabelNoIcons=Morrow has been installed.

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"; Flags: unchecked
Name: "startup"; Description: "Start Morrow in the &tray when I sign in to Windows"; GroupDescription: "Startup:"; Flags: unchecked

[InstallDelete]
; Remove the previous version's runtime so no stale libraries are left behind on upgrade.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Morrow\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; DestName: "LICENSE.txt"; Flags: ignoreversion
Source: "..\THIRD-PARTY-NOTICES.md"; DestDir: "{app}"; DestName: "THIRD-PARTY-NOTICES.txt"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "Morrow.Desktop"; Comment: "Plan today. Shape tomorrow."
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon; AppUserModelID: "Morrow.Desktop"; Comment: "Plan today. Shape tomorrow."

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Morrow"; ValueData: """{app}\{#AppExe}"" --minimized"; Tasks: startup

[Run]
Filename: "{app}\{#AppExe}"; Description: "Launch Morrow"; Flags: nowait postinstall skipifsilent

[Code]
const
  RunKey = 'Software\Microsoft\Windows\CurrentVersion\Run';
  UninstallKey = 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{C48FC8AD-1BAE-443F-AD87-9B8281B0B70D}_is1';
  MorrowMutex = 'Morrow.SingleInstance.Mutex';

function MorrowRunning(): Boolean;
begin
  Result := CheckForMutexes(MorrowMutex);
end;

function InstalledExe(): String;
var
  Location: String;
begin
  Result := '';
  if RegQueryStringValue(HKEY_CURRENT_USER, UninstallKey, 'InstallLocation', Location) or
     RegQueryStringValue(HKEY_LOCAL_MACHINE, UninstallKey, 'InstallLocation', Location) then
    Result := AddBackslash(Location) + 'Morrow.exe';
end;

{ Ask a running Morrow to save its state (including a focus session in progress) and quit. }
function QuitMorrow(const ExePath: String): Boolean;
var
  ResultCode, I: Integer;
begin
  Result := True;
  if not MorrowRunning() then
    Exit;
  if (ExePath <> '') and FileExists(ExePath) then
    Exec(ExePath, '--quit', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  for I := 1 to 50 do
  begin
    if not MorrowRunning() then
      Exit;
    Sleep(200);
  end;
  Result := not MorrowRunning();
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  while MorrowRunning() do
  begin
    if not WizardSilent() then
      if MsgBox('Morrow is running. Setup will close it before continuing — your data and any focus session ' +
                'in progress are saved.', mbInformation, MB_OKCANCEL) = IDCANCEL then
      begin
        Result := False;
        Exit;
      end;
    if QuitMorrow(InstalledExe()) then
      Exit;
    if WizardSilent() then
    begin
      Log('Morrow is still running; aborting silent setup.');
      Result := False;
      Exit;
    end;
    if MsgBox('Morrow could not be closed automatically. Please quit it from its tray icon, then click Retry.',
              mbError, MB_RETRYCANCEL) = IDCANCEL then
    begin
      Result := False;
      Exit;
    end;
  end;
end;

function InitializeUninstall(): Boolean;
begin
  Result := True;
  if MorrowRunning() and not QuitMorrow(ExpandConstant('{app}\Morrow.exe')) then
  begin
    if not UninstallSilent() then
      MsgBox('Please quit Morrow from its tray icon, then run the uninstaller again.', mbError, MB_OK);
    Result := False;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usUninstall then
  begin
    { Launch-at-sign-in may have been enabled from inside the app. }
    RegDeleteValue(HKEY_CURRENT_USER, RunKey, 'Morrow');
  end;
  if CurUninstallStep = usPostUninstall then
  begin
    DelTree(ExpandConstant('{localappdata}\Morrow\cache'), True, True, True);
    DataDir := ExpandConstant('{userappdata}\Morrow');
    if DirExists(DataDir) and (not UninstallSilent) then
    begin
      if MsgBox('Do you also want to delete your Morrow data?' + #13#10 + #13#10 +
                'This removes your tasks, projects, habits, goals, focus history and backups from this computer. ' +
                'Choose No to keep everything — it will be there if you install Morrow again.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      begin
        if DelTree(DataDir, True, True, True) then
          MsgBox('Your Morrow data was deleted.', mbInformation, MB_OK)
        else
          MsgBox('Some files in ' + DataDir + ' could not be deleted. You can remove the folder manually.',
                 mbError, MB_OK);
      end;
    end;
  end;
end;
