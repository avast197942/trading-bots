# PC kurulumu (ana PC: DESKTOP-DH2G64F)

Hepsi PowerShell betiği. **Yönetici olarak** çalıştırın. Tekrar çalıştırmak güvenlidir.

| Betik | Ne yapar | Geri alma |
|---|---|---|
| `yeniden_baslatma_gorevleri.ps1` | Her gün 21:30, 23:43, 02:30'da yeniden başlatır (SYSTEM, en yüksek yetki). 60 sn uyarı verir; iptal: `shutdown /a`. Eski 23:00 / 03:00 görevlerini siler. | `-Kaldir` |
| `whatsapp_kapat.ps1` | Oturum açılınca (+30 sn) "WhatsApp Kapat" görevi: 3 dk boyunca 15 sn'de bir WhatsApp masaüstünü kapatır. Başlığında "WhatsApp" geçen pencerelere kapatma gönderir; tarayıcıyı kapatmaz. | `-Kaldir` |
| `dinleyici_otomatik_baslat.ps1` | Oturum açılınca (+60 sn) `grafik_ss_calistir.cmd` ve `islem_kontrol_calistir.cmd` başlatır (kullanıcı olarak, simge durumunda). Başka yerden de başlatılıyorsa uyarır. | `-Kaldir` |
| `autologon_kur.ps1` | Sysinternals Autologon'u indirir (Microsoft imzasını doğrular) ve açar. **Şifreyi Mehmet pencerede kendisi yazar.** Betik şifre istemez ve saklamaz. | `-Kaldir` |
| `bios_kontrol.ps1` | Anakart ve BIOS bilgisini gösterir. Hiçbir şeyi değiştirmez. Elektrik gelince açılma ayarının menü yolunu listeler. | — |
| `hepsini_kur.ps1` | İlk üçünü kurar, BIOS kontrolünü çalıştırır, durum tablosu gösterir, autologon'u hatırlatır. | `-Kaldir` |
| `yedekle_pc_dosyalari.ps1` | `C:\Users\ad\kaya\masa` içindeki .py/.cmd/.bat/.md dosyalarını kopyalar, gizli bilgi taraması yapar, zip'ler. Gizli bilgi bulursa zip yapmaz. | — |

## Sıra

```powershell
cd <pc-kurulum klasörü>
powershell -ExecutionPolicy Bypass -File .\hepsini_kur.ps1
powershell -ExecutionPolicy Bypass -File .\autologon_kur.ps1
```

Sonra PC'yi bir kez yeniden başlatıp kontrol edin:
- Oturum şifresiz açılıyor mu?
- WhatsApp kapanıyor mu?
- Dinleyiciler başladı mı?

## Notlar

- **Otomatik oturum açma:** Bilgisayara fiziksel erişen herkes oturumu açabilir.
- **WhatsApp Web:** Çok sekmeli bir pencerede WhatsApp arka plandaki bir sekmedeyse güvenilir biçimde kapatılamaz. Yalnızca WhatsApp'ın aktif sekme olduğu pencere ya da ayrı WhatsApp (PWA) penceresi kapatılır. Pencere kapatılınca o penceredeki diğer sekmeler de kapanır.
- **BIOS:** Elektrik gelince açılma ayarı (AC Power Recovery / Restore on AC Power Loss = Power On) çoğu anakartta yalnızca BIOS menüsünden elle yapılır. BIOS'a giriş: açılışta Del / F2.

## PC dosyalarını GitHub'a yedekleme

1. PC'de: `yedekle_pc_dosyalari.ps1` çalıştırın. Çıktı `%TEMP%\pc-yedek-<zaman>.zip` olur.
2. Zip, Grok Bot ile kutuya alınır (CopyToBox).
3. Kutuda zip açılır ve `trading-bots/pc-yedek/masa/` altına konur. Tekrar gizli bilgi taraması yapılır, sonra commit ve push yapılır.

## PC'de kurulan hâli (09.12.2026)

Uzaktan erişimde yönetici yetkisi yok (UAC). Bu yüzden görevler SYSTEM yerine **kullanıcı `ad`** olarak, "yalnızca oturum açıkken" çalışacak şekilde kuruldu.
Otomatik oturum açma kurulursa bu sorun olmaz. SYSTEM olarak kurmak için: yönetici PowerShell'de `hepsini_kur.ps1`.
Yedekte `test_masa_news.py` yok: içinde anahtar benzeri bir değer var.

## Bot durdu uyarısı (13.12.2026)

`heartbeat/heartbeat_kur.ps1` (yönetici gerekmez): `%USERPROFILE%\kaya\heartbeat\` altına kopyalar, **ForexBot Heartbeat** görevini 5 dk'da bir kurar.
Görev haber akışı (`logs\masa_news.out`, ≤10 dk) ve SS dinleyici (`state\heartbeat_grafik_ss.txt`, ≤15 dk) sağlıklıysa gizli gist'e sinyal yazar.
GitHub Actions `ForexBot bot durdu uyarisi` 10 dk'da bir bakar; sinyal 20 dk'dan eskiyse kurucuya bir kez uyarı, geri gelince bir kez "tekrar çalışıyor" gönderir.
İlk sinyal gelmeden uyarı vermez. `hepsini_kur.ps1` bunu da kurar. Kaldırma: `heartbeat_kur.ps1 -Kaldir`.
