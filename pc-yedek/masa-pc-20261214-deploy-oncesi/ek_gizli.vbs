' Ek dongu: pencere acmadan calistirir
Set sh = CreateObject("WScript.Shell")
sh.Run "cmd /c """ & sh.ExpandEnvironmentStrings("%USERPROFILE%") & "\kaya\masa\ek_calistir.cmd""", 0, True
