; Inno Setup script (https://jrsoftware.org/isinfo.php)
; Compile after running build.bat. Produces Output\FileOrganizerSetup.exe

[Setup]
AppName=File Organizer
AppVersion=1.0
DefaultDirName={autopf}\File Organizer
DefaultGroupName=File Organizer
OutputBaseFilename=FileOrganizerSetup
PrivilegesRequired=admin
Compression=lzma
SolidCompression=yes
UninstallDisplayIcon={app}\FileOrganizer.exe

[Files]
Source: "dist\FileOrganizer.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\File Organizer"; Filename: "{app}\FileOrganizer.exe"
Name: "{autodesktop}\File Organizer"; Filename: "{app}\FileOrganizer.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Run]
Filename: "{app}\FileOrganizer.exe"; Description: "Launch File Organizer"; Flags: nowait postinstall skipifsilent
