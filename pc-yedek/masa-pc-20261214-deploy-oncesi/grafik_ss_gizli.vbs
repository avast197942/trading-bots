' Grafik SS Analiz Botu: pencere acmadan calistirir
Set sh = CreateObject("WScript.Shell")
sh.Run "cmd /c """ & sh.ExpandEnvironmentStrings("%USERPROFILE%") & "\kaya\masa\grafik_ss_calistir.cmd""", 0, True
