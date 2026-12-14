' Islem Kontrol Botu: pencere acmadan calistirir (powershell'e gore ~50 MB daha az RAM)
Set sh = CreateObject("WScript.Shell")
sh.Run "cmd /c """ & sh.ExpandEnvironmentStrings("%USERPROFILE%") & "\kaya\masa\islem_kontrol_calistir.cmd""", 0, True
