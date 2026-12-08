; -*- coding: utf-8 -*-
; 罗曼城·素龙 安装包脚本(Inno Setup 6)
; 用法:安装 Inno Setup 6 后,运行 tools/build_installer.py
;       (脚本会按 core/version.py 自动生成 version.iss,再编译本文件)。
; 产物:dist/素龙_安装包_LS-x.y.z.exe

#include "version.iss"

#define MyAppName "罗曼城·素龙"
#define MyAppNameEn "SulongMunch"
#define MyAppExeName "素龙.exe"

[Setup]
AppId={{8E5F2A16-9C3B-4B7E-A2D8-5E1E0B4F7C21}
AppName={#MyAppName}
AppVersion={#MyAppVer}
AppVerName={#MyAppName} {#MyAppVerTag}
VersionInfoVersion={#MyAppVer}
VersionInfoProductVersion={#MyAppVerTag}
AppPublisher=罗曼城
AppPublisherURL=https://example.com/sulong
DefaultDirName={autopf}\{#MyAppNameEn}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
; 非管理员也能装到自己的 AppData(勾选"仅为我安装"时)
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=..\..\dist
OutputBaseFilename=素龙_安装包_{#MyAppVerTag}
SetupIconFile=..\..\assets\app.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; 素龙是常驻桌宠,安装完不强制启动,由用户自己双击/勾选运行
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "chinesesimplified"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式(&D)"; \
    GroupDescription: "附加图标:"; Flags: unchecked
Name: "autostart"; Description: "开机自动启动素龙(&S)"; \
    GroupDescription: "附加设置:"; Flags: unchecked

[Files]
Source: "..\..\dist\素龙.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\卸载{#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
; 开机自启用启动文件夹(与程序内托盘开关/HKCU Run 并行的另一通道)
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: autostart

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "立即运行{#MyAppName}"; \
    Flags: nowait postinstall skipifsilent

[UninstallRun]
; 卸载时清理程序内的开机自启(托盘开过的),防止残留
Filename: "{cmd}"; Parameters: "/C reg delete HKCU\Software\Microsoft\Windows\CurrentVersion\Run /v SulongMunch /f >nul 2>&1"; Flags: runhidden

[UninstallDelete]
; 素龙的配置数据跟随安装目录,卸载即清(绿色理念)
Type: files; Name: "{app}\config.json"
Type: files; Name: "{app}\assets\report\selftest\*.*"
Type: dirifempty; Name: "{app}\assets\report\selftest"
Type: dirifempty; Name: "{app}\assets\report"
Type: dirifempty; Name: "{app}\assets"
