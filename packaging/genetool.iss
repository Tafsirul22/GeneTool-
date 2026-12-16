; Inno Setup script for the GeneTool Workstation installer.
;
; The point of this installer is that a biologist should never have to see
; Python. Everything the program needs -- the interpreter, PySide6, Biopython,
; primer3 and the rest -- is already inside the PyInstaller bundle this script
; packages, so the machine it lands on needs nothing installed beforehand.
;
; Reference data is deliberately NOT bundled. Genomes and BLAST databases are
; fetched on demand into the user's own data directory, which keeps the
; download a few hundred megabytes instead of tens of gigabytes and means the
; data is current rather than frozen at build time.

#define AppName "GeneTool Workstation"
#define AppShortName "GeneTool"
#define AppVersion "1.0.1"
#define AppPublisher "GeneTool"
#define AppExeName "GeneTool.exe"
#define SourceDir "..\genetool\dist\GeneTool"

[Setup]
AppId={{8E3C1F42-7B5D-4C8A-9E16-2A7D4F0B3C51}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\{#AppShortName}
DefaultGroupName={#AppShortName}
DisableProgramGroupPage=yes
LicenseFile=..\LICENSE
OutputDir=..\release
OutputBaseFilename=GeneTool-Setup-{#AppVersion}
SetupIconFile=..\genetool\gui\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExeName}
UninstallDisplayName={#AppName} {#AppVersion}
WizardStyle=modern
; lzma2/max takes longer to build but roughly halves what the user downloads.
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Admin by default, as the program lands in Program Files, but a user without
; administrator rights can still install it into their own profile.
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "{#SourceDir}\{#AppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\NOTICE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{group}\Uninstall {#AppShortName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppShortName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Start {#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Caches and logs the program writes next to itself; the user's own library in
; their profile is left alone so an uninstall never destroys their work.
Type: filesandordirs; Name: "{app}\_internal\__pycache__"
