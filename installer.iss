; Script de Inno Setup para WinLiveWall
#define MyAppName "WinLiveWall"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Leandro Masuda"
#define MyAppExeName "WinLiveWall.exe"

[Setup]
; Identificador único de la app (no lo cambies en futuras actualizaciones)
AppId={{8F3B9A12-4C7D-4E8A-9B2F-1D6E5C8A3F01}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
; Instala en AppData\Local\Programs para no necesitar permisos de administrador
; (y así la app siempre tiene permiso de escritura para wallpapers/ y config.json)
DefaultDirName={localappdata}\Programs\{#MyAppName}
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
OutputDir=installer_output
OutputBaseFilename=WinLiveWall_Setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Accesos directos adicionales:"
Name: "startup"; Description: "Iniciar {#MyAppName} automáticamente con Windows"; GroupDescription: "Opciones de inicio:"; Flags: unchecked

[Files]
; Empaqueta todo lo que está dentro de dist\WinLiveWall\
Source: "dist\WinLiveWall\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Registry]
; Si el usuario marca "Iniciar con Windows"
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#MyAppName}"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletevalue; Tasks: startup

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Ejecutar {#MyAppName} ahora"; Flags: nowait postinstall skipifsilent