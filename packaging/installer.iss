; Inno Setup installer: compile after PyInstaller build.
[Setup]
AppName=Sam AI
AppVersion=0.7
DefaultDirName={autopf}\SamAI
OutputBaseFilename=SamAI-Setup
[Files]
Source: "dist\SamAI\*"; DestDir: "{app}"; Flags: recursesubdirs
[Icons]
Name: "{autodesktop}\Sam AI"; Filename: "{app}\SamAI.exe"
Name: "{autoprograms}\Sam AI"; Filename: "{app}\SamAI.exe"
