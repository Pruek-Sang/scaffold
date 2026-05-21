Set shell = CreateObject("WScript.Shell")
msg = "Codex command is ready for OpenCode/Cipher." & vbCrLf & vbCrLf & _
  "Read:" & vbCrLf & _
  "D:\Linux_Work\SCAFFOLD\scratch\opencode-handoff\CODEX_COMMAND.md" & vbCrLf & vbCrLf & _
  "The short command has also been copied to clipboard."
shell.Popup msg, 30, "SCAFFOLD Codex to OpenCode Command", 64
