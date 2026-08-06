Option Explicit

Dim shell, fso, base, dataDir, command, exitCode, message
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
base = fso.GetParentFolderName(WScript.ScriptFullName)
dataDir = fso.BuildPath(base, "data")
If Not fso.FolderExists(dataDir) Then fso.CreateFolder(dataDir)

shell.CurrentDirectory = base
command = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & fso.BuildPath(base, "start-helper.ps1") & """"
exitCode = shell.Run(command, 0, True)
If exitCode = 0 Then
    message = "The current LeetCode Helper version is already running."
ElseIf exitCode = 10 Then
    message = "LeetCode Helper started successfully."
ElseIf exitCode = 3 Then
    message = "Port 8765 is occupied by another program."
Else
    message = "LeetCode Helper failed to start. Check data\server-error.log."
End If
shell.Popup message, 4, "LeetCode Helper", 64
