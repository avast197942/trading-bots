# KA-20 Para Akisi gorevleri (kullanici ad, Interactive, StartWhenAvailable, gizli pencere). Emir YOK, ucretsiz, Grok kotasi 0.
# Kurulum: powershell -ExecutionPolicy Bypass -File akis_gorev_kur.ps1      Kaldirma: ... -Kaldir
param([switch]$Kaldir)
$vbs = Join-Path $env:USERPROFILE 'kaya\masa\akis_gizli.vbs'
$liste = @(
  @{Ad='Akis FX';            Arg='akis_fx';                 Dk=0;  Tip='15dk'},
  @{Ad='Akis Emtia';         Arg='akis_emtia';              Dk=1;  Tip='15dk'},
  @{Ad='Akis Endeks';        Arg='akis_endeks';             Dk=2;  Tip='15dk'},
  @{Ad='Akis Kripto';        Arg='akis_kripto';             Dk=3;  Tip='15dk'},
  @{Ad='Akis Faiz Tahvil';   Arg='faiz_bot';                Dk=4;  Tip='15dk'},
  @{Ad='Akis Birlestirici';  Arg='akis_birlestirici';       Dk=7;  Tip='15dk'},
  @{Ad='Akis Panel';         Arg='akis_panel';              Dk=10; Tip='15dk'},
  @{Ad='Akis Karne Saatlik'; Arg='akis_karne';              Dk=20; Tip='saat'},
  @{Ad='Akis Karne Gunsonu'; Arg='akis_karne --gunsonu';    Saat='23:40'; Tip='gun'},
  @{Ad='Akis Baglam';        Arg='akis_baglam';             Saat='08:30'; Tip='baglam'},
  @{Ad='Akis Sabah Plani';   Arg='akis_rapor --sabah';      Saat='09:20'; Tip='sabah'},
  @{Ad='Akis Haftalik Ozet'; Arg='akis_rapor --haftalik';   Saat='21:00'; Tip='pazar'},
  @{Ad='Akis Borsa Acilis';  Arg='akis_acilis';             Saat='09:00'; Tip='acilis'}
)
if ($Kaldir) { foreach ($g in $liste) { Unregister-ScheduledTask -TaskName $g.Ad -Confirm:$false -ErrorAction SilentlyContinue }; 'Akis gorevleri kaldirildi'; return }
$p = New-ScheduledTaskPrincipal -UserId $env:USERNAME -LogonType Interactive -RunLevel Limited
$s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30)
$bugun = (Get-Date).Date
foreach ($g in $liste) {
  $a = New-ScheduledTaskAction -Execute 'wscript.exe' -Argument ('//B //Nologo "' + $vbs + '" ' + $g.Arg) -WorkingDirectory (Split-Path $vbs)
  switch ($g.Tip) {
    '15dk'   { $t = @(New-ScheduledTaskTrigger -Once -At $bugun.AddMinutes($g.Dk) -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Days 3650)) }
    'saat'   { $t = @(New-ScheduledTaskTrigger -Once -At $bugun.AddMinutes($g.Dk) -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Days 3650)) }
    'gun'    { $t = @(New-ScheduledTaskTrigger -Daily -At $g.Saat) }
    'baglam' { $t = @((New-ScheduledTaskTrigger -Daily -At $g.Saat), (New-ScheduledTaskTrigger -Weekly -DaysOfWeek Saturday -At '00:30')) }
    'sabah'  { $t1 = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday -At $g.Saat
               $t1.Repetition = (New-ScheduledTaskTrigger -Once -At $g.Saat -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Minutes 90)).Repetition; $t = @($t1) }
    'acilis' { $t1 = New-ScheduledTaskTrigger -Daily -At $g.Saat
               $t1.Repetition = (New-ScheduledTaskTrigger -Once -At $g.Saat -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration (New-TimeSpan -Hours 10)).Repetition; $t = @($t1) }
    'pazar'  { $t1 = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At $g.Saat
               $t1.Repetition = (New-ScheduledTaskTrigger -Once -At $g.Saat -RepetitionInterval (New-TimeSpan -Minutes 15) -RepetitionDuration (New-TimeSpan -Hours 2)).Repetition; $t = @($t1) }
  }
  Register-ScheduledTask -TaskName $g.Ad -Action $a -Trigger $t -Settings $s -Principal $p -Description ('KA-20 Para Akisi: ' + $vbs + ' ' + $g.Arg + ' (ucretsiz, emir yok)') -Force | Out-Null
}
Get-ScheduledTask | ? { $_.TaskName -like 'Akis *' } | Select TaskName, State | Format-Table -AutoSize | Out-String
