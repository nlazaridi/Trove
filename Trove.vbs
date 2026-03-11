' Trove Silent Launcher
' Starts the FastAPI server without showing a terminal window.
' Double-click this file (or create a shortcut to it) to launch Trove.

Option Explicit

Dim shell, scriptDir, pythonCmd, runScript

Set shell = CreateObject("WScript.Shell")

' Get the folder where this .vbs lives (the project root)
scriptDir = Left(WScript.ScriptFullName, InStrRev(WScript.ScriptFullName, "\"))

' Try to find python in the project venv first, then fall back to system python
Dim venvPython
venvPython = scriptDir & "venv\Scripts\python.exe"

Dim fso
Set fso = CreateObject("Scripting.FileSystemObject")

If fso.FileExists(venvPython) Then
    pythonCmd = """" & venvPython & """"
Else
    pythonCmd = "python"
End If

runScript = scriptDir & "run.py"

' Kill any previous instance using port 47832
shell.Run "cmd /c for /f ""tokens=5"" %a in ('netstat -ano ^| findstr :47832 ^| findstr LISTENING') do taskkill /PID %a /F", 0, True

' Wait for the port to be fully released
WScript.Sleep 1500

' Launch minimized (window style 7 = minimized, not stealing focus)
shell.Run pythonCmd & " """ & runScript & """", 7, False

' Wait for the server to be ready before opening browser
WScript.Sleep 4000
shell.Run "http://localhost:47832", 1, False

Set shell = Nothing
Set fso = Nothing
