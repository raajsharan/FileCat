# File Organizer

Windows desktop tool that sorts files into category folders. It always shows a preview first and asks for confirmation before moving anything. It runs as administrator.

## Build and install (on a Windows machine)

1. Install Python 3.9+ from python.org (tick "Add python.exe to PATH").
2. Put `file_organizer.py`, `build.bat` and `installer.iss` in one folder.
3. Double-click `build.bat`. This creates `dist\FileOrganizer.exe`, which asks for administrator rights (UAC prompt) every time it starts.
4. Optional installer: install Inno Setup, open `installer.iss`, press Compile. You get `Output\FileOrganizerSetup.exe`, which installs to Program Files and adds Start Menu and desktop shortcuts.

To try it without building: `python file_organizer.py` (it relaunches itself elevated).

## Using it

1. Click Browse and choose a folder (e.g. Downloads).
2. The list shows every planned move and its target category. Optionally tick "Include files in subfolders" or select rows and "Remove selected from plan".
3. Click Confirm and Move, then Yes in the confirmation dialog.
4. Changed your mind? "Undo last run" restores the files from the log saved in that folder.

## Categories

Documents, Images, Videos, Audio, Archives, Installers, Code, and Other (anything unrecognized). Edit the `CATEGORIES` dictionary at the top of `file_organizer.py` to change them.

## Safety behavior

- Nothing moves until you confirm.
- Never overwrites: name clashes become `name (1).ext`.
- Refuses drive roots and Windows, Program Files and ProgramData folders.
- Skips hidden and system files, symlinks, and files already inside category folders.
- Writes `.file_organizer_last_run.json` in the folder so the last run can be undone.
