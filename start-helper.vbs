Option Explicit

Dim shell, fso, base, dataDir, command
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
dataDir = fso.BuildPath(base, "data")
If Not fso.FolderExists(dataDir) Then fso.CreateFolder(dataDir)

shell.CurrentDirectory = base
command = "cmd.exe /c pythonw.exe """ & fso.BuildPath(base, "agent.py") & _
          """ --serve >> """ & fso.BuildPath(dataDir, "server.log") & """ 2>&1"
shell.Run command, 0, False

WScript.Sleep 1200
shell.Popup "LeetCode Helper is running in the background.", 3, "LeetCode Helper", 64
