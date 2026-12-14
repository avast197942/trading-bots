' KA-20 Para Akisi gorevleri: masa_run.cmd'yi pencere acmadan calistirir. Kullanim: wscript akis_gizli.vbs <betik> [arg1] [arg2]
Set sh = CreateObject("WScript.Shell")
a = ""
For i = 0 To WScript.Arguments.Count - 1
  a = a & " " & WScript.Arguments(i)
Next
sh.Run "cmd /c """ & sh.ExpandEnvironmentStrings("%USERPROFILE%") & "\kaya\masa\masa_run.cmd""" & a, 0, True
